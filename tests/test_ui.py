import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
import backend
import engine
import messages
import ui


class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name)
        self.windows = []
        self.enterContext(patch.object(backend, "DATA", self.data))
        self.addCleanup(ui.set_language, self.app, "zh-CN")
        self.addCleanup(self.close_windows)

    def close_windows(self):
        for window in list(self.windows):
            self.close_window(window)

    def close_window(self, window):
        window._worker = None
        window._close_after_job = False
        window.close()
        window.deleteLater()
        self.app.processEvents()
        if window in self.windows:
            self.windows.remove(window)

    def make_window(self):
        window = ui.Window(auto_start=False)
        self.windows.append(window)
        return window

    def wait_for(self, predicate, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(0.005)
        return predicate()

    def test_close_event_closes_when_worker_finishes_during_confirmation(self):
        window = self.make_window()
        worker = SimpleNamespace(cancel=Event())
        window._worker = worker
        window._job_name = "测试连接"
        event = QCloseEvent()
        event.ignore()

        def finish_during_dialog(*args):
            window._worker = None
            return True

        with patch.object(ui, "confirm", side_effect=finish_during_dialog):
            window.closeEvent(event)
        self.assertTrue(event.isAccepted())
        self.assertFalse(window._close_after_job)

    def test_close_event_cancels_any_running_worker_when_ending(self):
        window = self.make_window()
        worker = SimpleNamespace(cancel=Event())
        window._worker = worker
        window._job_name = "测试连接"
        event = QCloseEvent()
        event.ignore()
        with patch.object(ui, "confirm", return_value=True):
            window.closeEvent(event)
        self.assertFalse(event.isAccepted())
        self.assertTrue(window._close_after_job)
        self.assertTrue(worker.cancel.is_set())

        other = self.make_window()
        other_worker = SimpleNamespace(cancel=Event())
        other._worker = other_worker
        other._job_name = "测试连接"
        event = QCloseEvent()
        event.ignore()
        with patch.object(ui, "confirm", return_value=False):
            other.closeEvent(event)
        self.assertFalse(event.isAccepted())
        self.assertFalse(other._close_after_job)
        self.assertFalse(other_worker.cancel.is_set())

    def test_start_job_resets_close_after_job(self):
        window = self.make_window()
        gate = Event()
        window._close_after_job = True
        window.start_job("测试任务", lambda job: gate.wait(5), lambda result: None)
        try:
            self.assertFalse(window._close_after_job)
            worker = window._worker
            self.assertIsNotNone(worker)
        finally:
            gate.set()
        self.assertTrue(worker.wait(4000))
        self.assertTrue(self.wait_for(lambda: window._worker is None))
        self.assertFalse(window._close_after_job)

    def test_connection_and_model_list_requests_receive_cancel(self):
        window = self.make_window()
        jobs = []

        def start_job(name, action, done, **kwargs):
            job = SimpleNamespace(cancel=Event())
            jobs.append(job)
            action(job)

        with patch.object(window, "start_job", side_effect=start_job), \
                patch.object(engine, "list_models", return_value=["model"]) as list_models, \
                patch.object(engine, "test_connection", return_value="ok") as test_connection:
            window.check_service(window.primary_fields, models=True)
            self.assertEqual(list_models.call_count, 1)
            self.assertIs(list_models.call_args.args[1], jobs[-1].cancel)
            window.check_service(window.primary_fields, models=False)
            self.assertEqual(test_connection.call_count, 1)
            self.assertIs(test_connection.call_args.args[1], jobs[-1].cancel)

    def test_table_tooltips_escape_html_and_keep_display_text(self):
        raw_source = '<b>Objection!</b> & <img src="file:///tmp/local.png">'
        raw_translation = '<img src="file:///tmp/other.png"> 反对！'
        model = ui.MemoryTable(None)
        model.replace([{"source": raw_source, "translation": raw_translation, "locked": False}])
        for column, expected in ((1, raw_source), (2, raw_translation)):
            index = model.index(0, column)
            self.assertEqual(model.data(index, Qt.ItemDataRole.DisplayRole), expected)
            tooltip = model.data(index, Qt.ItemDataRole.ToolTipRole)
            self.assertIn("&lt;img", tooltip)
            if "&" in expected:
                self.assertIn("&amp;", tooltip)
            self.assertNotIn("<b>", tooltip)
            self.assertNotIn("<img", tooltip)

        review_source = '<b>Objection!</b>'
        review_current = '<b>反对</b>'
        review_proposed = '<img src="file:///tmp/proposed.png"> 反对！'
        review_reason = '<b>Punctuation</b> & <img src="file:///tmp/reason.png">'
        review = ui.ReviewTable([{
            "id": "first", "source": review_source, "translation": review_current,
            "proposed": review_proposed, "reason": review_reason, "stale": False,
        }], None)
        for column, expected in ((1, review_source), (2, review_current), (3, review_proposed), (4, review_reason)):
            index = review.index(0, column)
            self.assertEqual(review.data(index, Qt.ItemDataRole.DisplayRole), expected)
            tooltip = review.data(index, Qt.ItemDataRole.ToolTipRole)
            self.assertIn("&lt;", tooltip)
            self.assertNotIn("<b>", tooltip)
            self.assertNotIn("<img", tooltip)

    def test_empty_cells_have_no_tooltip(self):
        self.assertEqual(ui.tooltip_html(""), "")
        model = ui.MemoryTable(None)
        model.replace([{"source": "Objection.", "translation": "", "locked": False}])
        self.assertEqual(model.data(model.index(0, 2), Qt.ItemDataRole.ToolTipRole), "")
        review = ui.ReviewTable([{
            "id": "first", "source": "Objection.", "translation": "反对。",
            "proposed": "", "reason": "", "stale": False,
        }], None)
        self.assertEqual(review.data(review.index(0, 3), Qt.ItemDataRole.ToolTipRole), "")

    def test_version_tooltip_escapes_html(self):
        window = self.make_window()
        version = 'v1 <b>build</b> & <img src="file:///tmp/version.png">'
        window.project_folder = str(self.data)
        window.project_target = "zh-CN"
        window.folder.setText(str(self.data))
        window.set_target("zh-CN")
        window.project = SimpleNamespace(
            version=version, entries=[], installed=False, unfinished_ids=set(), review_remaining=0,
        )
        window.refresh()
        self.assertEqual(window.version.text(), version)
        tooltip = window.version.toolTip()
        self.assertIn("&lt;b&gt;", tooltip)
        self.assertIn("&amp;", tooltip)
        self.assertNotIn("<b>", tooltip)
        self.assertNotIn("<img", tooltip)

    def test_dirty_config_initializes_with_safe_defaults(self):
        config = {
            "profiles": {"默认": {
                "provider": "Custom",
                "timeout": "not-a-number",
                "retries": None,
                "batch_size": 1000,
                "concurrency": "4",
                "context_depth": 99,
                "review_context_depth": "12",
                "review_batch_size": 0,
                "llm_params": "not-a-dict",
                "llm_extra": ["not", "a", "dict"],
                "secondary": {
                    "provider": "Custom",
                    "timeout": [],
                    "retries": {},
                    "llm_params": 7,
                    "llm_extra": "bad",
                },
            }},
            "active_profile": "默认",
            "ui_language": "zh-CN",
        }
        (self.data / "config.json").write_text(json.dumps(config), encoding="utf-8")
        window = self.make_window()
        self.assertEqual(window.timeout.value(), 60)
        self.assertEqual(window.retries.value(), 2)
        self.assertEqual(window.batch_size.value(), 20)
        self.assertEqual(window.concurrency.value(), 2)
        self.assertEqual(window.context_depth.value(), 4)
        self.assertEqual(window.review_context_depth.value(), 12)
        self.assertEqual(window.review_batch_size.value(), 100)
        self.assertEqual(window.primary_fields.llm_params, {})
        self.assertEqual(window.primary_fields.llm_extra, {})
        self.assertEqual(window.secondary_fields.llm_params, {})
        self.assertEqual(window.secondary_fields.llm_extra, {})

    def test_dirty_profiles_container_initializes_with_default_profile(self):
        (self.data / "config.json").write_text(
            json.dumps({"profiles": ["not", "a", "dict"], "active_profile": 4, "ui_language": "zh-CN"}),
            encoding="utf-8",
        )
        window = self.make_window()
        self.assertEqual(window.profile_name, "默认")
        self.assertIn("默认", window.profiles)

    def test_review_batch_size_scope_enable_and_persistence(self):
        window = self.make_window()
        self.assertEqual(window.review_batch_size.minimum(), 1)
        self.assertEqual(window.review_batch_size.maximum(), 200)
        self.assertEqual(window.review_batch_size.value(), 100)
        self.assertEqual(window.review_scope.currentData(), "single")
        self.assertFalse(window.review_batch_size.isEnabled())
        ui.set_combo(window.review_scope, "segment")
        self.assertTrue(window.review_batch_size.isEnabled())
        window.review_batch_size.setValue(37)
        self.assertTrue(window.save_settings())
        self.close_window(window)

        reopened = self.make_window()
        self.assertEqual(reopened.review_scope.currentData(), "segment")
        self.assertEqual(reopened.review_batch_size.value(), 37)
        self.assertTrue(reopened.review_batch_size.isEnabled())

    def test_review_task_passes_review_batch_size(self):
        window = self.make_window()
        captured = {}

        class Project:
            def review(self, config, cancel, progress):
                captured.update(config)
                return "复核完成，已复核 0/0 条。"

        window.project_folder = str(self.data)
        window.project_target = "zh-CN"
        window.folder.setText(str(self.data))
        window.set_target("zh-CN")
        window.project = Project()
        ui.set_combo(window.primary_fields.provider, "Ollama")
        window.primary_fields.model.setText("test-model")
        window.review_batch_size.setValue(42)

        def start_job(name, action, done, **kwargs):
            job = SimpleNamespace(cancel=Event(), progress=SimpleNamespace(emit=lambda *args: None))
            done(action(job))

        with patch.object(window, "start_job", side_effect=start_job):
            window.review()
        self.assertEqual(captured.get("review_batch_size"), 42)

    def test_key_decrypt_failure_hint_and_ciphertext_preserved(self):
        expected = messages.localize("Windows 无法处理已保存的凭证。请重新输入。", "zh-CN")
        cases = (
            ("primary", {"provider": "OpenAI", "remember": True, "protected_key": "not-valid-base64-or-cipher"}),
            ("secondary", {"provider": "OpenAI", "secondary": {
                "provider": "Ollama", "remember": True, "protected_key": 123,
            }}),
        )
        for location, profile in cases:
            with self.subTest(location=location):
                (self.data / "config.json").write_text(
                    json.dumps({"profiles": {"默认": profile}, "active_profile": "默认", "ui_language": "zh-CN"}),
                    encoding="utf-8",
                )
                original = json.loads((self.data / "config.json").read_text(encoding="utf-8"))["profiles"]["默认"]
                window = self.make_window()
                self.assertTrue(window.primary_fields.key_decrypt_failed or window.secondary_fields.key_decrypt_failed)
                self.assertEqual(window.saved_hint.text(), expected)
                self.assertTrue(window.save_settings())
                saved = json.loads((self.data / "config.json").read_text(encoding="utf-8"))["profiles"]["默认"]
                original_node = original if location == "primary" else original["secondary"]
                saved_node = saved if location == "primary" else saved["secondary"]
                self.assertEqual(saved_node["protected_key"], original_node["protected_key"])
                self.assertNotIn("key_decrypt_failed", saved_node)
                self.assertNotIn("api_key", saved_node)
                self.assertEqual(window.saved_hint.text(), expected)
                window.change_language("en")
                self.assertEqual(window.saved_hint.text(),
                                 messages.localize("Windows 无法处理已保存的凭证。请重新输入。", "en"))
                self.close_window(window)

    def test_save_settings_clears_resolved_key_decrypt_failure(self):
        profile = {
            "provider": "OpenAI", "remember": True, "protected_key": "broken-primary",
            "secondary": {"provider": "Ollama", "remember": True, "protected_key": 123},
        }
        (self.data / "config.json").write_text(
            json.dumps({"profiles": {"默认": profile}, "active_profile": "默认", "ui_language": "zh-CN"}),
            encoding="utf-8",
        )
        window = self.make_window()
        self.assertTrue(window.primary_fields.key_decrypt_failed)
        self.assertTrue(window.secondary_fields.key_decrypt_failed)
        window.primary_fields.key.setText("replacement-secret")
        window.secondary_fields.remember.setChecked(False)
        self.assertTrue(window.save_settings())
        self.assertFalse(window.primary_fields.key_decrypt_failed)
        self.assertFalse(window.secondary_fields.key_decrypt_failed)
        saved = json.loads((self.data / "config.json").read_text(encoding="utf-8"))["profiles"]["默认"]
        self.assertNotEqual(saved["protected_key"], "broken-primary")
        self.assertNotIn("key_decrypt_failed", saved)
        self.assertNotIn("protected_key", saved["secondary"])
        self.assertNotIn("key_decrypt_failed", saved["secondary"])
        loaded = backend.load_settings()["profiles"]["默认"]
        self.assertEqual(loaded["api_key"], "replacement-secret")

    def test_rename_profile_preserves_unreadable_protected_keys(self):
        profile = {
            "provider": "OpenAI", "remember": True, "protected_key": "broken-primary",
            "secondary": {"provider": "Ollama", "remember": True, "protected_key": 123},
        }
        (self.data / "config.json").write_text(
            json.dumps({"profiles": {"默认": profile}, "active_profile": "默认", "ui_language": "zh-CN"}),
            encoding="utf-8",
        )
        window = self.make_window()
        window.profiles["默认"].pop("protected_key", None)
        window.profiles["默认"]["secondary"].pop("protected_key", None)
        with patch.object(ui.QInputDialog, "getText", return_value=("改名后", True)):
            window.rename_profile()
        saved = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(list(saved["profiles"]), ["改名后"])
        renamed = saved["profiles"]["改名后"]
        self.assertEqual(renamed["protected_key"], "broken-primary")
        self.assertEqual(renamed["secondary"]["protected_key"], 123)
        self.assertNotIn("key_decrypt_failed", renamed)
        self.assertNotIn("key_decrypt_failed", renamed["secondary"])
        loaded = backend.load_settings()["profiles"]["改名后"]
        self.assertTrue(loaded["key_decrypt_failed"])
        self.assertEqual(loaded["protected_key"], "broken-primary")
        self.assertTrue(loaded["secondary"]["key_decrypt_failed"])
        self.assertEqual(loaded["secondary"]["protected_key"], 123)

    def test_rename_after_provider_switch_does_not_keep_old_ciphertext(self):
        profile = {
            "provider": "OpenAI", "remember": True, "protected_key": "broken-primary",
            "secondary": {"provider": "Ollama", "remember": True, "protected_key": 123},
        }
        (self.data / "config.json").write_text(
            json.dumps({"profiles": {"默认": profile}, "active_profile": "默认", "ui_language": "zh-CN"}),
            encoding="utf-8",
        )
        window = self.make_window()
        self.assertTrue(window.primary_fields.key_decrypt_failed)
        self.assertTrue(window.secondary_fields.key_decrypt_failed)
        ui.set_combo(window.primary_fields.provider, "DeepSeek")
        ui.set_combo(window.secondary_fields.provider, "DeepSeek")
        window.primary_fields.remember.setChecked(True)
        window.secondary_fields.remember.setChecked(True)
        with patch.object(ui.QInputDialog, "getText", return_value=("改名后", True)):
            window.rename_profile()
        saved = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        renamed = saved["profiles"]["改名后"]
        self.assertEqual(renamed["provider"], "DeepSeek")
        self.assertTrue(renamed["remember"])
        self.assertNotIn("protected_key", renamed)
        self.assertEqual(renamed["secondary"]["provider"], "DeepSeek")
        self.assertTrue(renamed["secondary"]["remember"])
        self.assertNotIn("protected_key", renamed["secondary"])

    def test_invalid_provider_does_not_attach_saved_key_to_default_provider(self):
        backend.save_settings({
            "profiles": {"默认": {
                "provider": "UnknownProvider", "remember": True,
                "api_key": "test-secret-unknown-primary",
                "secondary": {"provider": "UnknownSecondary", "remember": True,
                              "api_key": "test-secret-unknown-secondary"},
            }},
            "active_profile": "默认",
            "ui_language": "zh-CN",
        })
        window = self.make_window()
        primary, secondary = window.primary_fields, window.secondary_fields
        self.assertEqual(primary.provider.currentData(), engine.PROVIDERS[0])
        self.assertEqual(primary.key.text(), "")
        self.assertFalse(primary.remember.isChecked())
        self.assertFalse(primary.key_decrypt_failed)
        self.assertEqual(secondary.provider.currentData(), engine.LLM_PROVIDERS[0])
        self.assertEqual(secondary.key.text(), "")
        self.assertFalse(secondary.remember.isChecked())
        self.assertFalse(secondary.key_decrypt_failed)

    def test_new_ui_strings_have_english_translations(self):
        self.assertIn("复核每批条数", ui.HELP)
        self.assertTrue(all(ui.HELP["复核每批条数"]))
        self.assertNotEqual(ui.ENGLISH["复核每批条数"], "复核每批条数")
        self.assertNotEqual(ui.ENGLISH["扫描后项目状态无效。"], "扫描后项目状态无效。")


if __name__ == "__main__":
    unittest.main()
