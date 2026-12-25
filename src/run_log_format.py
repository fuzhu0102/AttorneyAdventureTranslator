"""Render whitelisted diagnostic log records without exposing raw text."""
from datetime import datetime
import json

_EVENTS = {
    'scan_start': ('开始扫描', 'Scan started'), 'scan_end': ('扫描结束', 'Scan finished'),
    'translate_start': ('开始翻译', 'Translation started'), 'translate_end': ('翻译结束', 'Translation finished'),
    'review_start': ('开始复核', 'Review started'), 'review_end': ('复核结束', 'Review finished'),
    'batch_start': ('开始批次', 'Batch started'), 'batch_end': ('批次结束', 'Batch finished'),
    'http_retry': ('请求重试', 'Request retry'), 'async_start': ('开始异步任务', 'Async job started'),
    'async_end': ('异步任务结束', 'Async job finished'), 'install_start': ('开始安装', 'Installation started'),
    'install_end': ('安装结束', 'Installation finished'), 'restore_start': ('开始还原', 'Restore started'),
    'restore_end': ('还原结束', 'Restore finished'),
}
_STATUS = {'ok': ('成功','Succeeded'), 'error': ('失败','Failed'), 'cancelled': ('已暂停或取消','Paused or canceled'), 'partial': ('部分完成','Partially completed')}
_ERROR = {'none': ('无','None'), 'timeout': ('超时','Timeout'), 'http': ('HTTP 错误','HTTP error'),
          'connection': ('连接中断','Connection error'), 'parse': ('解析失败','Parse error'), 'format': ('格式错误','Invalid format'),
          'placeholder': ('占位符错误','Placeholder error'), 'quota': ('额度不足','Quota error'), 'io': ('文件读写失败','File I/O error'), 'other': ('其他错误','Other error')}
_OPERATION = {'translate': ('翻译','Translation'), 'review': ('复核','Review'), 'submit': ('提交','Submission'), 'poll': ('查询','Check')}
_NUMERIC = {'batch': ('批次','Batch'), 'count': ('条目','Entries'), 'accepted': ('已接受','Accepted'),
            'rejected': ('未接受','Not accepted'), 'retry': ('重试','Retry'), 'attempt': ('尝试','Attempt'),
            'duration_ms': ('耗时','Duration'), 'http_status': ('HTTP 状态','HTTP status')}


def format_recent(text: str, language: str = 'zh-CN') -> str:
    index = 1 if language.lower().startswith('en') else 0
    lines = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
            if not isinstance(row, dict) or row.get('event') not in _EVENTS:
                continue
            timestamp = datetime.fromisoformat(row['time'])
            if timestamp.tzinfo is None:
                continue
            parts = [timestamp.astimezone().strftime('%Y-%m-%d %H:%M:%S'), _EVENTS[row['event']][index]]
            for key, labels in _NUMERIC.items():
                value = row.get(key)
                if type(value) is int and 0 <= value <= 1000000000:
                    suffix = (' 毫秒' if index == 0 else ' ms') if key == 'duration_ms' else ''
                    parts.append(f'{labels[index]}: {value:,}{suffix}')
            for key, mapping, labels in (('status',_STATUS,('结果','Result')), ('error',_ERROR,('原因','Reason')), ('operation',_OPERATION,('操作','Operation'))):
                value = row.get(key)
                if isinstance(value,str) and value in mapping:
                    parts.append(f'{labels[index]}: {mapping[value][index]}')
            lines.append(' · '.join(parts))
        except (ValueError, TypeError, KeyError, OverflowError, OSError):
            continue
    return '\n'.join(lines)
