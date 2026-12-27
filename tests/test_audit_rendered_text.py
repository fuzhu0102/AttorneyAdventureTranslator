import importlib.util
import json, sqlite3, shutil, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
spec = importlib.util.spec_from_file_location("audit_rendered_text", Path(__file__).resolve().parents[1] / "tools" / "audit_rendered_text.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class RenderedAuditTests(unittest.TestCase):
    def test_dedup_invalid_and_overlapping_kinds(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'x.jsonl'
            rows=[{'text':'hello there','kind':'text'},{'text':'hello there','kind':'failed'},
                  {'text':'中文','kind':'slot'}, {'text':9}, 'not json']
            path.write_text('\n'.join(json.dumps(x,ensure_ascii=False) if not isinstance(x,str) else x for x in rows)+'\n',encoding='utf8')
            total,invalid,items=audit.read_records(path)
            self.assertEqual((total,invalid,len(items)),(5,2,2))
            self.assertEqual(items['hello there'],{'text','failed'})

    def test_candidate_classification(self):
        self.assertEqual(audit.classify('The file is open.','The file is open.'),'unchanged_candidate')
        self.assertEqual(audit.classify('The file is open.','案件 file is open。'),'mixed_language_candidate')
        self.assertEqual(audit.classify('The file is open.','案件已打开。'),'chinese_or_other')
        for text in ('CR-2025-123','RCW 9.94A.510','Alex Chen','DNA'):
            self.assertEqual(audit.classify(text,text),'suspected_noise')

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_text_is_data_and_not_executed(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'x.jsonl'
            malicious="'); globalThis.compromised = true; //"
            path.write_text(json.dumps({'text':malicious,'kind':'text'})+'\n',encoding='utf8')
            module=b'''export function localize(value) { if (globalThis.compromised) throw Error(); return value; }'''
            with patch.object(audit,'make_module',return_value=module):
                result=audit.audit('unused','unused',path)
            self.assertEqual(result['unique_texts'],1)
            self.assertEqual(sum(result['candidate_categories'].values()),1)
            self.assertNotIn(malicious,json.dumps(result))


    def test_make_module_passes_entries_and_closes_connections(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / 'translations.db'
            candidate = audit.game._Candidate('Hello world.', 'test', 'renderer/test/text', (), 2, 1)
            entry = candidate.entry()
            connection = sqlite3.connect(database)
            try:
                with connection:
                    connection.execute('CREATE TABLE memory (lang TEXT, id TEXT, source TEXT, hint TEXT, translation TEXT, locked INTEGER, PRIMARY KEY(lang,id))')
                    connection.execute("INSERT INTO memory VALUES ('zh-CN',?,'Hello world.','','你好世界。',0)", (entry['id'],))
            finally:
                connection.close()
            scan = SimpleNamespace(
                entries=[entry], _candidates={entry['id']: candidate}, fingerprint='fixture',
                _charge_catalog=[], _plural_suffixes={}, _inline_skeletons=set(), _static_inline_texts=set(),
                _dynamic_candidates=[], _dynamic_sources={}, _event_candidates=[], _career_local_candidates=[])
            captured = {}
            closed = []
            real_connect = sqlite3.connect
            class TrackedConnection:
                def __init__(self, connection): self.connection = connection
                def __getattr__(self, name): return getattr(self.connection, name)
                def __enter__(self): self.connection.__enter__(); return self
                def __exit__(self, *args): return self.connection.__exit__(*args)
                def backup(self, target): return self.connection.backup(getattr(target, 'connection', target))
                def close(self): closed.append(True); return self.connection.close()
            def tracked_connect(*args, **kwargs):
                return TrackedConnection(real_connect(*args, **kwargs))
            def fake_localization(import_path, translated, **kwargs):
                captured['entries'] = kwargs.get('entries')
                captured['translated'] = translated
                return b'export function localize(value){return value;}'
            with patch.object(audit.game, 'scan', return_value=scan), \
                    patch.object(audit.game, '_localization', side_effect=fake_localization), \
                    patch.object(audit.sqlite3, 'connect', side_effect=tracked_connect):
                module = audit.make_module('unused', database, 'zh-CN')
            self.assertEqual(module, b'export function localize(value){return value;}')
            self.assertEqual(closed, [True, True])
            self.assertEqual(captured['entries'][0]['translation'], '你好世界。')
            self.assertEqual(len(captured['translated']), 1)
            self.assertEqual(captured['translated'][0][0].source, 'Hello world.')

    def test_redaction_and_short_ui_is_not_discarded_as_person(self):
        raw='Judge Alice Smith on CR-2024-123 cited CrR 3.2 and supersecretword 99'
        pattern=audit.anonymized_pattern(raw)
        for sensitive in ('Alice','Smith','CR-2024-123','supersecretword','99'):
            self.assertNotIn(sensitive,pattern)
        self.assertEqual(audit.classify('Your Offer','Your Offer'),'short_or_identifier_candidate')

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_before_after_comparison_stays_in_memory(self):
        import base64
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'x.jsonl';path.write_text(json.dumps({'text':'The court has decided.'})+'\n',encoding='utf8')
            before=b'export function localize(x){return x;}'
            after='export function localize(x){return "法院已决定。";}'.encode('utf8')
            with patch.object(audit,'make_module',return_value=after), patch.object(audit,'baseline_module',return_value=base64.b64encode(before).decode()):
                result=audit.audit('unused','unused',path,before_source='trusted',include_patterns=True)
            self.assertEqual(result['comparison']['changed_samples'],1)
            self.assertNotIn('The court has decided.',json.dumps(result))
