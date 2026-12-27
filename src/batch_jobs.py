import json
import re
import uuid

import engine
from batch_api import BatchAPI


def pending(project):
    with project._database() as db:
        return db.execute('SELECT 1 FROM batch_jobs WHERE lang=? AND version=?', project._review_key).fetchone() is not None


def _log(event, **fields):
    try:
        import run_log
        run_log.write(event, **fields)
    except Exception:
        pass


def run(project, config, force, cancel, progress):
    try:
        operation = 'poll' if pending(project) else 'submit'
    except Exception:
        operation = 'poll' if config.get('batch_action') == 'check' else 'submit'
    details = {'status': 'ok'}
    _log('async_start', operation=operation)
    try:
        return _run(project, config, force, cancel, progress, details)
    except Exception as error:
        if isinstance(error, engine.CancelledError):
            details['status'] = 'cancelled'
            details['error'] = 'none'
        else:
            details['status'] = 'error'
            details['error'] = 'other'
            try:
                import run_log
                details['error'] = run_log.classify(error)
                if details['error'] == 'http':
                    status = re.search(r'\bHTTP\s+([1-5]\d\d)\b', str(error), re.I)
                    if status:
                        details['http_status'] = int(status.group(1))
            except Exception:
                pass
        raise
    finally:
        _log('async_end', operation=operation, **details)


