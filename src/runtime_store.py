"""Persistent review queue for runtime-discovered text."""
import hashlib
import json
import os
import threading
from dataclasses import replace
from pathlib import Path
import re

MAX_LOG = 16 * 1024 * 1024
MAX_EVENTS = 50000
_ANALYSIS_LOCKS = {}
_ANALYSIS_LOCK_GUARD = threading.Lock()


def _analysis_lock(project):
    key = (str(getattr(project, 'memory', '')), *project._review_key)
    with _ANALYSIS_LOCK_GUARD:
        lock = _ANALYSIS_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _ANALYSIS_LOCKS[key] = lock
        return lock


def _log(project):
    base = Path(os.environ.get('APPDATA', Path.home() / 'AppData/Roaming'))
    return base / 'attorney-adventure' / 'AttorneyAdventureTranslator' / (project.scan.fingerprint + '-' + project.target + '.jsonl')


def near_limit(project):
    try:
        return _log(project).stat().st_size >= 7 * 1024 * 1024
    except FileNotFoundError:
        return False


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS runtime_review (
        lang TEXT, version TEXT, id TEXT, source TEXT, kind TEXT, count INTEGER,
        samples TEXT, context TEXT, status TEXT, entry_id TEXT,
        PRIMARY KEY(lang,version,id))''')
    db.execute('''CREATE TABLE IF NOT EXISTS runtime_seen (
        lang TEXT, version TEXT, event_id TEXT, PRIMARY KEY(lang,version,event_id))''')
    db.execute('''CREATE TABLE IF NOT EXISTS runtime_events (
        lang TEXT, version TEXT, event_id TEXT, payload TEXT, PRIMARY KEY(lang,version,event_id))''')
    db.execute('''CREATE TABLE IF NOT EXISTS runtime_analysis_revision (
        lang TEXT, version TEXT, revision INTEGER, PRIMARY KEY(lang,version))''')
    db.execute('''CREATE TABLE IF NOT EXISTS runtime_generation (
        lang TEXT, version TEXT, generation INTEGER, PRIMARY KEY(lang,version))''')


def _generation(db, key):
    row = db.execute('SELECT generation FROM runtime_generation WHERE lang=? AND version=?', key).fetchone()
    return row[0] if row else 0


def _bump_generation(db, key):
    db.execute('''INSERT INTO runtime_generation VALUES (?,?,1)
        ON CONFLICT(lang,version) DO UPDATE SET generation=generation+1''', key)


def _identifier(source, kind):
    return hashlib.sha256((('slot\0' if kind == 'slot' else '') + source).encode('utf8')).hexdigest()[:32]


def _restore(project, db):
    import game
    rows = db.execute("SELECT id,source,context,entry_id,samples FROM runtime_review WHERE lang=? AND version=? AND status IN ('pending','translated')", project._review_key).fetchall()
    for row_id, source, context, existing_id, samples in rows:
        if existing_id and existing_id in project.by_id:
            db.execute('UPDATE runtime_review SET entry_id=? WHERE lang=? AND version=? AND id=?',
                       (existing_id, *project._review_key, row_id))
            continue
        key = 'runtime/' + row_id
        kind_row = db.execute('SELECT kind FROM runtime_review WHERE lang=? AND version=? AND id=?', (*project._review_key, row_id)).fetchone()
        kind = kind_row[0] if kind_row else ''
        if kind == 'slot':
            import runtime_analysis
            skeletons = getattr(project.scan, '_inline_skeletons', set())
            if (context, source) not in skeletons or not runtime_analysis.valid_slot(source):
                continue
            matching = [entry for entry in project.entries if entry['source'] == source
                        and not str(entry.get('key', '')).startswith('runtime/')]
            if len(matching) == 1:
                db.execute('UPDATE runtime_review SET entry_id=? WHERE lang=? AND version=? AND id=?',
                           (matching[0]['id'], *project._review_key, row_id))
                continue
        tokens = tuple(re.findall(r'\{\d+\}', source)) if kind in ('template', 'slot') else ()
        candidate = game._Candidate(source=source, context=context or '运行时漏译', key=key, expanded=tokens, priority=2, modes=3)
        if tokens:
            import runtime_analysis
            samples = json.loads(samples)
            types = (('inline',) * len(tokens) if kind == 'slot' and runtime_analysis.valid_slot(source)
                     else tuple(runtime_analysis.infer_types(source, samples)))
            if not types and samples:
                continue
            candidate = replace(candidate, variable_types=types)
        entry = candidate.entry()
        entry_id = entry['id']
        if entry_id in project.by_id:
            db.execute('UPDATE runtime_review SET entry_id=? WHERE lang=? AND version=? AND id=?',
                       (entry_id, *project._review_key, row_id))
            continue
        entry.update(translation='', locked=False, previous='', variable_types=list(candidate.variable_types))
        old = db.execute('SELECT source,translation,locked FROM memory WHERE lang=? AND id=?', (project.target, entry_id)).fetchone()
        if old and old[0] == source:
            entry.update(translation=old[1], locked=bool(old[2]))
        project.scan._candidates[entry_id] = candidate
        project.entries.append(entry)
        project.by_id[entry_id] = entry
        db.execute('UPDATE runtime_review SET entry_id=? WHERE lang=? AND version=? AND id=?', (entry_id, *project._review_key, row_id))


def restore(project):
    with project._database() as db:
        _schema(db)
        _restore(project, db)


def _read_records(project):
    import runtime_analysis
    path = _log(project)
    records = []
    if not (path.is_file() and not path.is_symlink()):
        return records
    with path.open('rb') as f:
        while f.tell() < MAX_LOG:
            raw = f.readline(65537)
            if not raw: break
            if len(raw) > 65536:
                while raw and not raw.endswith(b'\n') and f.tell() < MAX_LOG:
                    raw = f.readline(65537)
                continue
            if not raw.endswith(b'\n'):
                break
            try:
                record = json.loads(raw)
                if not isinstance(record, dict):
                    continue
                event = record.get('id')
                text = record.get('text')
                count = record.get('count', 1)
                if any(not isinstance(record.get(k, ''), str) or any(0xD800 <= ord(c) <= 0xDFFF for c in record.get(k, '')) or len(record.get(k, '')) > 30000 for k in ('id', 'kind', 'context', 'template')):
                    continue
                if not isinstance(text, str) or len(text) > 30000 or any(0xD800 <= ord(c) <= 0xDFFF for c in text) or type(count) is not int or not 1 <= count <= 1000000:
                    continue
                if not isinstance(event, str) or not event or len(event) > 256:
                    continue
                if record.get('kind') == 'slot' and (record.get('template') != text or not runtime_analysis.valid_slot(text)
                        or (record.get('context'), text) not in getattr(project.scan, '_inline_skeletons', set())):
                    continue
                records.append(record)
            except (ValueError, TypeError, AttributeError):
                continue
    return records


def _items_output(project, db):
    output = []
    for rid, source, kind, count, samples, context, status, entry_id in db.execute('SELECT id,source,kind,count,samples,context,status,entry_id FROM runtime_review WHERE lang=? AND version=?', project._review_key):
        entry = project.by_id.get(entry_id)
        if entry and entry.get('translation') and kind != 'failed':
            status = 'translated'
        if status == 'translated' and count == 0:
            continue
        output.append(dict(id=rid, source=source, kind=kind, count=count, samples=json.loads(samples), context=context, status=status, entry_id=entry_id))
    return output


def clear(project):
    mounted = {entry['id'] for entry in project.entries
               if str(entry.get('key', '')).startswith('runtime/') and not entry.get('translation')}
    removed_ids = set(mounted)
    with project._database() as db:
        _schema(db)
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT 1 FROM batch_jobs WHERE lang=? AND version=?', project._review_key).fetchone():
            raise ValueError("存在 Batch 任务时，请先查收或忘记本地任务，以免重复收费。")
        saved = {row[0] for row in db.execute(
            "SELECT id FROM memory WHERE lang=? AND translation IS NOT NULL AND TRIM(translation)<>''",
            (project.target,)) if row[0]}
        rows = db.execute('SELECT id,entry_id,kind FROM runtime_review WHERE lang=? AND version=?',
                          project._review_key).fetchall()
        for row_id, entry_id, kind in rows:
            entry = project.by_id.get(entry_id) if entry_id else None
            keep = (entry_id and entry_id in saved and kind != 'failed' and entry is not None
                    and str(entry.get('key', '')).startswith('runtime/'))
            if keep:
                if kind == 'template':
                    db.execute("UPDATE runtime_review SET status='translated', count=0 "
                               'WHERE lang=? AND version=? AND id=?', (*project._review_key, row_id))
                else:
                    db.execute("UPDATE runtime_review SET samples='[]', status='translated', count=0 "
                               'WHERE lang=? AND version=? AND id=?', (*project._review_key, row_id))
            else:
                db.execute('DELETE FROM runtime_review WHERE lang=? AND version=? AND id=?',
                           (*project._review_key, row_id))
                if entry_id and entry and str(entry.get('key', '')).startswith('runtime/'):
                    removed_ids.add(entry_id)
        if removed_ids:
            db.executemany('DELETE FROM pending WHERE lang=? AND version=? AND id=?',
                           ((*project._review_key, entry_id) for entry_id in removed_ids))
        for table in ('runtime_events', 'runtime_seen', 'runtime_analysis_revision'):
            db.execute(f'DELETE FROM {table} WHERE lang=? AND version=?', project._review_key)
        _bump_generation(db, project._review_key)
    if removed_ids:
        project.unfinished_ids.difference_update(removed_ids)
    if mounted:
        project.entries[:] = [entry for entry in project.entries if entry['id'] not in mounted]
        for entry_id in mounted:
            project.by_id.pop(entry_id, None)
            candidates = getattr(getattr(project, 'scan', None), '_candidates', None)
            if isinstance(candidates, dict):
                candidates.pop(entry_id, None)


def items(project, refresh=False):
    if not refresh:
        with project._database() as db:
            _schema(db)
            _restore(project, db)
            return _items_output(project, db)
    with _analysis_lock(project):
        return _items_refresh(project)


def _items_refresh(project):
    import runtime_analysis
    loaded = _read_records(project)
    with project._database() as db:
        _schema(db)
        generation = _generation(db, project._review_key)
        seen = {row[0] for row in db.execute('SELECT event_id FROM runtime_seen WHERE lang=? AND version=?', project._review_key)}
        ignored = db.execute("SELECT source,kind,samples FROM runtime_review WHERE lang=? AND version=? AND status='ignored'", project._review_key).fetchall()
        history_rows = db.execute('SELECT payload FROM runtime_events WHERE lang=? AND version=? ORDER BY rowid DESC LIMIT ?', (*project._review_key, MAX_EVENTS)).fetchall()
    records = []
    for record in loaded:
        event = record.get('id')
        if event in seen:
            continue
        seen.add(event)
        records.append(record)
        if len(records) >= MAX_EVENTS:
            break
    ignored_exact = {source for source, _, _ in ignored}
    ignored_templates = []
    for source, kind, samples in ignored:
        if kind != 'template':
            continue
        expected = runtime_analysis.infer_types(source, json.loads(samples))
        if expected:
            pieces = re.split(r'\{\d+\}', source)
            ignored_templates.append((source, pieces[0], pieces[-1], expected))
    history = (list(reversed(records)) + [json.loads(payload) for (payload,) in history_rows])[:MAX_EVENTS]
    def is_ignored(record):
        text = record['text']
        if text in ignored_exact:
            return True
        for source, prefix, suffix, expected in ignored_templates:
            if text.startswith(prefix) and text.endswith(suffix) and runtime_analysis.infer_types(source, [text]) == expected:
                return True
        return False
    history = [record for record in history if not is_ignored(record)]
    failure_history = history
    history = [record for record in history if not (record.get('kind') == 'failed' and record['text'] == '{0} scheduled' and not record.get('template'))]
    # Old observations must not become failures merely because the user translated them later.
    def analysis_entry(entry, clear=False):
        candidate = project.scan._candidates.get(entry['id'])
        types = list(getattr(candidate, 'variable_types', ()))
        translation = entry.get('translation')
        known = (isinstance(translation, str) and bool(translation.strip())
                 and translation.strip() != str(entry.get('source', '')).strip())
        return dict(entry, variable_types=types, translated_known=known, **({'translation': ''} if clear else {}))
    baseline = [analysis_entry(entry, True) for entry in project.entries]
    trusted_inline = {source for _, source in getattr(project.scan, '_inline_skeletons', set())}
    analyzed = runtime_analysis.analyze(history, baseline, inline_sources=trusted_inline)
    current_entries = [analysis_entry(entry) for entry in project.entries]
    failures = [row for row in runtime_analysis.analyze(failure_history, current_entries,
                                                        inline_sources=trusted_inline)
                if row['kind'] == 'failed']
    failed_sources = {row['source'] for row in failures}
    active = {_identifier(row['source'], row['kind']) for row in analyzed}
    failure_ids = {hashlib.sha256(('failure\0' + row['source']).encode('utf8')).hexdigest()[:32] for row in failures}
    with project._database() as db:
        _schema(db)
        db.execute('BEGIN IMMEDIATE')
        if _generation(db, project._review_key) != generation:
            _restore(project, db)
            return _items_output(project, db)
        for record in records:
            db.execute('INSERT OR IGNORE INTO runtime_seen VALUES (?,?,?)', (*project._review_key, record['id']))
            db.execute('INSERT OR IGNORE INTO runtime_events VALUES (?,?,?,?)', (*project._review_key, record['id'], json.dumps(record, ensure_ascii=True)))
        db.execute('DELETE FROM runtime_events WHERE rowid IN (SELECT rowid FROM runtime_events WHERE lang=? AND version=? ORDER BY rowid DESC LIMIT -1 OFFSET ?)', (*project._review_key, MAX_EVENTS))
        for (rid,) in db.execute("SELECT id FROM runtime_review WHERE lang=? AND version=? AND status='new' AND kind<>'failed'", project._review_key).fetchall():
            if rid not in active:
                db.execute('DELETE FROM runtime_review WHERE lang=? AND version=? AND id=?', (*project._review_key, rid))
        for (rid,) in db.execute("SELECT id FROM runtime_review WHERE lang=? AND version=? AND status='new' AND kind='failed'", project._review_key).fetchall():
            if rid not in failure_ids:
                db.execute('DELETE FROM runtime_review WHERE lang=? AND version=? AND id=?', (*project._review_key, rid))
        for row in analyzed:
            source = row.get('source')
            kind = row.get('kind', 'text')
            if not isinstance(source, str) or not source or not isinstance(kind, str):
                continue
            rid = _identifier(source, kind)
            if kind == 'failed' or source in failed_sources:
                existing = db.execute('SELECT status FROM runtime_review WHERE lang=? AND version=? AND id=?', (*project._review_key, rid)).fetchone()
                if not existing or existing[0] == 'new':
                    if existing:
                        db.execute('DELETE FROM runtime_review WHERE lang=? AND version=? AND id=?', (*project._review_key, rid))
                    continue
            samples = row.get('samples') or []
            context = row.get('context') or ''
            db.execute('''INSERT INTO runtime_review VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(lang,version,id) DO UPDATE SET count=excluded.count,
                samples=CASE WHEN runtime_review.status IN ('ignored','pending','translated') THEN runtime_review.samples ELSE excluded.samples END,
                context=excluded.context, kind=CASE WHEN runtime_review.status IN ('ignored','pending','translated') THEN runtime_review.kind ELSE excluded.kind END,
                entry_id=CASE WHEN runtime_review.entry_id='' THEN excluded.entry_id ELSE runtime_review.entry_id END''',
                (*project._review_key, rid, source, kind, int(row.get('count', 1)), json.dumps(samples, ensure_ascii=False), context, 'new', row.get('entry_id') or ''))
        for row in failures:
            rid = hashlib.sha256(('failure\0' + row['source']).encode('utf8')).hexdigest()[:32]
            db.execute('''INSERT INTO runtime_review VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(lang,version,id) DO UPDATE SET count=excluded.count,
                samples=excluded.samples,context=excluded.context''',
                (*project._review_key, rid, row['source'], 'failed', int(row.get('count', 1)), json.dumps(row.get('samples', []), ensure_ascii=False), row.get('context', ''), 'new', row.get('entry_id') or ''))
        db.execute('INSERT OR REPLACE INTO runtime_analysis_revision VALUES (?,?,4)', project._review_key)
        _restore(project, db)
        return _items_output(project, db)


def ignore(project, ids, ignored=True):
    ids = set(ids)
    removed_ids = set()
    mounted_ids = set()
    with project._database() as db:
        _schema(db)
        db.execute('BEGIN IMMEDIATE')
        if ignored:
            pending_rows = [(rid, entry_id) for rid, entry_id in db.execute(
                "SELECT id,entry_id FROM runtime_review WHERE lang=? AND version=? AND status='pending'",
                project._review_key) if rid in ids]
            removed_ids = {entry_id for _, entry_id in pending_rows
                           if entry_id in project.by_id
                           and str(project.by_id[entry_id].get('key', '')).startswith('runtime/')}
            db.executemany("UPDATE runtime_review SET status=? WHERE lang=? AND version=? AND id=? AND status IN ('new','ignored','pending')",
                           (('ignored', *project._review_key, rid) for rid in ids))
            if removed_ids:
                db.executemany('DELETE FROM pending WHERE lang=? AND version=? AND id=?',
                               ((*project._review_key, entry_id) for entry_id in removed_ids))
                for entry_id in removed_ids:
                    entry = project.by_id.get(entry_id)
                    if (entry and str(entry.get('key', '')).startswith('runtime/')
                            and not entry.get('translation')):
                        mounted_ids.add(entry_id)
        else:
            db.executemany("UPDATE runtime_review SET status=? WHERE lang=? AND version=? AND id=? AND status IN ('new','ignored')",
                           (('new', *project._review_key, rid) for rid in ids))
            db.execute('DELETE FROM runtime_analysis_revision WHERE lang=? AND version=?', project._review_key)
        _bump_generation(db, project._review_key)
    if removed_ids:
        project.unfinished_ids.difference_update(removed_ids)
    if mounted_ids:
        project.entries[:] = [entry for entry in project.entries if entry['id'] not in mounted_ids]
        for entry_id in mounted_ids:
            project.by_id.pop(entry_id, None)
            candidates = getattr(getattr(project, 'scan', None), '_candidates', None)
            if isinstance(candidates, dict):
                candidates.pop(entry_id, None)


def add(project, ids):
    ids = set(ids)
    with project._database() as db:
        _schema(db)
        db.executemany("UPDATE runtime_review SET status='pending' WHERE lang=? AND version=? AND id=? AND status='new' AND kind<>'failed'", ((*project._review_key, rid) for rid in ids))
        _restore(project, db)
        for rid in ids:
            row = db.execute("SELECT entry_id FROM runtime_review WHERE lang=? AND version=? AND id=? AND status='pending'", (*project._review_key, rid)).fetchone()
            if row is not None and (not row[0] or row[0] not in project.by_id):
                db.execute("UPDATE runtime_review SET status='new' WHERE lang=? AND version=? AND id=?", (*project._review_key, rid))
        return {entry_id for rid, entry_id in db.execute("SELECT id,entry_id FROM runtime_review WHERE lang=? AND version=? AND status='pending'", project._review_key) if rid in ids and entry_id and entry_id in project.by_id and not project.by_id[entry_id]['translation'] and not project.by_id[entry_id]['locked']}
