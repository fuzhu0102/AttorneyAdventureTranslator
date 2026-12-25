import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
import backend
import ui

class PromptProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(['prompt-profile-tests'])

    def setUp(self):
        self.tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(backend, 'DATA', Path(self.tmp)))
        self.original = 'custom\r\nnonbreaking\u00a0text'
        backend.save_settings({'profiles': {'A': {'model':'model-a', 'prompt':self.original, 'review_prompt':'review-a', 'glossary':'a=b'}, 'B': {'model':'model-b','prompt':'second', 'review_prompt':'review-b', 'glossary':'c=d'}}, 'active_profile':'A'})
        self.window = ui.Window(auto_start=False)
        self.addCleanup(self.window.deleteLater)

    def test_independent_save_and_switch(self):
        w=self.window
        self.assertFalse(w.has_unsaved_prompt_profiles())
        w.primary_fields.model.setText('model-draft')
        w.prompt.setPlainText('prompt-draft')
        w.review_prompt.setPlainText('review-draft')
        w.glossary.setPlainText('draft=term')
        self.assertTrue(w.save_prompt_settings())
        saved=backend.load_settings()
        self.assertEqual(saved['profiles']['A']['model'],'model-a')
        self.assertEqual(saved['prompt_profiles']['A']['prompt'],'prompt-draft')
        self.assertTrue(w.has_unsaved_profiles())
        w.prompt.setPlainText('unsaved-prompt')
        self.assertTrue(w.save_settings())
        saved=backend.load_settings()
        self.assertEqual(saved['profiles']['A']['model'],'model-draft')
        self.assertEqual(saved['prompt_profiles']['A']['prompt'],'prompt-draft')
        ui.set_combo(w.profile_picker,'B')
        self.assertEqual(w.prompt.toPlainText(),'unsaved-prompt')
        ui.set_combo(w.prompt_profile_picker,'B')
        self.assertEqual(w.prompt.toPlainText(),'second')
        self.assertTrue(w.has_unsaved_prompt_profiles())
        ui.set_combo(w.prompt_profile_picker,'A')
        self.assertEqual(w.prompt.toPlainText(),'unsaved-prompt')
        w.change_language('en')
        self.assertEqual(w.prompt.toPlainText(),'unsaved-prompt')
        self.assertEqual(w.collect_profile()['review_prompt'],'review-draft')
        self.assertEqual(w.collect_profile()['glossary'],'draft=term')

    def test_unchanged_custom_text_preserved_and_selection_saved(self):
        w=self.window
        self.assertTrue(w.save_prompt_settings())
        self.assertEqual(backend.load_settings()['prompt_profiles']['A']['prompt'],self.original)
        ui.set_combo(w.prompt_profile_picker,'B')
        self.assertTrue(w.has_unsaved_prompt_profiles())
        self.assertTrue(w.save_prompt_settings())
        saved=backend.load_settings()
        self.assertEqual(saved['active_prompt_profile'],'B')
        reopened=ui.Window(auto_start=False)
        self.addCleanup(reopened.deleteLater)
        self.assertEqual(reopened.prompt_profile_name,'B')
        self.assertEqual(reopened.prompt.toPlainText(),'second')
        self.assertEqual(saved['prompt_profiles']['A']['prompt'],self.original)
