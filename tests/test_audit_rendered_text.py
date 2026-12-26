import importlib.util
import json, shutil, tempfile, unittest
from pathlib import Path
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
