import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import backend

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
