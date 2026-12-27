import json
import re
import uuid

import engine
from batch_api import BatchAPI, batch_base_url


def pending(project):
    with project._database() as db:
        return db.execute('SELECT 1 FROM batch_jobs WHERE lang=? AND version=?', project._review_key).fetchone() is not None


def operation(project):
    with project._database() as db:
        row = db.execute('SELECT substr(payload,1,96) FROM batch_jobs WHERE lang=? AND version=?', project._review_key).fetchone()
    if not row:
        return None
    match = re.match(r'^\s*\{\s*"_operation"\s*:\s*"([^"]*)"', row[0])
    if not match:
        return 'translate'
    if match.group(1) not in ('translate', 'review'):
        raise ValueError('无效的批处理类型。')
    return match.group(1)


def _log(event, **fields):
    try:
        import run_log
        run_log.write(event, **fields)
    except Exception:
        pass


def run(project, config, force, cancel, progress, kind="translate"):
    try:
        operation = 'poll' if pending(project) else 'submit'
    except Exception:
        operation = 'poll' if config.get('batch_action') == 'check' else 'submit'
    details = {'status': 'ok'}
    _log('async_start', operation=operation)
    try:
        return _run(project, config, force, cancel, progress, details, kind)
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


def _run(project, config, force, cancel, progress, details, kind):
    provider = config.get('provider')
    if provider not in ('OpenAI', 'Custom') or config.get('mode', 'quick') not in ('quick', 'context'):
        raise ValueError('异步批处理仅支持 OpenAI 或自定义服务的普通和上下文翻译。')
    if kind not in ('translate', 'review'):
        raise ValueError('无效的批处理类型。')
    _, _, model, options = engine._llm_settings(provider, config)
    base = batch_base_url(config)
    if kind == 'review':
        engine.validate_review_config(config)
    api = BatchAPI(config)
    engine._check_cancel(cancel)
    queued_review = None
    if kind == 'review' and not pending(project) and config.get('batch_action') != 'check':
        only = set(config['only_ids']) if 'only_ids' in config else None
        queued_review = project._queue_review(only)
    with project._database() as db:
        job = db.execute('SELECT address, provider, batch_id, payload FROM batch_jobs WHERE lang=? AND version=?', project._review_key).fetchone()
    if job:
        stored = json.loads(job[3])
        job_kind = stored.get('_operation', 'translate') if isinstance(stored, dict) else 'translate'
        if job_kind != kind:
            raise ValueError('待查收批处理类型不同，请先查收原任务。')
    if job and config.get('batch_action') == 'submit':
        raise ValueError('已有待查收的批处理，请先查收。')
    if not job and config.get('batch_action') == 'check':
        raise ValueError('当前没有待查收的批处理。')
    if not job:
        only = set(config.get('only_ids', project.by_id))
        rows = queued_review if kind == 'review' else [dict(x) for x in project.entries if x['id'] in only and not x['locked'] and (force or not x['translation'])]
        if kind == 'review' and rows is None:
            raise ValueError('任务状态已变化，请重新检查。')
        if not rows:
            return '没有需要翻译的条目。'
        from backend import _charge_context, _translation_batches, _review_batches
        groups = list(_review_batches(project.scan, _charge_context(project, rows, review=True), config) if kind == 'review' else _translation_batches(project.scan, _charge_context(project, rows), config))
        saved = {}
        requests = []
        for group, settings in groups:
            cid = uuid.uuid4().hex
            if kind == 'review':
                references = {(item['source'], item['context']) for window in settings.get('batch_context', ())
                              for side in ('before', 'after', 'related') for item in window.get(side, ())}
                references.difference_update((entry['source'], entry['context']) for entry in group)
                saved[cid] = {'items': [dict(x) for x in group], 'context_count': len(references)}
            else:
                saved[cid] = [{'id': x['id'], 'source': x['source'], 'translation': x['translation']} for x in group]
            body = {'model': model, 'stream': False, 'messages': [
                {'role': 'system', 'content': (engine._REVIEW_SYSTEM_PROMPT + (' reason 字段使用 English。' if engine._english_ui(config) else ' reason 字段使用 简体中文。')) if kind == 'review' else engine._SYSTEM_PROMPT},
                {'role': 'user', 'content': engine._llm_text(group, settings, project.target, 'suggestions' if kind == 'review' else config.get('mode', 'quick'))}]}
            body.update(options)
            requests.append({'custom_id': cid, 'method': 'POST', 'url': '/v1/chat/completions', 'body': body})
        data = ('\n'.join(json.dumps(x, ensure_ascii=False) for x in requests) + '\n').encode('utf-8')
        if len(data) > 190_000_000 or len(requests) > 50_000:
            raise ValueError('批处理内容过多，请选择较少的条目后重试。')
        payload = json.dumps({'_operation': kind, 'groups': saved}, ensure_ascii=False)
        reservation = 'pending:' + uuid.uuid4().hex
        engine._check_cancel(cancel)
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
                if updated and kind == 'translate':
                    db.executemany('INSERT OR IGNORE INTO pending VALUES (?,?,?)',
                                   ((*project._review_key, x['id']) for x in rows))
            if not updated:
                raise ValueError(f'本地任务关联已变化；服务端任务 ID 为 {batch_id}，请到服务端检查。')
        finally:
            if not keep:
                with project._database() as db:
                    db.execute('DELETE FROM batch_jobs WHERE lang=? AND version=? AND batch_id=?',
                               (*project._review_key, reservation))
        if kind == 'translate':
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
    engine._check_cancel(cancel)
    state = status.get('status')
    if state not in ('completed', 'failed', 'expired', 'cancelled'):
        details['status'] = 'partial'
        return f'批处理仍在进行：{state or "未知状态"}。'
    saved = json.loads(payload)
    if '_operation' in saved:
        saved = saved['groups']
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
    engine._check_cancel(cancel)
    if kind == 'review':
        return _receive_review(project, saved, results, duplicates, batch_id, state, provider, progress, details, cancel)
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
    engine._check_cancel(cancel)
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
                   status='ok' if state == 'completed' and count == total else 'partial')
    progress(total, total, f'已保存 {count} 条，其余留待补译。')
    return f'批处理{("完成" if state == "completed" else "结束（" + state + "）")}，已保存 {count}/{total} 条，其余留待补译。'


