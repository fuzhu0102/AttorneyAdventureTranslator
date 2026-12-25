"""Persistent review queue for runtime-discovered text."""
import hashlib
import json
import os
from dataclasses import replace
from pathlib import Path
import re

MAX_LOG = 16 * 1024 * 1024
MAX_EVENTS = 50000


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


def _identifier(source, kind):
    return hashlib.sha256((('slot\0' if kind == 'slot' else '') + source).encode('utf8')).hexdigest()[:32]


def _restore(project, db):
    import game
    rows = db.execute("SELECT id,source,context,entry_id,samples FROM runtime_review WHERE lang=? AND version=? AND status IN ('pending','translated')", project._review_key).fetchall()
    for row_id, source, context, existing_id, samples in rows:
        if existing_id and existing_id in project.by_id:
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
            types = (('inline',) * len(tokens) if kind == 'slot' and runtime_analysis.valid_slot(source)
                     else tuple(runtime_analysis.infer_types(source, json.loads(samples))))
            if not types:
                continue
            candidate = replace(candidate, variable_types=types)
        entry = candidate.entry()
        entry_id = entry['id']
        if entry_id in project.by_id:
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


def items(project, refresh=False):
    import runtime_analysis
    with project._database() as db:
        _schema(db)
        if refresh:
            path = _log(project)
            records = []
            if path.is_file():
                with path.open('rb') as f:
                    while f.tell() < MAX_LOG and len(records) < MAX_EVENTS:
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
                            if db.execute('SELECT 1 FROM runtime_seen WHERE lang=? AND version=? AND event_id=?', (*project._review_key, event)).fetchone():
                                continue
                            records.append(record)
                            db.execute('INSERT OR IGNORE INTO runtime_seen VALUES (?,?,?)', (*project._review_key, event))
                            db.execute('INSERT OR IGNORE INTO runtime_events VALUES (?,?,?,?)', (*project._review_key, event, json.dumps(record, ensure_ascii=True)))
                        except (ValueError, TypeError, AttributeError):
                            continue
            revision = db.execute('SELECT revision FROM runtime_analysis_revision WHERE lang=? AND version=?', project._review_key).fetchone()
            if records or not revision or revision[0] < 4:
                db.execute('DELETE FROM runtime_events WHERE rowid IN (SELECT rowid FROM runtime_events WHERE lang=? AND version=? ORDER BY rowid DESC LIMIT -1 OFFSET ?)', (*project._review_key, MAX_EVENTS))
                ignored = db.execute("SELECT source,kind,samples FROM runtime_review WHERE lang=? AND version=? AND status='ignored'", project._review_key).fetchall()
                ignored_exact = {source for source, _, _ in ignored}
                ignored_templates = []
                for source, kind, samples in ignored:
                    if kind != 'template':
                        continue
                    expected = runtime_analysis.infer_types(source, json.loads(samples))
                    if expected:
                        pieces = re.split(r'\{\d+\}', source)
                        ignored_templates.append((source, pieces[0], pieces[-1], expected))
                history = [json.loads(payload) for (payload,) in db.execute('SELECT payload FROM runtime_events WHERE lang=? AND version=? ORDER BY rowid DESC LIMIT ?', (*project._review_key, MAX_EVENTS))]
                def is_ignored(record):
                    text = record['text']
                    if text in ignored_exact:
                        return True
                    for source, prefix, suffix, expected in ignored_templates:
                        if text.startswith(prefix) and text.endswith(suffix) and runtime_analysis.infer_types(source, [text]) == expected:
                            return True
                    return False
                history = [record for record in history if not is_ignored(record) and not (record.get('kind') == 'failed' and record['text'] == '{0} scheduled' and not record.get('template'))]
                # Old observations must not become failures merely because the user translated them later.
                def analysis_entry(entry, clear=False):
                    candidate = project.scan._candidates.get(entry['id'])
                    types = list(getattr(candidate, 'variable_types', ()))
                    return dict(entry, variable_types=types, translated_known=bool(entry.get('translation')), **({'translation': ''} if clear else {}))
                baseline = [analysis_entry(entry, True) for entry in project.entries]
                trusted_inline = {source for _, source in getattr(project.scan, '_inline_skeletons', set())}
                analyzed = runtime_analysis.analyze(history, baseline, inline_sources=trusted_inline)
                failures = [row for row in runtime_analysis.analyze([r for r in records if not is_ignored(r)], [analysis_entry(entry) for entry in project.entries], inline_sources=trusted_inline) if row['kind'] == 'failed']
                failed_sources = {row['source'] for row in failures}
                active = {_identifier(row['source'], row['kind']) for row in analyzed}
                for (rid,) in db.execute("SELECT id FROM runtime_review WHERE lang=? AND version=? AND status='new' AND kind<>'failed'", project._review_key).fetchall():
                    if rid not in active:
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
                        ON CONFLICT(lang,version,id) DO UPDATE SET count=runtime_review.count+excluded.count,
                        samples=excluded.samples,context=excluded.context''',
                        (*project._review_key, rid, row['source'], 'failed', int(row.get('count', 1)), json.dumps(row.get('samples', []), ensure_ascii=False), row.get('context', ''), 'new', row.get('entry_id') or ''))
                db.execute('INSERT OR REPLACE INTO runtime_analysis_revision VALUES (?,?,4)', project._review_key)
        _restore(project, db)
        output = []
        for rid, source, kind, count, samples, context, status, entry_id in db.execute('SELECT id,source,kind,count,samples,context,status,entry_id FROM runtime_review WHERE lang=? AND version=?', project._review_key):
            entry = project.by_id.get(entry_id)
            if entry and entry.get('translation') and kind != 'failed':
                status = 'translated'
            output.append(dict(id=rid, source=source, kind=kind, count=count, samples=json.loads(samples), context=context, status=status, entry_id=entry_id))
        return output


def ignore(project, ids, ignored=True):
    with project._database() as db:
        _schema(db)
        db.executemany("UPDATE runtime_review SET status=? WHERE lang=? AND version=? AND id=? AND status IN ('new','ignored')", (('ignored' if ignored else 'new', *project._review_key, rid) for rid in set(ids)))


def add(project, ids):
    ids = set(ids)
    with project._database() as db:
        _schema(db)
        db.executemany("UPDATE runtime_review SET status='pending' WHERE lang=? AND version=? AND id=? AND status='new' AND kind<>'failed'", ((*project._review_key, rid) for rid in ids))
        _restore(project, db)
        return {entry_id for rid, entry_id in db.execute("SELECT id,entry_id FROM runtime_review WHERE lang=? AND version=? AND status='pending'", project._review_key) if rid in ids and entry_id and entry_id in project.by_id and not project.by_id[entry_id]['translation'] and not project.by_id[entry_id]['locked']}
