"""Windows settings, reviewed translation memory and atomic game deployment."""
from __future__ import annotations

import base64
import ctypes
from datetime import date
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing, contextmanager
import errno
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import tempfile
import time
import winreg

import engine
import game
import run_log
from functools import wraps


_APPLICATION_ROOT = (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
                     else Path(__file__).resolve().parents[1])
DATA = _APPLICATION_ROOT
LEGACY_DATA = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "AttorneyAdventureTranslator"
GAME = "Alien Attorney Adventure"
GAME_NAMES = ("Attorney Adventure", GAME)
_WRITABLE_FOLDER = "无法写入程序数据。请将程序放在您有写入权限的文件夹。"
MAX_IMPORT_BYTES = 64 * 1024 * 1024
MAX_SEGMENT_CHARS = 24000


def memory_dir():
    return DATA / "translation-memory"


def detect_game():
    roots = []

    def add_root(candidate):
        try:
            path = Path(candidate)
        except (TypeError, ValueError):
            return
        if all(str(path).casefold() != str(existing).casefold() for existing in roots):
            roots.append(path)

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            root = Path(winreg.QueryValueEx(key, "SteamPath")[0])
        add_root(root)
        libraries = (root / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8-sig")
        for directory in re.findall(r'"path"\s+"([^"]+)"', libraries):
            add_root(directory.replace("\\\\", "\\"))
    except (OSError, ValueError, TypeError):
        pass
    for variable, default in (("ProgramFiles(x86)", "C:/Program Files (x86)"),
                              ("ProgramFiles", "C:/Program Files")):
        program_files = os.getenv(variable, default)
        if program_files:
            add_root(Path(program_files) / "Steam")
    for root in roots:
        for game in GAME_NAMES:
            folder = root / "steamapps/common" / game
            if (folder / "resources/app.asar").is_file():
                return str(folder)
    return ""


class Blob(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _protect(data, decrypt=False):
    """Use the interactive Windows user's DPAPI key. Never request a prompt."""
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.addressof(buffer))
    result = Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise OSError("Windows 无法处理已保存的凭证。请重新输入。")
    try:
        return ctypes.string_at(result.data, result.length)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


def _prompt_profiles_container(value):
    if not isinstance(value, dict):
        raise ValueError('提示词方案格式无效。')
    result = {}
    for name, profile in value.items():
        if (not isinstance(name, str) or not isinstance(profile, dict)
                or set(profile) != {'prompt', 'review_prompt', 'glossary'}
                or any(not isinstance(text, str) for text in profile.values())):
            raise ValueError('提示词方案格式无效。')
        result[name] = dict(profile)
    return result


def _credentials(value, decrypt, _top=True):
    if isinstance(value, list):
        return [_credentials(x, decrypt, False) for x in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for k, v in value.items():
        if k in {"api_key", "protected_key", "key_decrypt_failed"}:
            continue
        if _top and k == 'prompt_profiles':
            result[k] = _prompt_profiles_container(v)
        elif _top and k == 'profiles':
            if isinstance(v, dict) and any(not isinstance(name, str) or not isinstance(profile, dict) for name, profile in v.items()):
                raise ValueError('模型方案格式无效。')
            result[k] = ({name: _credentials(profile, decrypt, False) for name, profile in v.items()}
                         if isinstance(v, dict) else _credentials(v, decrypt, False))
        else:
            result[k] = _credentials(v, decrypt, False)
    protected = value.get("protected_key")
    if decrypt:
        if protected is not None and protected != "":
            if isinstance(protected, str):
                try:
                    result["api_key"] = _protect(base64.b64decode(protected, validate=True), True).decode()
                except (ValueError, OSError, TypeError):
                    result["api_key"] = ""
                    result["protected_key"] = protected
                    result["key_decrypt_failed"] = True
            else:
                result["api_key"] = ""
                result["protected_key"] = protected
                result["key_decrypt_failed"] = True
    elif value.get("remember") and isinstance(value.get("api_key"), str) and value["api_key"]:
        result["protected_key"] = base64.b64encode(_protect(value["api_key"].encode())).decode()
    elif value.get("remember") and protected is not None and protected != "":
        result["protected_key"] = protected
    return result


def _merge_protected(value, previous, provider_hint=None, _top=True):
    if isinstance(value, list):
        if isinstance(previous, list):
            return [_merge_protected(item, previous[index] if index < len(previous) else None, _top=False)
                    for index, item in enumerate(value)]
        return [_merge_protected(item, None, _top=False) for item in value]
    if not isinstance(value, dict):
        return value
    previous = previous if isinstance(previous, dict) else {}
    previous_options = previous.get("provider_options")
    previous_options = dict(previous_options) if isinstance(previous_options, dict) else {}
    previous_provider = previous.get("provider")
    provider = value.get("provider")
    provider = provider if isinstance(provider, str) else provider_hint
    switched = isinstance(previous_provider, str) and provider != previous_provider
    saved_for_provider = previous_options.get(provider) if switched else previous
    saved_protected = saved_for_provider.get("protected_key") if isinstance(saved_for_provider, dict) else None
    if isinstance(previous_provider, str):
        previous_options[previous_provider] = previous
    result = {}
    for key, item in value.items():
        if key in {"protected_key", "provider_options"}:
            continue
        if _top and key == 'prompt_profiles':
            result[key] = _prompt_profiles_container(item)
        elif _top and key == 'profiles':
            if isinstance(item, dict) and any(not isinstance(name, str) or not isinstance(profile, dict) for name, profile in item.items()):
                raise ValueError('模型方案格式无效。')
            before = previous.get(key) if isinstance(previous.get(key), dict) else {}
            result[key] = ({name: _merge_protected(profile, before.get(name), _top=False) for name, profile in item.items()}
                           if isinstance(item, dict) else _merge_protected(item, None, _top=False))
        else:
            result[key] = _merge_protected(item, previous.get(key), _top=False)
    options = value.get("provider_options")
    if isinstance(options, dict):
        result["provider_options"] = {
            name: _merge_protected(item, previous_options.get(name), provider_hint=name, _top=False)
            for name, item in options.items()
        }
    incoming = value.get("protected_key")
    if value.get("remember") and not value.get("api_key"):
        if incoming is None or incoming == "":
            incoming = saved_protected if value.get("key_decrypt_failed") else None
        if incoming is not None and incoming != "" and (not switched or incoming == saved_protected):
            result["protected_key"] = _strip_plaintext_keys(incoming)
    return result


@contextmanager
def _temporary(directory):
    with tempfile.NamedTemporaryFile(dir=directory, delete=False, suffix=".tmp") as handle:
        path = Path(handle.name)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with _temporary(path.parent) as tmp:
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02 * 2 ** attempt)


def _is_junction(path):
    return bool(getattr(path, "is_junction", lambda: False)())


def _normal_file(path):
    return path.is_file() and not path.is_symlink() and not _is_junction(path)


def _normal_directory(path):
    return path.is_dir() and not (path.is_symlink() or _is_junction(path))


@contextmanager
def _portable_write():
    try:
        yield
    except PermissionError as error:
        raise OSError(_WRITABLE_FOLDER) from error


class _WritableCopy:
    def __init__(self, stream):
        self.stream = stream

    def write(self, data):
        try:
            return self.stream.write(data)
        except PermissionError as error:
            raise OSError(_WRITABLE_FOLDER) from error


@contextmanager
def _migration_lock(directory):
    with _portable_write():
        handle = (directory / ".legacy-migration.lock").open("a+b")
    with handle:
        deadline = time.monotonic() + 30
        while True:
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError("旧数据正在另一个窗口迁移。请稍后重试。") from error
                time.sleep(0.05)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def _publish_new(staged, target):
    # On Windows rename is atomic and fails if the destination already exists.
    try:
        staged.rename(target)
    except FileExistsError:
        pass


def _strip_plaintext_keys(node):
    if isinstance(node, dict):
        return {key: _strip_plaintext_keys(value) for key, value in node.items()
                if key not in {"api_key", "key_decrypt_failed"}}
    if isinstance(node, list):
        return [_strip_plaintext_keys(value) for value in node]
    return node


def _snapshot_database(old, new):
    with _temporary(new.parent) as tmp:
        deadline = time.monotonic() + 30

        def check_time(status, _remaining, _total):
            if status != sqlite3.SQLITE_DONE and time.monotonic() >= deadline:
                raise TimeoutError("旧译文库仍在使用。请关闭旧版程序后重试。")

        with (closing(sqlite3.connect(f"{old.as_uri()}?mode=ro", uri=True, timeout=15)) as source,
              closing(sqlite3.connect(tmp)) as destination):
            source.backup(destination, pages=128, progress=check_time, sleep=0.05)
        _publish_new(tmp, new)


def _migrate_originals(old, new):
    if not _normal_directory(old):
        return
    for game_folder in old.iterdir():
        if not re.fullmatch(r"[0-9a-f]{20}", game_folder.name) or not _normal_directory(game_folder):
            continue
        target = new / game_folder.name
        if target.exists() or target.is_symlink() or _is_junction(target):
            continue
        record = game_folder / "install.json"
        record_bytes = record.read_bytes() if _normal_file(record) else None
        archives = []
        for version in game_folder.iterdir():
            if not re.fullmatch(r"[0-9a-f]{64}", version.name) or not _normal_directory(version):
                continue
            resources = version / "resources"
            if _normal_directory(resources) and _normal_file(resources / "app.asar"):
                archives.append(resources / "app.asar")
        if not archives and record_bytes is None:
            continue
        with _portable_write():
            new.mkdir(parents=True, exist_ok=True)
            folder_context = tempfile.TemporaryDirectory(prefix=".migration-", dir=new)
        with folder_context as folder:
            staged = Path(folder) / game_folder.name
            with _portable_write():
                staged.mkdir()
            for source in archives:
                destination = staged / source.relative_to(game_folder)
                with source.open("rb") as original:
                    try:
                        destination.parent.mkdir(parents=True)
                        copied = destination.open("wb")
                        stream = copied.__enter__()
                    except PermissionError as error:
                        raise OSError(_WRITABLE_FOLDER) from error
                    try:
                        shutil.copyfileobj(original, _WritableCopy(stream), 1024 * 1024)
                    finally:
                        try:
                            copied.__exit__(None, None, None)
                        except PermissionError as error:
                            raise OSError(_WRITABLE_FOLDER) from error
            with _portable_write():
                if record_bytes is not None:
                    (staged / record.name).write_bytes(record_bytes)
                _publish_new(staged, target)


def _migrate_legacy(legacy):
    try:
        if not _normal_directory(legacy) or legacy.resolve() == DATA.resolve():
            return
        memory = memory_dir()
        marker = memory / ".legacy-migrated-v1"
        if _normal_file(marker):
            return
        old_config = legacy / "settings.json"
        old_database = legacy / "translations.db"
        old_originals = legacy / "originals"
        if not (_normal_file(old_config) or _normal_file(old_database) or _normal_directory(old_originals)):
            return
        with _portable_write():
            memory.mkdir(parents=True, exist_ok=True)
        with _migration_lock(memory):
            if _normal_file(marker):
                return
            config_path = DATA / "config.json"
            if (_normal_file(old_config)
                    and not (config_path.exists() or config_path.is_symlink() or _is_junction(config_path))):
                try:
                    settings = json.loads(old_config.read_text(encoding="utf-8-sig"))
                except ValueError:
                    settings = None
                if isinstance(settings, dict):
                    with _portable_write():
                        with _temporary(DATA) as tmp:
                            tmp.write_text(json.dumps(_strip_plaintext_keys(settings), ensure_ascii=False, indent=2),
                                           encoding="utf-8")
                            _publish_new(tmp, config_path)
            db_path = memory / "translations.db"
            if (_normal_file(old_database)
                    and not (db_path.exists() or db_path.is_symlink() or _is_junction(db_path))):
                with _portable_write():
                    _snapshot_database(old_database, db_path)
            _migrate_originals(old_originals, memory / "originals")
            with _portable_write():
                marker.touch(exist_ok=False)
    except TimeoutError:
        raise
    except OSError as error:
        if str(error) == _WRITABLE_FOLDER:
            raise
        raise ValueError(f"无法迁移旧版程序数据：{error}") from error
    except (ValueError, sqlite3.Error) as error:
        raise ValueError(f"无法迁移旧版程序数据：{error}") from error


def _prepare_data():
    if DATA == _APPLICATION_ROOT:
        _migrate_legacy(LEGACY_DATA)


def load_settings():
    _prepare_data()
    path = DATA / "config.json"
    if not path.exists():
        return {}
    try:
        settings = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(settings, dict):
            raise ValueError("配置格式不正确。")
        return _credentials(settings, True)
    except (OSError, ValueError) as error:
        raise ValueError(f"无法读取程序配置：{error}") from error


def save_settings(settings):
    _prepare_data()
    path = DATA / "config.json"
    previous = {}
    try:
        stored = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(stored, dict):
            previous = stored
    except (OSError, ValueError):
        pass
    try:
        _write_json(path, _credentials(_merge_protected(settings, previous), False))
    except PermissionError as error:
        raise OSError(_WRITABLE_FOLDER) from error


def save_ui_language(language):
    """Persist only the UI language without touching unsaved drafts or keys."""
    _prepare_data()
    path = DATA / "config.json"
    try:
        stored = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        settings = {}
    else:
        if not isinstance(stored, dict):
            raise ValueError("设置必须是字典。")
        settings = stored
    settings["ui_language"] = language
    try:
        _write_json(path, settings)
    except PermissionError as error:
        raise OSError(_WRITABLE_FOLDER) from error


def _sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _check(entry, text):
    if not isinstance(text, str) or not text.strip() or "\0" in text:
        raise ValueError("译文为空或格式不正确。")
    if Counter(re.findall(r"\{\d+\}", text)) != Counter(re.findall(r"\{\d+\}", entry["source"])):
        raise ValueError("译文的变量占位符与原文不一致。请核对 {0} 等标记。")


def _charge_context(project, pending, *, review=False):
    """Reuse unambiguous, already translated labels in related prose."""
    catalog = getattr(project.scan, '_charge_catalog', None)
    if not pending:
        return pending
    import charge_references
    entries = getattr(project, 'entries', [])
    refs = charge_references.build(catalog, entries, pending) if catalog else {}
    from tutorial_references import build
    menus = build(entries, pending)
    from evidence_references import build as build_legal_labels
    legal = build_legal_labels(entries, pending, review=review)
    if refs:
        pending = [dict(e, charge_labels=refs[e['id']]) if e['id'] in refs else e for e in pending]
    if menus:
        pending = [dict(e, ui_labels=menus[e['id']]) if e['id'] in menus else e for e in pending]
    if legal:
        pending = [dict(e, legal_labels=legal[e['id']]) if e['id'] in legal else e for e in pending]
    return pending


def _translation_batches(scanned, pending, config, *, review=False):
    limit = max(1, min(100, int(config.get("batch_size", 12))))
    depth = max(0, min(30, int(config.get("context_depth", 4)))) if config.get("mode") == "context" else 0
    batch, contexts, references = [], [], set()
    size = context_size = 0
    for entry in pending:
        neighbors = game.batch_context(scanned, [entry], depth) if depth else []
        refs = {(item["source"], item["context"]) for window in neighbors
                for side in ("before", "after", "related") for item in window.get(side, ())}
        new_context_size = sum(len(source) + len(context) + 24 for source, context in refs - references)
        source_size = len(entry["source"]) + (len(entry["translation"]) if review else 0)
        # Split large requests while keeping each entry's neighboring context intact.
        if batch and (len(batch) >= limit or size + source_size > 4200
                      or context_size + new_context_size > 32_000):
            yield batch, dict(config, batch_context=contexts) if depth else config
            batch, contexts, references = [], [], set()
            size = context_size = 0
            new_context_size = sum(len(source) + len(context) + 24 for source, context in refs)
        batch.append(entry)
        size += source_size
        contexts.extend(neighbors)
        references.update(refs)
        context_size += new_context_size
    if batch:
        yield batch, dict(config, batch_context=contexts) if depth else config


def _review_batches(scanned, pending, config):
    depth = max(0, min(30, int(config.get("review_context_depth", 12))))
    tuning = dict(config, mode="context", batch_context=[], batch_size=1, context_depth=depth)
    if config.get("review_scope") == "segment":
        for group in game.review_groups(scanned, pending):
            parts = []
            current = []
            size = 0
            for entry in group:
                translation = entry.get("translation")
                entry_size = len(entry["source"]) + (len(translation) if isinstance(translation, str) else 0)
                if current and size + entry_size > MAX_SEGMENT_CHARS:
                    parts.append(current)
                    current, size = [], 0
                current.append(entry)
                size += entry_size
            if current:
                parts.append(current)
            for part in parts:
                yield part, dict(tuning, batch_context=game.batch_context(scanned, part, depth) if depth else [])
    else:
        yield from _translation_batches(scanned, pending, tuning, review=True)


def _result_parts(batch, result):
    expected = {entry["id"] for entry in batch}
    if isinstance(result, dict):
        accepted, rejected, drafts = result, {}, {}
    else:
        accepted, rejected = result.accepted, result.rejected
        drafts = getattr(result, "drafts", {})
    if accepted.keys() & rejected.keys() or (accepted.keys() | rejected.keys()) != expected:
        raise ValueError("返回的条目与原文不一致。")
    return accepted, rejected, drafts


def _with_row_context(config, ids):
    if "batch_context" not in config:
        return config
    return dict(config, batch_context=[window for window in config["batch_context"] if window["id"] in ids])


def _run_batches(batches, action, consume, config, cancel, progress, *, total, review=False):
    done = failed = streak = 0
    quota_reached = False
    error = ""
    count_label = "已复核" if review else "已保存"
    progress(0, total, "正在复核首批译文…" if review else "正在翻译首批文本…")
    workers = max(2, min(8, int(config.get("concurrency", 2)))) if config.get("parallel") else 1
    retries = deque()
    sequence = 0
    operation = 'review' if review else 'translate'

    def invoke(batch, batch_config, number):
        run_log.set_batch(number, operation)
        try:
            return action(batch, batch_config)
        finally:
            run_log.set_batch(None)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        running = {}
        while True:
            while len(running) < workers and not cancel.is_set() and not quota_reached:
                # Account for completed quota errors before dispatching another batch.
                if any(task.done() for task in running):
                    break
                if streak >= 3:
                    break
                if retries:
                    batch, batch_config, retries_left, number, retry_count = retries.popleft()
                else:
                    request = next(batches, None)
                    if request is None:
                        break
                    batch, batch_config = request
                    retries_left = 2
                    sequence += 1
                    number, retry_count = sequence, 0
                started = time.monotonic()
                run_log.write('batch_start', operation=operation, batch=number, count=len(batch), retry=retry_count)
                task = pool.submit(invoke, batch, batch_config, number)
                running[task] = (batch, batch_config, retries_left, number, retry_count, started)
            if not running:
                break
            task = next(as_completed(running))
            batch, batch_config, retries_left, number, retry_count, started = running.pop(task)
            try:
                accepted, rejected, drafts = _result_parts(batch, task.result())
                saved = 0
                if accepted:
                    accepted_rows = [entry for entry in batch if entry["id"] in accepted]
                    saved = consume(accepted_rows, accepted, _with_row_context(batch_config, accepted))
                    done += saved
                    failed += len(accepted_rows) - saved
                if saved > 0:
                    streak = 0
                if rejected and not cancel.is_set() and not quota_reached:
                    if retries_left:
                        rows = [entry for entry in batch if entry["id"] in rejected]
                        previous_drafts = batch_config.get("retry_drafts", {})
                        retry_drafts = {key: drafts.get(key, previous_drafts.get(key)) for key in rejected
                                        if key in drafts or key in previous_drafts}
                        retry_config = dict(_with_row_context(batch_config, rejected),
                                            retry_feedback=rejected, retry_drafts=retry_drafts)
                        retries.append((rows, retry_config, retries_left - 1, number, retry_count + 1))
                    else:
                        failed += len(rejected)
                        error = next(iter(rejected.values()))[:250]
                        if not accepted:
                            streak += 1
                category = 'none' if not rejected else run_log.classify(ValueError(next(iter(rejected.values()))))
                run_log.write('batch_end', operation=operation, batch=number, count=len(batch), accepted=saved,
                              rejected=len(batch)-saved, retry=retry_count, duration_ms=int((time.monotonic()-started)*1000),
                              status='partial' if rejected or saved < len(batch) else 'ok', error=category)
            except Exception as exc:
                log_fields = dict(operation=operation, batch=number, count=len(batch), accepted=0,
                                  rejected=len(batch), retry=retry_count, duration_ms=int((time.monotonic()-started)*1000),
                                  status='cancelled' if cancel.is_set() else 'error', error=run_log.classify(exc))
                status_code = run_log.http_status(exc)
                if status_code is not None:
                    log_fields['http_status'] = status_code
                run_log.write('batch_end', **log_fields)
                if not cancel.is_set():
                    if isinstance(exc, engine.SubscriptionQuotaError):
                        quota_reached = True
                        error = str(exc)[:250]
                    elif not quota_reached:
                        error = str(exc)[:250]
                    failed += len(batch)
                    streak += 1
            progress(done+failed, total, f"{count_label} {done} 条，失败 {failed} 条。{error}")
    if cancel.is_set():
        status = "已暂停"
    elif review:
        status = "复核部分未完成" if done < total else "复核完成"
    else:
        status = "部分未完成" if done < total else "翻译完成"
    return f"{status}，{count_label} {done}/{total} 条。{error}"


def _logged_operation(operation):
    def decorate(function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            started = time.monotonic()
            run_log.write(operation + '_start')
            try:
                result = function(*args, **kwargs)
            except Exception as error:
                run_log.write(operation + '_end', status='error', error=run_log.classify(error),
                              duration_ms=int((time.monotonic()-started)*1000))
                raise
            status = 'ok'
            if operation in {'translate', 'review'} and isinstance(result, str):
                if result.startswith('已暂停'):
                    status = 'cancelled'
                elif result.startswith(('部分未完成', '复核部分未完成')):
                    status = 'partial'
            run_log.write(operation + '_end', status=status, error='none',
                          duration_ms=int((time.monotonic()-started)*1000))
            return result
        return wrapper
    return decorate


class Project:
    @_logged_operation('scan')
    def __init__(self, folder: str, target: str):
        if not folder or not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", target):
            raise ValueError("请选择游戏目录和目标语言。")
        self.folder = Path(folder).resolve()
        self.target = target
        self.live = self.folder / "resources/app.asar"
        if not _normal_directory(self.live.parent) or not _normal_file(self.live):
            raise ValueError("找不到游戏的 resources/app.asar，请选择游戏安装根目录。")
        _prepare_data()
        self.memory = memory_dir()
        code = hashlib.sha256(os.fsencode(str(self.folder).casefold())).hexdigest()[:20]
        self.store = self.memory / "originals" / code
        self.record = self.live.with_name("AttorneyAdventureTranslator.install.json")
        self.current = _sha(self.live)
        self.installed = False
        source = self.folder
        # A scan never writes to the game folder. Older installations may
        # still have both their record and archive in the translation library.
        self._original_path = self.live
        for record in (self.record, self.store / "install.json"):
            if not os.path.lexists(record):
                continue
            if not _normal_file(record):
                raise ValueError("原版文件校验失败。")
            state = json.loads(record.read_text(encoding="utf-8-sig"))
            if not isinstance(state, dict) or not isinstance(state.get("patched"), list):
                raise ValueError("原版文件校验失败。")
            if self.current not in state["patched"]:
                continue
            original = state.get("original")
            if not isinstance(original, str) or not re.fullmatch(r"[0-9a-f]{64}", original):
                raise ValueError("原版文件校验失败。")
            source = self._backup_path(original)
            if not os.path.lexists(source):
                source = self.store / original / "resources/app.asar"
            if not _normal_file(source):
                raise ValueError("找不到原版包。请通过 Steam 验证游戏文件。")
            if _sha(source) != original:
                raise ValueError("原版文件校验失败。")
            self._original_path = source
            self.installed = True
            break
        self.scan = game.scan(str(source))
        if self.scan.fingerprint != (state["original"] if self.installed else self.current):
            raise ValueError("读取期间游戏文件发生变化，请重新扫描。")
        self.version = self.scan.version
        self.entries = [dict(x, translation="", locked=False, previous="") for x in self.scan.entries]
        self.by_id = {x["id"]: x for x in self.entries}
        self.collect_runtime = False
        import runtime_store
        runtime_store.restore(self)
        distinct_keys = Counter(x["key"] for x in self.entries)
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            self.review_remaining = self._review_count(db)
            rows = db.execute("SELECT id, source, hint, translation, locked FROM memory "
                              "WHERE lang=? ORDER BY rowid DESC", (target,))
            hints = defaultdict(set)
            for key, source_text, hint, text, locked in rows:
                entry = self.by_id.get(key)
                if entry and entry["source"] == source_text:
                    entry.update(translation=text, locked=bool(locked))
                elif hint:
                    hints[hint].add(text)
            pending = {row[0] for row in db.execute(
                "SELECT id FROM pending WHERE lang=? AND version=?", (target, self.scan.fingerprint)
            )}
            active_pending = {key for key in pending if key in self.by_id and not self.by_id[key]["locked"]}
            stale_pending = pending - active_pending
            if stale_pending:
                db.executemany("DELETE FROM pending WHERE lang=? AND version=? AND id=?",
                               ((target, self.scan.fingerprint, key) for key in stale_pending))
            self.unfinished_ids = active_pending
        for entry in self.entries:
            candidates = hints.get(entry["key"])
            if (not entry["translation"] and distinct_keys[entry["key"]] == 1
                    and candidates and len(candidates) == 1):
                entry["previous"] = next(iter(candidates))

    def runtime_items(self, *, refresh=False):
        import runtime_store
        return runtime_store.items(self, refresh)

    def runtime_log_near_limit(self):
        import runtime_store
        return runtime_store.near_limit(self)

    def runtime_ignore(self, ids, ignored=True):
        import runtime_store
        return runtime_store.ignore(self, ids, ignored)

    def runtime_add(self, ids):
        import runtime_store
        return runtime_store.add(self, ids)

    def runtime_clear(self):
        import runtime_store
        return runtime_store.clear(self)

    @contextmanager
    def _database(self):
        try:
            self.memory.mkdir(exist_ok=True, parents=True)
            connection = sqlite3.connect(self.memory / "translations.db", timeout=15)
        except PermissionError as error:
            raise OSError(_WRITABLE_FOLDER) from error
        except sqlite3.OperationalError as error:
            raise ValueError(f"无法打开译文库：{error}") from error
        with closing(connection) as db, db:
            try:
                db.execute("""CREATE TABLE IF NOT EXISTS memory (
                    lang TEXT, id TEXT, source TEXT, hint TEXT, translation TEXT, locked INTEGER,
                    PRIMARY KEY(lang,id))""")
                db.execute("""CREATE TABLE IF NOT EXISTS pending (
                    lang TEXT, version TEXT, id TEXT, PRIMARY KEY(lang,version,id))""")
                db.execute("""CREATE TABLE IF NOT EXISTS reviews (
                    lang TEXT, version TEXT, id TEXT, baseline TEXT, status TEXT,
                    proposed TEXT DEFAULT '', reason TEXT DEFAULT '', context_count INTEGER DEFAULT 0,
                    PRIMARY KEY(lang,version,id))""")
            except sqlite3.OperationalError as error:
                raise ValueError(f"无法打开译文库：{error}") from error
            db.execute("""CREATE TABLE IF NOT EXISTS batch_jobs (
                lang TEXT, version TEXT, address TEXT, provider TEXT, batch_id TEXT, payload TEXT,
                PRIMARY KEY(lang,version))""")
            db.execute("""CREATE TABLE IF NOT EXISTS shared_baseline (
                lang TEXT, id TEXT, source TEXT, translation TEXT, revision INTEGER,
                PRIMARY KEY(lang,id))""")
            yield db

    def batch_pending(self):
        import batch_jobs
        return batch_jobs.pending(self)

    def batch_operation(self):
        import batch_jobs
        return batch_jobs.operation(self)

    def batch_forget(self):
        ids = []
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM batch_jobs WHERE lang=? AND version=?", self._review_key).fetchone()
            if row and isinstance(row[0], str):
                try:
                    payload = json.loads(row[0])
                except (ValueError, TypeError, RecursionError):
                    payload = None
                if isinstance(payload, dict):
                    groups = payload.get("groups", payload) if payload.get("_operation", "translate") == "translate" else {}
                    for items in groups.values() if isinstance(groups, dict) else ():
                        if not isinstance(items, list):
                            continue
                        for item in items:
                            if isinstance(item, dict) and isinstance(item.get("id"), str):
                                ids.append(item["id"])
            db.execute("DELETE FROM batch_jobs WHERE lang=? AND version=?", self._review_key)
            if ids:
                db.executemany("DELETE FROM pending WHERE lang=? AND version=? AND id=?",
                               ((*self._review_key, key) for key in dict.fromkeys(ids)))
        self.unfinished_ids.difference_update(ids)

    def batch_translate(self, config, force, cancel, progress):
        import batch_jobs
        return batch_jobs.run(self, config, force, cancel, progress)

    def batch_review(self, config, cancel, progress):
        import batch_jobs
        return batch_jobs.run(self, config, False, cancel, progress, kind="review")

    @property
    def _review_key(self):
        return self.target, self.scan.fingerprint

    def _review_count(self, db):
        return db.execute("SELECT count(*) FROM reviews WHERE lang=? AND version=? AND status='queued'",
                          self._review_key).fetchone()[0]

    def _commit(self, updates, *, manual=False, only_empty=False):
        accepted = []
        skipped = []
        with self._database() as db:
            for key, text, locked in updates:
                entry = self.by_id[key]
                if not text and manual:
                    db.execute("DELETE FROM memory WHERE lang=? AND id=?", (self.target, key))
                    locked = False
                else:
                    _check(entry, text)
                    condition = ("memory.locked=0 AND (memory.translation IS NULL OR memory.translation='') "
                                 "AND memory.source=excluded.source" if only_empty
                                 else "memory.locked=0 OR ?")
                    params = (self.target, key, entry["source"], entry["key"], text, int(locked))
                    cursor = db.execute("""INSERT INTO memory VALUES (?,?,?,?,?,?)
                        ON CONFLICT(lang,id) DO UPDATE SET translation=excluded.translation,
                        locked=excluded.locked WHERE """ + condition,
                        params if only_empty else (*params, manual))
                    if not cursor.rowcount:
                        if not manual:
                            skipped.append(key)
                        continue
                accepted.append((entry, text, locked))
                if only_empty:
                    db.execute("""INSERT INTO shared_baseline VALUES (?,?,?,?,1)
                        ON CONFLICT(lang,id) DO UPDATE SET source=excluded.source,
                        translation=excluded.translation, revision=1""",
                        (self.target, key, entry["source"], text))
            db.executemany("DELETE FROM pending WHERE lang=? AND version=? AND id=?",
                           ((self.target, self.scan.fingerprint, x["id"]) for x, _, _ in accepted))
            if skipped and not only_empty:
                db.executemany("DELETE FROM pending WHERE lang=? AND version=? AND id=?",
                               ((self.target, self.scan.fingerprint, key) for key in skipped))
        for entry, text, locked in accepted:
            entry.update(translation=text, locked=bool(locked))
            self.unfinished_ids.discard(entry["id"])
        if not only_empty:
            for key in skipped:
                self.unfinished_ids.discard(key)
        return len(accepted)

    def edit(self, id, translation, locked):
        self._commit([(id, translation, locked)], manual=True)

    def _export_path(self, output):
        path = Path(output).resolve()
        if (path.is_relative_to(self.folder) or path.is_relative_to(self.memory.resolve())
                or path == (DATA / "config.json").resolve()):
            raise ValueError("请导出到游戏和程序数据目录以外的位置。")
        return path

    def memory_filename(self, today=None):
        today = today or date.today()
        def safe(value):
            result = re.sub(r"[^A-Za-z0-9._-]", "_", str(value)).strip(". ")
            return result or "unknown"
        return f"{safe(self.target)}{safe(self.version)}({today:%y%m%d}).json"

    def export_memory(self, path):
        rows = [{k: entry[k] for k in ("id","source","context","translation","locked")}
                for entry in self.entries if entry["translation"]]
        _write_json(self._export_path(path), {"language": self.target, "game_version": self.version,
                                             "export_date": date.today().isoformat(), "entries": rows})

    def _read_import(self, path):
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_IMPORT_BYTES + 1)
        if len(raw) > MAX_IMPORT_BYTES:
            raise ValueError("译文包格式不正确。")

        def unique(pairs):
            obj = {}
            for k, v in pairs:
                if k in obj:
                    raise ValueError("译文包格式不正确。")
                obj[k] = v
            return obj
        try:
            obj = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
        except (UnicodeError, ValueError, RecursionError) as error:
            raise ValueError("译文包格式不正确。") from error
        if not isinstance(obj, dict):
            raise ValueError("译文包格式不正确。")
        return raw, obj

    def _shared_v2(self, raw, obj):
        if obj.get("format") != "attorney-adventure-translations-v2":
            return None
        required = {"format", "language", "revision", "entries"}
        if (set(obj) not in (required, required | {"game_version", "release_date"})
                or obj["language"] != self.target or not isinstance(obj["entries"], list)
                or not isinstance(obj["revision"], str)):
            raise ValueError("译文包格式不正确。")
        if "game_version" in obj:
            if (not isinstance(obj["game_version"], str) or not obj["game_version"].strip()
                    or re.search(r"[\x00-\x1f\ud800-\udfff]", obj["game_version"])
                    or not isinstance(obj["release_date"], str)
                    or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", obj["release_date"])):
                raise ValueError("译文包格式不正确。")
            try:
                date.fromisoformat(obj["release_date"])
            except ValueError as error:
                raise ValueError("译文包格式不正确。") from error
        match = re.fullmatch(re.escape(self.target) + r"-r([1-9][0-9]*)", obj["revision"])
        if not match or len(match.group(1)) > 19 or int(match.group(1)) > 9223372036854775807:
            raise ValueError("译文包格式不正确。")
        seen = set()
        for row in obj["entries"]:
            if (not isinstance(row, dict) or set(row) not in ({"id", "translation"}, {"id", "translation", "previous_sha256"})
                    or not isinstance(row["id"], str) or not re.fullmatch(r"[0-9a-f]{32}", row["id"])
                    or row["id"] in seen or not isinstance(row["translation"], str)
                    or not row["translation"].strip() or "\0" in row["translation"]
                    or ("previous_sha256" in row and (not isinstance(row["previous_sha256"], str)
                        or not re.fullmatch(r"[0-9a-f]{64}", row["previous_sha256"])) )):
                raise ValueError("译文包格式不正确。")
            try:
                row["translation"].encode("utf-8")
            except UnicodeEncodeError:
                raise ValueError("译文包格式不正确。") from None
            seen.add(row["id"])
            if row["id"] in self.by_id:
                _check(self.by_id[row["id"]], row["translation"])
        return obj, int(match.group(1)), hashlib.sha256(raw).hexdigest()

    def _shared_v2_rows(self, db, obj, revision):
        rows = []
        version_mismatch = "game_version" in obj and obj["game_version"] != self.version
        current_rows = {r[0]: r[1:] for r in db.execute(
            "SELECT id,source,translation,locked FROM memory WHERE lang=?", (self.target,))}
        baselines = {r[0]: r[1:] for r in db.execute(
            "SELECT id,source,translation,revision FROM shared_baseline WHERE lang=?", (self.target,))}
        for row in obj["entries"]:
            entry = self.by_id.get(row["id"])
            if not entry:
                continue
            current = current_rows.get(row["id"])
            baseline = baselines.get(row["id"])
            old = current[1] if current else ""
            inferred = False
            if current and current[2]:
                kind = "locked"
            elif current and current[0] != entry["source"]:
                kind = "conflict"
            elif baseline and revision < baseline[2]:
                kind = "conflict"
            elif not old:
                kind = "fill"
            elif old == row["translation"]:
                continue
            elif version_mismatch:
                kind = "conflict"
            elif baseline:
                kind = "update" if (baseline[0] == entry["source"] and baseline[1] == old
                                     and revision > baseline[2]) else "conflict"
            else:
                inferred = (row.get("previous_sha256") == hashlib.sha256(old.encode("utf-8")).hexdigest())
                kind = "update" if inferred else "conflict"
            rows.append(dict(id=row["id"], source=entry["source"], old=old, new=row["translation"],
                             kind=kind, inferred=inferred))
        return rows

    def preview_shared_update(self, path):
        raw, obj = self._read_import(path)
        pack = self._shared_v2(raw, obj)
        if pack is None:
            return None
        obj, revision, digest = pack
        with self._database() as db:
            rows = self._shared_v2_rows(db, obj, revision)
        result = {kind + "_count": sum(x["kind"] == kind for x in rows)
                  for kind in ("fill", "update", "conflict", "locked")}
        preview_digest = hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        result.update(examples=rows, package_sha256=digest, preview_sha256=preview_digest,
                      game_version=obj.get("game_version"), release_date=obj.get("release_date"),
                      revision=obj["revision"],
                      version_mismatch=("game_version" in obj and obj["game_version"] != self.version))
        return result

    def import_memory(self, path, *, expected_package_sha256=None, allow_updates=False, expected_preview_sha256=None):
        raw, obj = self._read_import(path)
        pack = self._shared_v2(raw, obj)
        if pack is None and expected_package_sha256 is not None:
            raise ValueError("译文包已发生变化，请重新预览。")
        if pack is not None:
            obj, revision, digest = pack
            if expected_package_sha256 is not None and expected_package_sha256 != digest:
                raise ValueError("译文包已发生变化，请重新预览。")
            accepted = []
            with self._database() as db:
                db.execute("BEGIN IMMEDIATE")
                rows = self._shared_v2_rows(db, obj, revision)
                current_preview = hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
                if allow_updates and (expected_package_sha256 != digest or expected_preview_sha256 != current_preview):
                    raise ValueError("译文状态已发生变化，请重新预览。")
                for row in rows:
                    if row["kind"] != "fill" and not (row["kind"] == "update" and allow_updates and expected_package_sha256 == digest):
                        continue
                    entry = self.by_id[row["id"]]
                    cursor = db.execute("""INSERT INTO memory VALUES (?,?,?,?,?,0)
                        ON CONFLICT(lang,id) DO UPDATE SET translation=excluded.translation
                        WHERE memory.source=excluded.source AND memory.locked=0 AND memory.translation=?""",
                        (self.target, row["id"], entry["source"], entry["key"], row["new"], row["old"]))
                    if not cursor.rowcount:
                        continue
                    db.execute("""INSERT INTO shared_baseline VALUES (?,?,?,?,?)
                        ON CONFLICT(lang,id) DO UPDATE SET source=excluded.source,
                        translation=excluded.translation, revision=excluded.revision""",
                        (self.target, row["id"], entry["source"], row["new"], revision))
                    db.execute("DELETE FROM pending WHERE lang=? AND version=? AND id=?",
                               (self.target, self.scan.fingerprint, row["id"]))
                    accepted.append(row)
            for row in accepted:
                self.by_id[row["id"]].update(translation=row["new"], locked=False)
                self.unfinished_ids.discard(row["id"])
            return len(accepted)

        if "format" in obj:
            if (set(obj) != {"format", "language", "entries"}
                    or obj["format"] != "attorney-adventure-translations-v1"
                    or not isinstance(obj["entries"], list)):
                raise ValueError("译文包格式不正确。")
            if obj["language"] != self.target:
                raise ValueError("译文库语言与当前选择不一致。")
            updates, seen = [], set()
            for row in obj["entries"]:
                if (not isinstance(row, dict) or set(row) != {"id", "translation"}
                        or not isinstance(row["id"], str)
                        or not re.fullmatch(r"[0-9a-f]{32}", row["id"])
                        or row["id"] in seen):
                    raise ValueError("译文包格式不正确。")
                seen.add(row["id"])
                text = row["translation"]
                if not isinstance(text, str) or not text.strip() or "\0" in text:
                    raise ValueError("译文为空或格式不正确。")
                try:
                    text.encode("utf-8")
                except UnicodeEncodeError:
                    raise ValueError("译文包格式不正确。") from None
                entry = self.by_id.get(row["id"])
                if entry and not entry["locked"] and not entry["translation"]:
                    _check(entry, text)
                    updates.append((row["id"], text, False))
            return self._commit(updates, only_empty=True)
        if obj.get("language") != self.target:
            raise ValueError("译文库语言与当前选择不一致。")
        entries = obj.get("entries")
        if not isinstance(entries, list):
            raise ValueError("译文包格式不正确。")
        updates = []
        for row in entries:
            if (not isinstance(row, dict)
                    or not isinstance(row.get("id"), str)
                    or not isinstance(row.get("source"), str)
                    or not isinstance(row.get("translation"), str)):
                raise ValueError("译文包格式不正确。")
            try:
                row["translation"].encode("utf-8")
            except UnicodeEncodeError:
                raise ValueError("译文包格式不正确。") from None
            entry = self.by_id.get(row["id"])
            if entry and entry["source"] == row["source"] and not entry["locked"]:
                updates.append((row["id"], row["translation"], bool(row.get("locked"))))
        return self._commit(updates)

    @_logged_operation('translate')
    def translate(self, config, force, cancel, progress):
        only = set(config.get("only_ids", self.by_id))
        pending = [x for x in self.entries if x["id"] in only and not x["locked"]
                   and (force or not x["translation"])]
        if not pending:
            locked_ids = {x["id"] for x in self.entries if x["id"] in only and x["locked"]}
            if locked_ids:
                with self._database() as db:
                    db.executemany("DELETE FROM pending WHERE lang=? AND version=? AND id=?",
                                   ((self.target, self.scan.fingerprint, key) for key in locked_ids))
                self.unfinished_ids.difference_update(locked_ids)
            return "没有需要翻译的条目。"
        with self._database() as db:
            db.executemany("INSERT OR IGNORE INTO pending VALUES (?,?,?)",
                           ((self.target, self.scan.fingerprint, x["id"]) for x in pending))
        self.unfinished_ids.update(x["id"] for x in pending)
        config = dict(config, accept_partial_results=True)
        return _run_batches(
            _translation_batches(self.scan, _charge_context(self, pending), config),
            lambda batch, settings: engine.translate(batch, self.target, settings, cancel),
            lambda batch, result, settings: self._commit([(key, text, False) for key, text in result.items()]),
            config, cancel, progress, total=len(pending),
        )

    def review_ready_count(self):
        """Count the next review queue without altering review state."""
        with self._database() as db:
            states = {key: (baseline, status) for key, baseline, status in db.execute(
                "SELECT id, baseline, status FROM reviews WHERE lang=? AND version=?", self._review_key)}
            queued = {key for key, (_, status) in states.items() if status == "queued"}
            current = {key: (source, text) for key, source, text in db.execute(
                "SELECT id, source, translation FROM memory WHERE lang=? AND locked=0 AND translation<>''", (self.target,))}
            return sum(1 for entry in self.entries
                if entry['id'] in current and current[entry['id']][0] == entry['source']
                and (not queued or entry['id'] in queued)
                and (bool(queued) or states.get(entry['id']) != (current[entry['id']][1], 'suggested')))

    def _queue_review(self, only_ids=None):
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            states = {key: (baseline, status) for key, baseline, status in db.execute(
                "SELECT id, baseline, status FROM reviews WHERE lang=? AND version=?", self._review_key
            )}
            queued = {key for key, (_, status) in states.items() if status == "queued"}
            current = {key: (source, text) for key, source, text in db.execute(
                "SELECT id, source, translation FROM memory WHERE lang=? AND locked=0 AND translation<>''",
                (self.target,),
            )}
            pending = []
            for entry in self.entries:
                key = entry["id"]
                source, text = current.get(key, ("", ""))
                if only_ids is not None and key not in only_ids:
                    continue
                if not text or source != entry["source"] or (queued and key not in queued):
                    continue
                if not queued and states.get(key) == (text, "suggested"):
                    continue
                pending.append(dict(entry, translation=text))
            if only_ids is None:
                db.execute("DELETE FROM reviews WHERE lang=? AND version=? AND status='queued'", self._review_key)
            db.executemany("""INSERT INTO reviews (lang,version,id,baseline,status)
                VALUES (?,?,?,?,'queued') ON CONFLICT(lang,version,id) DO UPDATE SET
                baseline=excluded.baseline,status='queued',proposed='',reason='',context_count=0""",
                ((*self._review_key, entry["id"], entry["translation"]) for entry in pending))
        self.review_remaining = len(pending)
        return pending

    def _save_reviews(self, batch, result, settings):
        references = {(item["source"], item["context"]) for window in settings.get("batch_context", ())
                      for side in ("before", "after", "related") for item in window.get(side, ())}
        references.difference_update((entry["source"], entry["context"]) for entry in batch)
        accepted = 0
        with self._database() as db:
            for entry in batch:
                key, baseline = entry["id"], entry["translation"]
                verdict = result[key]
                proposed = verdict["translation"]
                if proposed:
                    _check(entry, proposed)
                changed = bool(proposed and proposed != baseline)
                reason = verdict["reason"] if changed else ""
                cursor = db.execute("""UPDATE reviews SET status=?,proposed=?,reason=?,context_count=?
                    WHERE lang=? AND version=? AND id=? AND baseline=? AND status='queued'""",
                    ("suggested" if changed else "kept", proposed if changed else "", reason, len(references),
                     *self._review_key, key, baseline))
                accepted += cursor.rowcount
            remaining = self._review_count(db)
        self.review_remaining = remaining
        return accepted

    @_logged_operation('review')
    def review(self, config, cancel, progress):
        if config.get("mode") == "hybrid":
            config = config | config["secondary"]
        config = dict(config, accept_partial_results=True)
        engine.validate_review_config(config)
        pending = self._queue_review()
        if not pending:
            return "没有可复核的现有译文。"
        return _run_batches(
            _review_batches(self.scan, _charge_context(self, pending, review=True), config),
            lambda batch, settings: engine.review(batch, self.target, settings, cancel),
            self._save_reviews, config, cancel, progress, total=len(pending), review=True,
        )

    def review_suggestions(self):
        with self._database() as db:
            rows = {key: (baseline, proposed, reason, count, stale) for key, baseline, proposed, reason, count, stale
                    in db.execute("""SELECT r.id,r.baseline,r.proposed,r.reason,r.context_count,
                        m.id IS NULL OR m.locked<>0 OR m.translation<>r.baseline
                        FROM reviews r LEFT JOIN memory m ON m.lang=r.lang AND m.id=r.id
                        WHERE r.lang=? AND r.version=? AND r.status='suggested'""", self._review_key)}
        suggestions = []
        for entry in self.entries:
            if entry["id"] in rows:
                baseline, proposed, reason, count, stale = rows[entry["id"]]
                suggestions.append({"id": entry["id"], "source": entry["source"], "translation": baseline,
                                    "proposed": proposed, "reason": reason, "stale": bool(stale),
                                    "context_count": count})
        groups = game.review_groups(self.scan, suggestions)
        for number, group in enumerate(groups, 1):
            if len(group) > 1:
                for suggestion in group:
                    suggestion["group"] = number
        return [suggestion for group in groups for suggestion in group]

    def apply_reviews(self, ids):
        updates = {}
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            for key in dict.fromkeys(ids):
                entry = self.by_id.get(key)
                row = db.execute("""SELECT baseline,proposed FROM reviews
                    WHERE lang=? AND version=? AND id=? AND status='suggested'""",
                    (*self._review_key, key)).fetchone()
                if entry is None or row is None:
                    raise ValueError("待应用的建议已变化，请重新打开复核列表。")
                baseline, proposed = row
                _check(entry, proposed)
                cursor = db.execute("""UPDATE memory SET translation=?
                    WHERE lang=? AND id=? AND source=? AND translation=? AND locked=0""",
                    (proposed, self.target, key, entry["source"], baseline))
                if cursor.rowcount != 1:
                    raise ValueError("应用失败。部分译文已修改或锁定，请重新复核。")
                db.execute("UPDATE reviews SET status='applied' WHERE lang=? AND version=? AND id=?",
                           (*self._review_key, key))
                updates[key] = proposed
        for key, proposed in updates.items():
            self.by_id[key]["translation"] = proposed
        return len(updates)

    def dismiss_reviews(self, ids):
        with self._database() as db:
            cursor = db.executemany("""UPDATE reviews SET status='dismissed'
                WHERE lang=? AND version=? AND id=? AND status='suggested'""",
                ((*self._review_key, key) for key in dict.fromkeys(ids)))
            return cursor.rowcount

    def _render(self, path):
        self._check_live()
        if self._original_path != self.live and (
                not _normal_file(self._original_path) or _sha(self._original_path) != self.scan.fingerprint):
            raise ValueError("原版文件校验失败。")
        translations = {x["id"]: x["translation"] for x in self.entries if x["translation"]}
        if not translations:
            raise ValueError("还没有可应用的译文。请先翻译或导入译文。")
        for key, text in translations.items():
            _check(self.by_id[key], text)
        path.unlink(missing_ok=True)
        locked_ids = {entry['id'] for entry in self.entries if entry.get('locked')}
        count = game.build(self.scan, translations, self.target, str(path),
                           collect_runtime=self.collect_runtime, locked_ids=locked_ids)
        if not count or not path.stat().st_size:
            raise ValueError("未能写入任何译文。")
        return count

    def build(self, output):
        path = self._export_path(output)
        with _temporary(path.parent) as tmp:
            count = self._render(tmp)
            os.replace(tmp, path)
        return count

    def _check_live(self):
        if (not _normal_directory(self.live.parent) or not _normal_file(self.live)
                or _sha(self.live) != self.current):
            raise ValueError("游戏已更新或被其他程序修改，请重新扫描。")

    def _backup_path(self, original):
        return self.live.with_name(f"app.asar.{original}.bak")

    def _ensure_backup(self):
        original = self.scan.fingerprint
        archive = self._backup_path(original)
        if not os.path.lexists(archive):
            source = self._original_path
            if not _normal_file(source):
                raise ValueError("找不到原版包。请通过 Steam 验证游戏文件。")
            with _temporary(self.live.parent) as tmp:
                shutil.copyfile(source, tmp)
                if _sha(tmp) != original:
                    raise ValueError("原版文件已变化，请重新扫描。")
                # Windows rename only publishes a complete copy and never
                # replaces a competing installer's existing backup.
                try:
                    os.rename(tmp, archive)
                except FileExistsError:
                    pass
        if not _normal_file(archive) or _sha(archive) != original:
            raise ValueError("原版文件校验失败。")
        return archive

    @contextmanager
    def _deploy(self):
        # A second window must recheck Steam's file after the first one commits.
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            self._check_live()
            yield

    @_logged_operation('install')
    def install(self):
        self._check_live()
        with _temporary(self.live.parent) as tmp:
            count = self._render(tmp)
            patched = _sha(tmp)
            original = self.scan.fingerprint
            archive = self._ensure_backup()
            source_scan = self.scan if self._original_path == archive else game.scan(str(archive))
            if source_scan.fingerprint != original:
                raise ValueError("原版文件已变化，请重新扫描。")
            with self._deploy():
                if os.path.lexists(self.record) and not _normal_file(self.record):
                    raise ValueError("原版文件校验失败。")
                versions = [patched, self.current] if self.installed else [patched]
                _write_json(self.record, {"original": original, "patched": versions})
                self._check_live()
                os.replace(tmp, self.live)
                self.current, self.installed, self.scan = patched, True, source_scan
                self._original_path = archive
        return count

    @_logged_operation('restore')
    def restore(self):
        if not self.installed:
            raise ValueError("本次扫描未检测到本工具安装的汉化。")
        self._check_live()
        with _temporary(self.live.parent) as tmp:
            if not _normal_file(self._original_path):
                raise ValueError("原版文件校验失败。")
            shutil.copyfile(self._original_path, tmp)
            if _sha(tmp) != self.scan.fingerprint:
                raise ValueError("原版文件校验失败。")
            with self._deploy():
                os.replace(tmp, self.live)
                self.current, self.installed = self.scan.fingerprint, False
