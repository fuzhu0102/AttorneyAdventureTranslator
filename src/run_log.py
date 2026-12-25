"""Bounded local diagnostics containing only enumerated events and metrics."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from threading import RLock, local
import json
import os
import re
import time

_LOCK = RLock()
_LOCAL = local()
_MAX_BYTES = 1024 * 1024
_EVENTS = {'scan_start', 'scan_end', 'translate_start', 'translate_end', 'review_start', 'review_end',
           'batch_start', 'batch_end', 'http_retry', 'async_start', 'async_end',
           'install_start', 'install_end', 'restore_start', 'restore_end'}
_NUMERIC = {'batch', 'count', 'accepted', 'rejected', 'retry', 'attempt', 'duration_ms', 'http_status'}
_ENUMS = {
    'status': {'ok', 'error', 'cancelled', 'partial'},
    'error': {'none', 'timeout', 'http', 'connection', 'parse', 'format', 'placeholder', 'quota', 'io', 'other'},
    'operation': {'translate', 'review', 'submit', 'poll'},
}


def directory() -> Path:
    import backend
    return backend.DATA / 'logs'


def set_batch(number, operation=None):
    _LOCAL.batch = number if type(number) is int and 1 <= number <= 1000000 else None
    _LOCAL.operation = operation if operation in {'translate', 'review'} else None


def current_batch():
    return getattr(_LOCAL, 'batch', None)


def current_operation():
    return getattr(_LOCAL, 'operation', None)


def classify(error):
    """Reduce exceptions to a fixed category; never persist exception text."""
    if isinstance(error, TimeoutError):
        return 'timeout'
    if isinstance(error, ConnectionError):
        return 'connection'
    if isinstance(error, OSError):
        return 'io'
    name = type(error).__name__
    if name == 'SubscriptionQuotaError':
        return 'quota'
    # Only use the fixed category, never include arbitrary message content.
    try:
        text = str(error).lower()
    except Exception:
        return 'other'
    if re.search(r'\bhttp\s+[1-5]\d\d\b', text):
        return 'http'
    if any(x in text for x in ('超时', 'timeout', 'timed out')):
        return 'timeout'
    if any(x in text for x in ('占位符', 'placeholder')):
        return 'placeholder'
    if any(x in text for x in ('json', '解析', 'parse')):
        return 'parse'
    if any(x in text for x in ('连接', 'connection', 'network')):
        return 'connection'
    if isinstance(error, (ValueError, TypeError)) or any(x in text for x in ('格式', 'format')):
        return 'format'
    return 'other'


def http_status(error):
    """Return only a valid HTTP status, never arbitrary exception content."""
    try:
        status = getattr(error, 'http_status', None)
    except Exception:
        return None
    return status if type(status) is int and 100 <= status <= 599 else None


def _valid(event, fields):
    if event not in _EVENTS or set(fields) - (_NUMERIC | set(_ENUMS)):
        return False
    for key, value in fields.items():
        if key in _NUMERIC:
            if type(value) is not int or not 0 <= value <= 1000000000:
                return False
            if key == 'http_status' and not 100 <= value <= 599:
                return False
        elif not isinstance(value, str) or value not in _ENUMS[key]:
            return False
    return True


def write(event, **fields):
    """Write only whitelisted keys and fixed values; diagnostics never raise."""
    try:
        if not _valid(event, fields):
            return
        row = {'time': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'event': event, **fields}
        line = (json.dumps(row, ensure_ascii=True, separators=(',', ':'))+'\n').encode('ascii')
        with _LOCK:
            root = directory()
            root.mkdir(parents=True, exist_ok=True)
            path = root / 'application.log'
            try:
                size = path.stat().st_size
            except FileNotFoundError:
                size = 0
            if size + len(line) > _MAX_BYTES:
                os.replace(path, root / 'application.log.1')
            with path.open('ab') as stream:
                stream.write(line)
    except Exception:
        pass


def recent() -> str:
    try:
        with _LOCK:
            chunks = []
            for name in ('application.log.1', 'application.log'):
                path = directory() / name
                if not path.is_file():
                    continue
                with path.open('rb') as stream:
                    stream.seek(0, os.SEEK_END)
                    stream.seek(max(0, stream.tell() - 262144))
                    for line in stream.read().decode('utf-8', 'replace').splitlines():
                        try:
                            row = json.loads(line)
                            if not isinstance(row, dict):
                                continue
                            timestamp, event = row.get('time'), row.get('event')
                            fields = {k: v for k, v in row.items() if k not in {'time', 'event'}}
                            if (not isinstance(timestamp, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00', timestamp)
                                    or not isinstance(event, str) or not _valid(event, fields)):
                                continue
                            chunks.append(json.dumps(row, ensure_ascii=True, separators=(',', ':')))
                        except (ValueError, TypeError):
                            continue
            return '\n'.join(chunks[-200:])
    except (OSError, ValueError):
        return ''
