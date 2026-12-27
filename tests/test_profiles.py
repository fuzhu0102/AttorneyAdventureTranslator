"""Exercise explicit profile saves through the desktop UI without a live account."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QLabel

import backend
import ui


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["profile-tests"])

    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.directory = Path(folder)
        self.enterContext(patch.object(backend, "DATA", self.directory))
        self.settings = self.directory / "config.json"
        backend.save_settings({
            "active_profile": "庭审",
            "target": "zh-CN",
            "ui_language": "zh-CN",
            "profiles": {
                "庭审": {"provider": "Custom", "base_url": "https://example.test/v1",
                       "model": "court-test", "api_key": "test-court-secret", "remember": True},
                "菜单": {"provider": "Ollama", "model": "menu-test"},
            },
        })
        self.before = self.settings.read_bytes()
        self.window = ui.Window(auto_start=False)
        self.addCleanup(self.release_window, self.window)

    def release_window(self, window):
        window.deleteLater()
        self.app.processEvents()

    def assert_status(self, window, state):
        self.assertIn(state, [label.text() for label in window.findChildren(QLabel)])

    def test_old_builtin_review_prompts_upgrade_but_custom_edits_survive(self):
        for old in (ui.engine.LEGACY_DEFAULT_REVIEW_PROMPT, ui.messages.LEGACY_DEFAULT_REVIEW_PROMPT_EN):
            with self.subTest(prompt=old[:30]):
                self.assertEqual(ui.normalize_profile({"review_prompt": old})["review_prompt"],
                                 ui.engine.DEFAULT_REVIEW_PROMPT)
                custom = old + "\n保留人工补充的要求。"
                self.assertEqual(ui.normalize_profile({"review_prompt": custom})["review_prompt"], custom)

    def test_switching_provider_preserves_each_services_settings_across_saves(self):
        self.assert_status(self.window, "·已保存")
        fields = self.window.primary_fields
        ui.set_combo(fields.provider, "Ollama")
        self.assertEqual(fields.key.text(), "")
        self.assertEqual(fields.base_url.text(), "")
        self.assert_status(self.window, "·未保存")
        fields.model.setText("offline-test")
        fields.base_url.setText("http://127.0.0.1:8081/v1")
        self.assertEqual(self.settings.read_bytes(), self.before)

        ui.set_combo(fields.provider, "Custom")
        self.assertEqual(fields.key.text(), "test-court-secret")
        self.assertEqual(fields.base_url.text(), "https://example.test/v1")
        ui.set_combo(fields.provider, "Ollama")
        self.assertEqual(fields.model.text(), "offline-test")
        self.assertEqual(fields.base_url.text(), "http://127.0.0.1:8081/v1")
        self.window.save_clicked()
        self.assert_status(self.window, "·已保存")
        self.assertNotIn(b"test-court-secret", self.settings.read_bytes())
        saved = backend.load_settings()
        self.assertEqual(saved["profiles"]["庭审"]["provider"], "Ollama")

        reopened = ui.Window(auto_start=False)
        self.addCleanup(self.release_window, reopened)
        ui.set_combo(reopened.primary_fields.provider, "Custom")
        self.assertEqual(reopened.primary_fields.key.text(), "test-court-secret")
        self.assertEqual(reopened.primary_fields.base_url.text(), "https://example.test/v1")

    def test_switching_profiles_languages_and_pages_keeps_drafts_off_disk(self):
        self.window.primary_fields.model.setText("court-draft")
        self.assert_status(self.window, "·未保存")
        ui.set_combo(self.window.profile_picker, "菜单")
        self.assert_status(self.window, "·已保存")
        self.window.primary_fields.model.setText("menu-draft")
        self.window.change_page(2)
        self.window.change_page(0)
        self.window.change_language("en")
        self.assertEqual(backend.load_settings()["ui_language"], "en")
        self.assertNotIn("court-draft", self.settings.read_text(encoding="utf-8"))
        self.assertNotIn("menu-draft", self.settings.read_text(encoding="utf-8"))
        ui.set_combo(self.window.profile_picker, "庭审")
        self.assertEqual(self.window.primary_fields.model.text(), "court-draft")
        self.window.change_language("zh-CN")
        self.assertEqual(backend.load_settings()["ui_language"], "zh-CN")
        self.assert_status(self.window, "·未保存")
        self.assertNotIn("court-draft", self.settings.read_text(encoding="utf-8"))
        self.assertNotIn("menu-draft", self.settings.read_text(encoding="utf-8"))

        self.window.save_clicked()
        self.assert_status(self.window, "·已保存")
        saved = backend.load_settings()["profiles"]
        self.assertEqual(saved["庭审"]["model"], "court-draft")
        self.assertEqual(saved["菜单"]["model"], "menu-draft")

    def test_switching_back_without_edits_returns_to_saved_status(self):
        fields = self.window.primary_fields
        ui.set_combo(fields.provider, "Ollama")
        self.assert_status(self.window, "·未保存")
        ui.set_combo(fields.provider, "Custom")
        self.assert_status(self.window, "·已保存")
        self.assertEqual(self.settings.read_bytes(), self.before)

    def test_new_rename_and_delete_are_staged_until_save(self):
        with patch.object(self.window, "profile_input", return_value="新增方案"):
            self.window.new_profile()
        self.assert_status(self.window, "·未保存")
        with patch.object(self.window, "profile_input", return_value="改名方案"):
            self.window.rename_profile()
        self.assertEqual(self.window.profile_picker.currentData(), "改名方案")
        ui.set_combo(self.window.profile_picker, "菜单")
        with patch.object(ui, "confirm", return_value=True):
            self.window.delete_profile()
        self.assertEqual(self.settings.read_bytes(), self.before)
        self.window.save_clicked()
        self.assertEqual(set(backend.load_settings()["profiles"]), {"庭审", "改名方案"})

    def test_normal_actions_use_drafts_without_saving_them(self):
        self.window.primary_fields.model.setText("unsaved-model")
        project = SimpleNamespace(entries=[], version="test", installed=False,
                                  unfinished_ids=set(), review_remaining=0)
        self.window.scanned(project, self.window.game_folder(), self.window.target_tag())
        with patch.object(self.window, "start_job") as jobs:
            self.window.check_service(self.window.primary_fields, models=False)
            self.window.check_service(self.window.primary_fields, models=True)
            self.window.start_translation()
            self.window.review()
        self.assertEqual([call.args[0] for call in jobs.call_args_list],
                         ["测试连接", "获取模型", "翻译文本", "复核译文"])
        self.assertEqual(self.settings.read_bytes(), self.before)
        self.assert_status(self.window, "·未保存")

    def test_failed_manual_save_keeps_draft_and_does_not_change_disk(self):
        self.window.primary_fields.model.setText("continue-editing")
        with patch.object(backend, "save_settings", side_effect=OSError("test write failure")), \
                patch.object(ui, "offer_error"):
            self.window.save_clicked()
        self.assert_status(self.window, "·未保存")
        self.assertEqual(self.window.primary_fields.model.text(), "continue-editing")
        self.assertEqual(self.settings.read_bytes(), self.before)

    def test_closing_with_unsaved_changes_requires_a_choice_and_keeps_disk_intact(self):
        self.window.primary_fields.model.setText("closing-draft")
        event = QCloseEvent()
        with patch.object(ui, "confirm", return_value=False) as confirm:
            self.window.closeEvent(event)
        confirm.assert_called_once()
        self.assertFalse(event.isAccepted())
        self.assertEqual(self.settings.read_bytes(), self.before)

        with patch.object(ui, "confirm", return_value=True):
            self.window.closeEvent(event)
        self.assertTrue(event.isAccepted())
        self.assertEqual(self.settings.read_bytes(), self.before)


if __name__ == "__main__":
    unittest.main()