def _receive_review(project, saved, results, duplicates, batch_id, state, provider, progress, details, cancel=None):
    from backend import _check
    updates = []
    for cid, group in saved.items():
        items = group['items']
        row = results.get(cid, {}) if cid not in duplicates else {}
        response = row.get('response') or {}
        if not isinstance(response, dict) or response.get('status_code') != 200:
            continue
        try:
            result = engine._partial_llm_result(provider, response.get('body'), items, 'reviews',
                lambda entry, item, ordinal: engine._review_row(entry, item, ordinal, target=project.target))
            if 'context_count' in group:
                context_count = group['context_count']
            else:
                references = {(item['source'], item['context']) for window in group['context']
                              for side in ('before', 'after', 'related') for item in window.get(side, ())}
                references.difference_update((entry['source'], entry['context']) for entry in items)
                context_count = len(references)
            for entry in items:
                if entry['id'] in result.accepted:
                    verdict = result.accepted[entry['id']]
                    try:
                        if verdict['translation']:
                            _check(entry, verdict['translation'])
                            verdict['translation'].encode('utf-8')
                            verdict['reason'].encode('utf-8')
                        updates.append((entry, verdict, context_count))
                    except (ValueError, UnicodeError):
                        continue
        except (ValueError, TypeError, AttributeError, KeyError, UnicodeError):
            continue
    if cancel is not None:
        engine._check_cancel(cancel)
    accepted = 0
    with project._database() as db:
        db.execute('BEGIN IMMEDIATE')
        current = db.execute('SELECT batch_id FROM batch_jobs WHERE lang=? AND version=?', project._review_key).fetchone()
        if not current or current[0] != batch_id:
            return '任务关联已变化，未保存本次查收结果。'
        for entry, verdict, count in updates:
            key, baseline = entry['id'], entry['translation']
            live = project.by_id.get(key)
            existing = db.execute('SELECT source,translation,locked FROM memory WHERE lang=? AND id=?', (project.target, key)).fetchone()
            if not live or live['source'] != entry['source'] or live['translation'] != baseline or live['locked'] or existing != (entry['source'], baseline, 0):
                continue
            proposed = verdict['translation']
            changed = bool(proposed and proposed != baseline)
            cursor = db.execute("""UPDATE reviews SET status=?,proposed=?,reason=?,context_count=?
                WHERE lang=? AND version=? AND id=? AND baseline=? AND status='queued'""",
                ('suggested' if changed else 'kept', proposed if changed else '', verdict['reason'] if changed else '', count,
                 *project._review_key, key, baseline))
            accepted += cursor.rowcount
        db.execute('DELETE FROM batch_jobs WHERE lang=? AND version=?', project._review_key)
        project.review_remaining = project._review_count(db)
    total = sum(len(group['items']) for group in saved.values())
    details.update(count=total, accepted=accepted, rejected=total-accepted, status='ok' if state == 'completed' and accepted == total else 'partial')
    progress(total, total, f'已保存 {accepted} 条复核结果。')
    return f'批处理复核{("完成" if state == "completed" else "结束（" + state + "）")}，已保存 {accepted}/{total} 条复核结果。'