def _run(project, config, force, cancel, progress, details):
    provider = config.get('provider')
    if provider not in ('OpenAI', 'Custom') or config.get('mode', 'quick') not in ('quick', 'context'):
        raise ValueError('异步批处理仅支持 OpenAI 或自定义服务的普通和上下文翻译。')
    base, _, model, options = engine._llm_settings(provider, config)
    api = BatchAPI(config)
    with project._database() as db:
        job = db.execute('SELECT address, provider, batch_id, payload FROM batch_jobs WHERE lang=? AND version=?', project._review_key).fetchone()
    if job and config.get('batch_action') == 'submit':
        raise ValueError('已有待查收的批处理，请先查收。')
    if not job and config.get('batch_action') == 'check':
        raise ValueError('当前没有待查收的批处理。')
    if not job:
        only = set(config.get('only_ids', project.by_id))
        rows = [dict(x) for x in project.entries if x['id'] in only and not x['locked'] and (force or not x['translation'])]
        if not rows:
            return '没有需要翻译的条目。'
        from backend import _charge_context, _translation_batches
        groups = list(_translation_batches(project.scan, _charge_context(project, rows), config))
        saved = {}
        requests = []
        for group, settings in groups:
            cid = uuid.uuid4().hex
            saved[cid] = [{'id': x['id'], 'source': x['source'], 'translation': x['translation']} for x in group]
            body = {'model': model, 'stream': False, 'messages': [
                {'role': 'system', 'content': engine._SYSTEM_PROMPT},
                {'role': 'user', 'content': engine._llm_text(group, settings, project.target, config.get('mode', 'quick'))}]}
            body.update(options)
            requests.append({'custom_id': cid, 'method': 'POST', 'url': '/v1/chat/completions', 'body': body})
        data = ('\n'.join(json.dumps(x, ensure_ascii=False) for x in requests) + '\n').encode('utf-8')
        if len(data) > 190_000_000 or len(requests) > 50_000:
            raise ValueError('批处理内容过多，请选择较少的条目后重试。')
        payload = json.dumps(saved, ensure_ascii=False)
        reservation = 'pending:' + uuid.uuid4().hex
        with project._database() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM batch_jobs WHERE lang=? AND version=?', project._review_key).fetchone():
                raise ValueError('已有待查收的批处理，请先查收。')
            db.execute('INSERT INTO batch_jobs VALUES (?,?,?,?,?,?)', (*project._review_key, base, provider, reservation, payload))
    else:
        rows = None
    if rows is not None:
        keep = False
        try:
            if cancel.is_set():
                details['status'] = 'cancelled'
                return '已取消提交。'
            progress(0, len(rows), '正在提交异步批处理…')
            if cancel.is_set():
                details['status'] = 'cancelled'
                return '已取消提交。'
            file_id = api.upload(data, cancel=cancel)
            if cancel.is_set():
                details['status'] = 'cancelled'
                return '已取消提交。'
            keep = True
            # A failed create may have succeeded remotely: retain the reservation to prevent duplicates.
            batch_id = api.create(file_id, cancel=cancel)
            with project._database() as db:
                updated = db.execute(
                    'UPDATE batch_jobs SET batch_id=? WHERE lang=? AND version=? AND batch_id=?',
                    (batch_id, *project._review_key, reservation)).rowcount
                if updated:
                    db.executemany('INSERT OR IGNORE INTO pending VALUES (?,?,?)',
                                   ((*project._review_key, x['id']) for x in rows))
            if not updated:
                raise ValueError(f'本地任务关联已变化；服务端任务 ID 为 {batch_id}，请到服务端检查。')
        finally:
            if not keep:
                with project._database() as db:
                    db.execute('DELETE FROM batch_jobs WHERE lang=? AND version=? AND batch_id=?',
                               (*project._review_key, reservation))
        project.unfinished_ids.update(x['id'] for x in rows)
        details['count'] = len(rows)
        return '批处理已提交，请稍后再次点击查收。'
    address, old_provider, batch_id, payload = job
    if (address, old_provider) != (base, provider):
        raise ValueError('待查收任务属于其他服务地址，请切换回原服务。')
    if not batch_id or batch_id.startswith('pending:'):
        raise ValueError('上次提交结果无法确认，为避免重复提交，已保留任务状态。请检查服务端任务。')
    if cancel.is_set():
        details['status'] = 'cancelled'
        return '已暂停查收。'
    status = api.retrieve(batch_id, cancel=cancel)
    state = status.get('status')
    if state not in ('completed', 'failed', 'expired', 'cancelled'):
        details['status'] = 'partial'
        return f'批处理仍在进行：{state or "未知状态"}。'
    saved = json.loads(payload)
    output = status.get('output_file_id')
    results = {}
    duplicates = set()
    if output:
        for line in api.download(output, cancel=cancel).splitlines():
            try:
                row = json.loads(line)
                cid = row.get('custom_id')
                if not isinstance(cid, str):
                    continue
                if cid in results:
                    duplicates.add(cid)
                elif cid in saved:
                    results[cid] = row
            except (ValueError, AttributeError, RecursionError):
                continue
    updates = []
    for cid, items in saved.items():
        row = results.get(cid, {}) if cid not in duplicates else {}
        response = row.get('response') or {}
        if not isinstance(response, dict) or response.get('status_code') != 200:
            continue
        entries = [project.by_id[item['id']] for item in items if item['id'] in project.by_id and project.by_id[item['id']]['source'] == item['source']]
        try:
            result = engine._partial_llm_result(provider, response.get('body'), entries, 'translations',
                lambda entry, item, ordinal: engine._validated_translation(entry, item.get('translation'), ordinal, target=project.target))
        except (ValueError, TypeError, AttributeError, KeyError):
            continue
        baselines = {item['id']: item['translation'] for item in items}
        from backend import _check
        for key, value in result.accepted.items():
            try:
                value.encode('utf-8')
                _check(project.by_id[key], value)
            except (ValueError, UnicodeError):
                continue
            updates.append((key, value, baselines[key]))
    accepted = []
    with project._database() as db:
        db.execute('BEGIN IMMEDIATE')
        current = db.execute('SELECT batch_id FROM batch_jobs WHERE lang=? AND version=?', project._review_key).fetchone()
        if not current or current[0] != batch_id:
            return '任务关联已变化，未保存本次查收结果。'
        for key, text, baseline in updates:
            entry = project.by_id[key]
            existing = db.execute('SELECT source,translation,locked FROM memory WHERE lang=? AND id=?', (project.target, key)).fetchone()
            changed = existing and (existing[0] != entry['source']
                                    or existing[1] != baseline or existing[2])
            if (entry['locked'] or entry['translation'] != baseline
                    or changed or (not existing and baseline)):
                continue
            db.execute('INSERT INTO memory VALUES (?,?,?,?,?,0) '
                       'ON CONFLICT(lang,id) DO UPDATE SET translation=excluded.translation,locked=0',
                       (project.target, key, entry['source'], entry['key'], text))
            db.execute('DELETE FROM pending WHERE lang=? AND version=? AND id=?', (*project._review_key, key))
            accepted.append((key, text))
        db.execute('DELETE FROM batch_jobs WHERE lang=? AND version=?', project._review_key)
    for key, text in accepted:
        project.by_id[key]['translation'] = text
        project.unfinished_ids.discard(key)
    count = len(accepted)
    total = sum(map(len, saved.values()))
    details.update(count=total, accepted=count, rejected=total-count,
                   status='ok' if count == total else 'partial')
    progress(total, total, f'已保存 {count} 条，其余留待补译。')
    return f'批处理{("完成" if state == "completed" else "结束（" + state + "）")}，已保存 {count}/{total} 条，其余留待补译。'
