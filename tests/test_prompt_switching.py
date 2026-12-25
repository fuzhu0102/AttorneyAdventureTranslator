import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
import backend
import engine
import ui


class PromptSwitchingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.enterContext(patch.object(backend, 'DATA', self.path))
        self.windows = []
        self.addCleanup(self.close_windows)

    def close_windows(self):
        for window in self.windows:
            with patch.object(ui, 'confirm', return_value=True):
                window.close()
            window.deleteLater()
        self.app.processEvents()

    def window(self):
        result = ui.Window(auto_start=False)
        self.windows.append(result)
        return result

    def seed(self, data):
        (self.path / 'config.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')

    def test_legacy_profiles_import_without_writing(self):
        self.seed({'profiles': {
            'A': {'provider': 'Ollama', 'model': 'alpha', 'prompt': '旧翻译 A', 'review_prompt': '旧复核 A', 'glossary': '旧术语 A'},
            'B': {'provider': 'Ollama', 'model': 'beta', 'prompt': '旧翻译 B', 'review_prompt': '旧复核 B', 'glossary': '旧术语 B'},
        }, 'active_profile': 'B'})
        original = (self.path / 'config.json').read_bytes()
        w = self.window()
        self.assertEqual((w.prompt.toPlainText(), w.review_prompt.toPlainText(), w.glossary.toPlainText()),
                         ('旧翻译 B', '旧复核 B', '旧术语 B'))
        self.assertEqual((self.path / 'config.json').read_bytes(), original)
        self.assertIn(('旧翻译 A', '旧复核 A', '旧术语 A'),
                      [(p['prompt'], p['review_prompt'], p['glossary']) for p in w.prompt_profiles.values()])

    def test_independent_drafts_save_restart_and_real_engine_requests(self):
        self.seed({'profiles': {'A': {'provider': 'Ollama', 'model': 'model-a'},
                                'B': {'provider': 'Ollama', 'model': 'model-b'}},
                   'active_profile': 'A',
                   'prompt_profiles': {'A': {'prompt': '翻译 A', 'review_prompt': '复核 A', 'glossary': '术语 A'},
                                       'B': {'prompt': '翻译 B {glossary}', 'review_prompt': '复核 B {glossary}', 'glossary': '术语 B'}},
                   'active_prompt_profile': 'A'})
        w = self.window()
        w.primary_fields.model.setText('model-a-draft')
        w.prompt.setPlainText('翻译 A 草稿')
        ui.set_combo(w.profile_picker, 'B')
        ui.set_combo(w.prompt_profile_picker, 'B')
        self.assertEqual(w.primary_fields.model.text(), 'model-b')
        self.assertEqual(w.prompt.toPlainText(), '翻译 B {glossary}')
        w.primary_fields.model.setText('model-b-draft')
        w.review_prompt.setPlainText('复核 B 草稿 {glossary}')
        ui.set_combo(w.profile_picker, 'A')
        ui.set_combo(w.prompt_profile_picker, 'A')
        self.assertEqual(w.primary_fields.model.text(), 'model-a-draft')
        self.assertEqual(w.prompt.toPlainText(), '翻译 A 草稿')
        self.assertTrue(w.save_prompt_settings())
        disk = json.loads((self.path / 'config.json').read_text(encoding='utf8'))
        self.assertEqual(disk['profiles']['A']['model'], 'model-a')
        self.assertEqual(disk['prompt_profiles']['A']['prompt'], '翻译 A 草稿')
        self.assertTrue(w.save_settings())
        reopened = self.window()
        ui.set_combo(reopened.profile_picker, 'B')
        ui.set_combo(reopened.prompt_profile_picker, 'B')
        self.assertEqual(reopened.primary_fields.model.text(), 'model-b-draft')
        self.assertEqual(reopened.review_prompt.toPlainText(), '复核 B 草稿 {glossary}')

        payloads = []
        def fake_request(provider, url, headers, config, cancel, payload=None):
            payloads.append(payload)
            field = 'reviews' if len(payloads) == 2 else 'translations'
            row = {'id': 'x', 'status': 'keep', 'translation': '', 'reason': ''} if field == 'reviews' else {'id': 'x', 'translation': '译文'}
            return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps({field: [row]}, ensure_ascii=False)}}]}
        entry = {'id': 'x', 'source': 'Evidence', 'translation': '已有译文', 'key': 'x', 'context': '', 'placeholders': []}
        with patch.object(engine, '_request_json', side_effect=fake_request):
            engine.translate([entry], 'zh-CN', reopened.collect_profile(), Event())
            engine.review([entry], 'zh-CN', reopened.collect_profile(), Event())
        self.assertEqual([p['model'] for p in payloads], ['model-b-draft', 'model-b-draft'])
        self.assertIn('翻译 B', payloads[0]['messages'][1]['content'])
        self.assertIn('术语 B', payloads[0]['messages'][1]['content'])
        self.assertIn('复核 B 草稿', payloads[1]['messages'][1]['content'])
        self.assertIn('术语 B', payloads[1]['messages'][1]['content'])

    def test_saving_model_does_not_commit_prompt_draft(self):
        self.seed({'profiles': {'A': {'provider': 'Ollama', 'model': 'old'}}, 'active_profile': 'A',
                   'prompt_profiles': {'P': {'prompt': '原提示', 'review_prompt': '原复核', 'glossary': '原术语'}},
                   'active_prompt_profile': 'P'})
        w = self.window()
        w.prompt.setPlainText('未保存的新提示')
        w.primary_fields.model.setText('new')
        self.assertTrue(w.save_settings())
        disk = json.loads((self.path / 'config.json').read_text(encoding='utf8'))
        self.assertEqual(disk['profiles']['A']['model'], 'new')
        self.assertEqual(disk['prompt_profiles']['P']['prompt'], '原提示')
        reopened = self.window()
        self.assertEqual(reopened.prompt.toPlainText(), '原提示')
        self.assertEqual(w.prompt.toPlainText(), '未保存的新提示')

    def test_migration_preserves_unedited_custom_formatting(self):
        original = '首行\r\n次行\u00a0空格\u2028换行'
        self.seed({'profiles': {'A': {'provider': 'Ollama', 'model': 'a', 'prompt': original,
                                      'review_prompt': '复核\r\n第二行', 'glossary': '术语\u00a0X'}},
                   'active_profile': 'A'})
        w = self.window()
        self.assertEqual(w.prompt_profiles[w.prompt_profile_name]['prompt'], original)
        self.assertTrue(w.save_prompt_settings())
        disk = json.loads((self.path / 'config.json').read_text(encoding='utf8'))
        saved = disk['prompt_profiles'][disk['active_prompt_profile']]
        self.assertEqual(saved['prompt'], original)
        self.assertEqual(saved['review_prompt'], '复核\r\n第二行')
        self.assertEqual(saved['glossary'], '术语\u00a0X')
