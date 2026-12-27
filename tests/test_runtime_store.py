import json
import os
import sqlite3
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import backend
import runtime_analysis
import runtime_store

class RuntimeStoreTests(TestCase):
    def test_slot_reuses_original_candidate_without_duplicate(self):
        import game
        source='The hearing for {0} begins today.'
        candidate=game._Candidate(source,'original','renderer/original',('{0}',),2,1)
        entry=candidate.entry()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[entry],_candidates={entry['id']:candidate},_inline_skeletons={('p',source)})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN')
                log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'e','kind':'slot','text':source,'template':source,'context':'p'})+'\n',encoding='utf8')
                result=p.runtime_items(refresh=True)
                self.assertEqual(result[0]['entry_id'],entry['id'])
                ids=p.runtime_add([result[0]['id']])
                self.assertEqual(ids,{entry['id']})
                self.assertEqual(len(p.entries),1)
                q=backend.Project(str(folder),'zh-CN')
                self.assertEqual(len(q.entries),1)
                self.assertEqual(q.runtime_items()[0]['entry_id'],entry['id'])

    def test_clear_and_ignore_preserve_pending_original_slot(self):
        import game
        source='The hearing for {0} begins today.'
        for action in ('clear', 'ignore'):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as d:
                root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
                candidate=game._Candidate(source,'original','renderer/original',('{0}',),2,1)
                entry=candidate.entry()
                scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[entry],_candidates={entry['id']:candidate},_inline_skeletons={('p',source)})
                with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                    p=backend.Project(str(folder),'zh-CN')
                    log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                    log.write_text(json.dumps({'id':'e','kind':'slot','text':source,'template':source,'context':'p'})+'\n',encoding='utf8')
                    row=p.runtime_items(refresh=True)[0]
                    self.assertEqual(p.runtime_add([row['id']]),{entry['id']})
                    with p._database() as db:
                        db.execute('INSERT INTO pending VALUES (?,?,?)',(*p._review_key,entry['id']))
                    p.unfinished_ids.add(entry['id'])
                    if action == 'clear':
                        runtime_store.clear(p)
                    else:
                        p.runtime_ignore([row['id']])
                    self.assertIn(entry['id'],p.unfinished_ids)
                    self.assertIn(entry['id'],p.by_id)
                    with p._database() as db:
                        self.assertEqual(db.execute('SELECT count(*) FROM pending WHERE lang=? AND version=? AND id=?',(*p._review_key,entry['id'])).fetchone()[0],1)
                    q=backend.Project(str(folder),'zh-CN')
                    self.assertIn(entry['id'],q.unfinished_ids)

    def test_confirm_persist_and_ignore(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN')
                log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'one','text':'The court is ready today.','kind':'text','count':1})+'\n',encoding='utf8')
                rows=p.runtime_items(refresh=True); self.assertEqual(len(rows),1); self.assertEqual(rows[0]['status'],'new'); self.assertFalse(p.entries)
                p.runtime_ignore([rows[0]['id']]); self.assertEqual(p.runtime_items()[0]['status'],'ignored')
                p.runtime_ignore([rows[0]['id']],False); ids=p.runtime_add([rows[0]['id']]); self.assertEqual(len(ids),1)
                q=backend.Project(str(folder),'zh-CN'); self.assertTrue(ids <= set(q.by_id)); self.assertEqual(q.runtime_items(refresh=True)[0]['count'],1)

    def test_inline_slot_review_reopen_and_reject_private_values(self):
        import runtime_analysis
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            source='The hearing for {0} begins today.'
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={},_inline_skeletons={('p',source)})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN')
                log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                rows=[{'id':'a','text':source,'template':source,'kind':'slot','count':1,'context':'p'},
                      {'id':'b','text':source,'template':source,'kind':'slot','count':2,'context':'p'},
                      {'id':'c','text':'Contact {0} at private@example.com','template':'Contact {0} at private@example.com','kind':'slot','count':1},
                      {'id':'d','text':'Contact Jane Smith at {0}.','template':'Contact Jane Smith at {0}.','kind':'slot','count':1},
                      {'id':'e','text':'Private actual value','template':'Private {0} value','kind':'slot','count':1},
                      {'id':'f','text':'Please reveal {0} today.','template':'Please reveal {0} today.','kind':'slot','count':1,'context':'p'}]
                log.write_text(''.join(json.dumps(x)+'\n' for x in rows),encoding='utf8')
                results=p.runtime_items(refresh=True)
                self.assertEqual(len(results),1)
                self.assertEqual((results[0]['kind'],results[0]['count']),('slot',3))
                eid=next(iter(p.runtime_add([results[0]['id']])))
                self.assertEqual(p.scan._candidates[eid].variable_types,('inline',))
                p.edit(eid,'{0} 的听证会今天开始。',False)
                q=backend.Project(str(folder),'zh-CN')
                self.assertEqual(q.by_id[eid]['translation'],'{0} 的听证会今天开始。')
                self.assertEqual(q.scan._candidates[eid].variable_types,('inline',))
                with q._database() as db:
                    self.assertEqual(db.execute('select count(*) from runtime_events').fetchone()[0],2)
                self.assertFalse(runtime_analysis.valid_slot('Contact {0}{1} now.'))

    def test_multiday_numeric_samples_are_reanalyzed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN')
                log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                for n in (1,2,3):
                    with log.open('a',encoding='utf8') as f: f.write(json.dumps({'id':str(n),'text':f'The court scheduled {n} hearings today.','count':1})+'\n')
                    rows=p.runtime_items(refresh=True)
                self.assertTrue(any(x['kind']=='template' and '{0}' in x['source'] for x in rows))
    def test_ignore_and_translated_history_not_reclassified(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN')
                log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                def append(i,text):
                    with log.open('a',encoding='utf8') as f: f.write(json.dumps({'id':i,'text':text})+'\n')
                append('a','The hearing begins tomorrow.'); row=p.runtime_items(refresh=True)[0]; eid=next(iter(p.runtime_add([row['id']]))); p.edit(eid,'听证会明天开始。',True)
                append('b','The defense rests its case.'); rows=p.runtime_items(refresh=True)
                first=next(x for x in rows if x['id']==row['id']); self.assertEqual(first['status'],'translated'); self.assertNotEqual(first['kind'],'failed')
                append('c','The hearing begins tomorrow.'); rows=p.runtime_items(refresh=True); first=next(x for x in rows if x['id']==row['id']); self.assertEqual(first['status'],'translated'); self.assertTrue(any(x['kind']=='failed' for x in rows))
                q=backend.Project(str(folder),'zh-CN'); self.assertTrue(q.by_id[eid]['locked']); self.assertEqual(q.by_id[eid]['translation'],'听证会明天开始。')
    def test_real_archive_build_and_reopen_preserves_locked_translation(self):
        import game
        from test_game import ArchiveTests
        fixture=ArchiveTests(); fixture.setUp(); self.addCleanup(fixture.folder.cleanup)
        root=fixture.root
        with patch.object(backend,'DATA',root/'private'), patch.dict('os.environ',{'APPDATA':str(root)}):
            p=backend.Project(str(root),'zh-CN')
            log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
            log.write_text(json.dumps({'id':'x','text':'A new observed courtroom sentence.'})+'\n',encoding='utf8')
            row=next(x for x in p.runtime_items(refresh=True) if x['source']=='A new observed courtroom sentence.')
            eid=next(iter(p.runtime_add([row['id']]))); p.edit(eid,'一条新的庭审语句。',True)
            self.assertGreater(p.install(),0)
            q=backend.Project(str(root),'zh-CN'); self.assertEqual(q.by_id[eid]['translation'],'一条新的庭审语句。'); self.assertTrue(q.by_id[eid]['locked'])
            self.assertGreater(q.install(),0)
    def test_template_ignored_and_confirmed_metadata_stays_fixed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                def add(i,n):
                    with log.open('a',encoding='utf8') as f: f.write(json.dumps({'id':str(i),'text':f'The court scheduled {n} hearings today.'})+'\n')
                for i in (1,2,3): add(i,i)
                rows=p.runtime_items(refresh=True); row=next(x for x in rows if x['kind']=='template'); self.assertFalse(any(x['kind']=='suspect' for x in rows))
                p.runtime_ignore([row['id']]); add(4,4); rows=p.runtime_items(refresh=True); self.assertEqual(len(rows),1); self.assertEqual(rows[0]['status'],'ignored')
                p.runtime_ignore([row['id']],False); eid=next(iter(p.runtime_add([row['id']]))); p.edit(eid,'法院今天安排了{0}场听证。',True)
                add(5,5); rows=p.runtime_items(refresh=True); self.assertEqual(next(x for x in rows if x['id']==row['id'])['kind'],'template'); self.assertTrue(any(x['kind']=='failed' for x in rows))
                q=backend.Project(str(folder),'zh-CN'); self.assertIn(eid,q.by_id); self.assertTrue(q.by_id[eid]['locked']); self.assertTrue(q.scan._candidates[eid].variable_types)
    def test_oversized_bad_line_does_not_hide_valid_record(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text('x'*70000+'\n'+json.dumps({'id':'valid','text':'The court is now ready.'})+'\n',encoding='utf8')
                self.assertEqual([x['source'] for x in p.runtime_items(refresh=True)], ['The court is now ready.'])
    def test_failed_event_has_one_idempotent_diagnostic(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'failed-event','kind':'failed','text':'A failed courtroom message.'})+'\n',encoding='utf8')
                rows=p.runtime_items(refresh=True); self.assertEqual(len(rows),1); self.assertEqual(rows[0]['kind'],'failed')
                self.assertEqual(p.runtime_items(refresh=True),rows); self.assertFalse(p.runtime_add([rows[0]['id']]))

    def test_clear_removes_runtime_records_and_untranslated_mounted_entries(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'a','text':'First observed courtroom sentence.','kind':'text'})+'\n'
                               + json.dumps({'id':'b','text':'Second observed courtroom sentence.','kind':'text'})+'\n',encoding='utf8')
                rows=p.runtime_items(refresh=True); self.assertEqual(len(rows),2)
                ids=p.runtime_add([row['id'] for row in rows]); self.assertEqual(len(ids),2)
                keep,drop=sorted(ids); p.edit(keep,'已译条目',False)
                self.assertEqual(len(p.entries),2)
                runtime_store.clear(p)
                rows=p.runtime_items()
                self.assertEqual(rows,[])
                self.assertIn(keep,p.by_id); self.assertNotIn(drop,p.by_id)
                self.assertEqual([e['id'] for e in p.entries],[keep])
                with p._database() as db:
                    for table in ('runtime_events','runtime_seen','runtime_analysis_revision'):
                        self.assertEqual(db.execute(f'SELECT count(*) FROM {table} WHERE lang=? AND version=?',p._review_key).fetchone()[0],0)
                    self.assertEqual(db.execute("SELECT status,count,samples FROM runtime_review WHERE lang=? AND version=?",
                                                p._review_key).fetchall(), [('translated',0,'[]')])

    def test_clear_removes_pending_and_unfinished_runtime_ids(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'a','text':'First observed courtroom sentence.','kind':'text'})+'\n'
                               + json.dumps({'id':'b','text':'Second observed courtroom sentence.','kind':'text'})+'\n',encoding='utf8')
                rows=p.runtime_items(refresh=True); ids=p.runtime_add([row['id'] for row in rows])
                keep,drop=sorted(ids); p.edit(keep,'已译条目',False)
                with p._database() as db:
                    db.executemany('INSERT INTO pending VALUES (?,?,?)',
                                   ((*p._review_key,drop),(*p._review_key,'other')))
                p.unfinished_ids.update({drop,'other'})
                runtime_store.clear(p)
                self.assertEqual(p.unfinished_ids,{'other'})
                with p._database() as db:
                    self.assertEqual({row[0] for row in db.execute('SELECT id FROM pending WHERE lang=? AND version=?',p._review_key)},{'other'})
                self.assertIn(keep,p.by_id); self.assertNotIn(drop,p.by_id)

    def test_clear_is_blocked_while_batch_job_is_pending(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'a','text':'The court is now ready.','kind':'text'})+'\n',encoding='utf8')
                self.assertEqual(len(p.runtime_items(refresh=True)),1)
                with p._database() as db:
                    db.execute('INSERT INTO batch_jobs VALUES (?,?,?,?,?,?)',
                               (*p._review_key,'https://example.invalid','OpenAI','batch','{}'))
                with self.assertRaisesRegex(ValueError,'存在 Batch 任务时'):
                    runtime_store.clear(p)
                rows=p.runtime_items()
                self.assertEqual(len(rows),1)
                with p._database() as db:
                    self.assertEqual(db.execute('SELECT count(*) FROM runtime_review WHERE lang=? AND version=?',p._review_key).fetchone()[0],1)

    def test_clear_preserves_translated_template_variable_types_and_hides_metadata_row(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(''.join(json.dumps({'id':str(n),'text':f'The court scheduled {n} hearings today.'})+'\n' for n in (1,2,3)),encoding='utf8')
                rows=p.runtime_items(refresh=True); row=next(x for x in rows if x['kind']=='template')
                eid=next(iter(p.runtime_add([row['id']])))
                self.assertTrue(p.scan._candidates[eid].variable_types)
                p.edit(eid,'法院今天安排了{0}场听证。',False)
                runtime_store.clear(p)
                with p._database() as db:
                    samples,status,count=db.execute('SELECT samples,status,count FROM runtime_review WHERE lang=? AND version=? AND id=?',
                                                    (*p._review_key,row['id'])).fetchone()
                self.assertEqual((status,count),('translated',0))
                self.assertTrue(json.loads(samples))
                self.assertEqual(p.runtime_items(),[])
                q=backend.Project(str(folder),'zh-CN')
                self.assertIn(eid,q.by_id)
                self.assertTrue(q.scan._candidates[eid].variable_types)
                self.assertEqual(q.runtime_items(),[])

    def test_ignore_pending_runtime_row_unmounts_entry_and_clears_pending(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'a','text':'The court is now ready.','kind':'text'})+'\n',encoding='utf8')
                row=p.runtime_items(refresh=True)[0]
                eid=next(iter(p.runtime_add([row['id']])))
                with p._database() as db:
                    db.execute('INSERT INTO pending VALUES (?,?,?)',(*p._review_key,eid))
                p.unfinished_ids.add(eid)
                self.assertIn(eid,p.by_id)
                p.runtime_ignore([row['id']],True)
                self.assertNotIn(eid,p.by_id)
                self.assertNotIn(eid,{entry['id'] for entry in p.entries})
                self.assertNotIn(eid,p.scan._candidates)
                self.assertFalse(p.unfinished_ids)
                with p._database() as db:
                    self.assertEqual(db.execute('SELECT count(*) FROM pending WHERE lang=? AND version=? AND id=?',(*p._review_key,eid)).fetchone()[0],0)
                    self.assertEqual(db.execute('SELECT status FROM runtime_review WHERE lang=? AND version=? AND id=?',(*p._review_key,row['id'])).fetchone()[0],'ignored')
                q=backend.Project(str(folder),'zh-CN')
                self.assertNotIn(eid,q.by_id)
                self.assertEqual(q.runtime_items()[0]['status'],'ignored')

    def test_clear_preserves_translated_runtime_entry_for_reopen_and_install(self):
        from test_game import ArchiveTests
        fixture=ArchiveTests(); fixture.setUp(); self.addCleanup(fixture.folder.cleanup)
        root=fixture.root
        with patch.object(backend,'DATA',root/'private'), patch.dict('os.environ',{'APPDATA':str(root)}):
            p=backend.Project(str(root),'zh-CN')
            log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
            keep_source='A translated observed runtime sentence.'
            drop_source='An untranslated observed runtime sentence.'
            log.write_text(json.dumps({'id':'keep','text':keep_source})+'\n'
                           + json.dumps({'id':'drop','text':drop_source})+'\n'
                           + json.dumps({'id':'failed','kind':'failed','text':'A failed observed runtime sentence.'})+'\n',encoding='utf8')
            rows=p.runtime_items(refresh=True)
            self.assertEqual(len(rows),3)
            keep_row=next(row for row in rows if row['source']==keep_source)
            drop_row=next(row for row in rows if row['source']==drop_source)
            ids=p.runtime_add([keep_row['id'],drop_row['id']])
            self.assertEqual(len(ids),2)
            mapped={row['id']:row['entry_id'] for row in p.runtime_items()}
            keep_id, drop_id=mapped[keep_row['id']], mapped[drop_row['id']]
            p.edit(keep_id,'已保存的运行时译文。',False)
            runtime_store.clear(p)
            with p._database() as db:
                for table in ('runtime_events','runtime_seen','runtime_analysis_revision'):
                    self.assertEqual(db.execute(f'SELECT count(*) FROM {table} WHERE lang=? AND version=?',p._review_key).fetchone()[0],0)
                self.assertEqual(db.execute("SELECT id,status FROM runtime_review WHERE lang=? AND version=?",
                                            p._review_key).fetchall(), [(keep_row['id'],'translated')])
            q=backend.Project(str(root),'zh-CN')
            self.assertEqual({entry['id'] for entry in q.entries
                              if str(entry.get('key','')).startswith('runtime/')},{keep_id})
            self.assertTrue(q.by_id[keep_id]['key'].startswith('runtime/'))
            self.assertEqual(q.by_id[keep_id]['translation'],'已保存的运行时译文。')
            self.assertNotIn(drop_id,q.by_id)
            self.assertGreater(q.install(),0)
            reopened=backend.Project(str(root),'zh-CN')
            self.assertEqual(reopened.by_id[keep_id]['translation'],'已保存的运行时译文。')
            self.assertGreater(reopened.install(),0)

    def test_add_rolls_back_unresolved_pending_and_ignore_releases_it(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN')
                with p._database() as db:
                    runtime_store._schema(db)
                    db.execute('INSERT INTO runtime_review VALUES (?,?,?,?,?,?,?,?,?,?)',
                               (*p._review_key,'stuck','Wait {0} days.','template',1,json.dumps(['Wait many days.']),'context','new',''))
                self.assertEqual(p.runtime_add(['stuck']),set())
                with p._database() as db:
                    self.assertEqual(db.execute("SELECT status FROM runtime_review WHERE id='stuck'").fetchone()[0],'new')
                    db.execute("UPDATE runtime_review SET status='pending' WHERE id='stuck'")
                p.runtime_ignore(['stuck'])
                self.assertEqual(p.runtime_items()[0]['status'],'ignored')

    def test_equal_translation_is_not_a_failed_runtime_event(self):
        import game
        source='RCW 9.94A.411(2)'
        candidate=game._Candidate(source,'Legal citation','renderer/legal citation',(),2,1)
        entry=candidate.entry()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[entry],_candidates={entry['id']:candidate})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                p.entries[0]['translation']=source; p.by_id[entry['id']]['translation']=source
                log.write_text(json.dumps({'id':'e','text':source,'kind':'text'})+'\n',encoding='utf8')
                rows=p.runtime_items(refresh=True)
                self.assertFalse(any(row['kind']=='failed' for row in rows))
                self.assertEqual([(row['source'],row['kind']) for row in rows if row['source']==source],[(source,'text')])

    def test_stale_new_failed_rows_are_removed_but_ignored_ones_stay(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'f1','kind':'failed','text':'A failed courtroom message.'})+'\n'
                               + json.dumps({'id':'f2','kind':'failed','text':'Another failed courtroom message.'})+'\n',encoding='utf8')
                rows=p.runtime_items(refresh=True); self.assertEqual(len(rows),2)
                ignored=next(row for row in rows if row['source']=='A failed courtroom message.')
                p.runtime_ignore([ignored['id']])
                with log.open('a',encoding='utf8') as file:
                    file.write(json.dumps({'id':'normal','kind':'text','text':'The court is now ready.'})+'\n')
                rows=p.runtime_items(refresh=True)
                self.assertTrue(any(row['id']==ignored['id'] and row['status']=='ignored' for row in rows))
                failed=next(row for row in rows if row['source']=='Another failed courtroom message.')
                self.assertEqual((failed['kind'],failed['status'],failed['count']),('failed','new',1))
                source='Another failed courtroom message.'
                entry={'id':'equal','source':source,'translation':'  '+source+' ','locked':True,'key':'test.equal'}
                p.entries.append(entry); p.by_id[entry['id']]=entry
                rows=p.runtime_items(refresh=True)
                self.assertFalse(any(row['source']==source and row['kind']=='failed' for row in rows))
                self.assertTrue(any(row['id']==ignored['id'] and row['status']=='ignored' for row in rows))

    def test_failed_diagnostic_is_pruned_when_entry_no_longer_triggers_it(self):
        import game
        source='The court is now ready.'
        candidate=game._Candidate(source,'ctx','renderer/test',(),2,1)
        entry=candidate.entry(); entry.update(translation='法院已就绪。',locked=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[entry],_candidates={entry['id']:candidate})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                p.by_id[entry['id']]['translation']='法院已就绪。'
                log.write_text(json.dumps({'id':'a','kind':'text','text':source})+'\n',encoding='utf8')
                rows=p.runtime_items(refresh=True)
                self.assertTrue(any(row['source']==source and row['kind']=='failed' for row in rows))
                p.by_id[entry['id']]['translation']=''
                rows=p.runtime_items(refresh=True)
                self.assertFalse(any(row['source']==source and row['kind']=='failed' for row in rows))

    def test_concurrent_refresh_does_not_double_failed_count(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'f','kind':'failed','text':'A failed courtroom message.','count':2})+'\n',encoding='utf8')
                original=runtime_analysis.analyze
                def slow_analyze(*args, **kwargs):
                    time.sleep(0.1)
                    return original(*args, **kwargs)
                with patch.object(runtime_analysis,'analyze',side_effect=slow_analyze), ThreadPoolExecutor(max_workers=2) as pool:
                    futures=[pool.submit(p.runtime_items, refresh=True) for _ in range(2)]
                    results=[future.result(timeout=5) for future in futures]
                for rows in results:
                    failed=next(row for row in rows if row['kind']=='failed')
                    self.assertEqual((failed['source'],failed['count']),('A failed courtroom message.',2))
                with p._database() as db:
                    self.assertEqual(db.execute("SELECT count,status FROM runtime_review WHERE kind='failed'").fetchall(),
                                     [(2,'new')])

    def test_clear_during_refresh_does_not_restore_stale_records(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'a','text':'The court is now ready.','kind':'text'})+'\n',encoding='utf8')
                original=runtime_analysis.analyze
                cleared=[False]
                def clear_while_analyzing(*args, **kwargs):
                    if not cleared[0]:
                        cleared[0]=True
                        runtime_store.clear(p)
                    return original(*args, **kwargs)
                with patch.object(runtime_analysis,'analyze',side_effect=clear_while_analyzing):
                    rows=p.runtime_items(refresh=True)
                self.assertEqual(rows,[])
                with p._database() as db:
                    for table in ('runtime_events','runtime_review','runtime_seen','runtime_analysis_revision'):
                        self.assertEqual(db.execute(f'SELECT count(*) FROM {table} WHERE lang=? AND version=?',p._review_key).fetchone()[0],0)

    def test_unignore_reanalyzes_historical_events_without_new_log_lines(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                def append(identity,number):
                    with log.open('a',encoding='utf8') as file:
                        file.write(json.dumps({'id':identity,'text':f'The court scheduled {number} hearings today.'})+'\n')
                for number in (1,2,3): append(str(number),number)
                rows=p.runtime_items(refresh=True); row=next(item for item in rows if item['kind']=='template')
                self.assertEqual(row['count'],3)
                p.runtime_ignore([row['id']])
                append('4',4)
                rows=p.runtime_items(refresh=True); row=next(item for item in rows if item['id']==row['id'])
                self.assertEqual((row['status'],row['count']),('ignored',3))
                p.runtime_ignore([row['id']],False)
                rows=p.runtime_items(refresh=True); row=next(item for item in rows if item['id']==row['id'])
                self.assertEqual((row['status'],row['count']),('new',4))

    def test_refresh_analyzes_without_holding_sqlite_write_lock(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'a','text':'The court is now ready.','kind':'text'})+'\n',encoding='utf8')
                original=runtime_analysis.analyze
                def analyze_while_writing(*args,**kwargs):
                    connection=sqlite3.connect(p.memory/'translations.db',timeout=0.05)
                    try:
                        connection.execute('BEGIN IMMEDIATE')
                        connection.rollback()
                    finally:
                        connection.close()
                    return original(*args,**kwargs)
                with patch.object(runtime_analysis,'analyze',side_effect=analyze_while_writing):
                    rows=p.runtime_items(refresh=True)
                self.assertEqual(len(rows),1)

    def test_symlink_log_is_not_followed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'data'), patch.object(backend,'game',SimpleNamespace(scan=scan)), patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                target=root/'outside.jsonl'; target.write_text(json.dumps({'id':'a','text':'The court is now ready.','kind':'text'})+'\n',encoding='utf8')
                try:
                    os.symlink(target,log)
                except (OSError,NotImplementedError):
                    self.skipTest('Symbolic links are unavailable')
                self.assertEqual(p.runtime_items(refresh=True),[])
