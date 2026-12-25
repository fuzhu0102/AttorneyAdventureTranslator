import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
import backend
import ui


class RuntimeUITests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.enterContext(patch.object(backend, "DATA", Path(self.temp.name)))
        self.window = ui.Window(auto_start=False)
        self.addCleanup(self.cleanup_window)
        self.window.project_folder = self.temp.name
        self.window.project_target = "zh-CN"
        self.window.folder.setText(self.temp.name)
        self.window.set_target("zh-CN")
        self.rows = [dict(id="one", source="Hello", kind="suspect", count=5, samples=["Hello world"], context="screen", status="new", entry_id="one")]
        self.project = SimpleNamespace(entries=[dict(id="one", source="Hello", translation="", locked=False)],
            version="1", installed=False, unfinished_ids=set(), review_remaining=0,
            batch_pending=lambda: False, runtime_items=lambda **kw: self.rows,
            runtime_add=Mock(return_value={"one"}), runtime_ignore=Mock())
        self.window.project = self.project
        self.window.runtime_loaded(self.rows)

    def cleanup_window(self):
        with patch.object(ui, "confirm", return_value=True):
            self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        ui.set_language(self.app, "zh-CN")

    def test_default_and_manual_save(self):
        self.assertFalse(self.window.runtime_collect.isChecked())
        self.window.runtime_collect.setChecked(True)
        self.assertTrue(self.window.save_settings())
        self.assertTrue(backend.load_settings()["collect_runtime"])

    def test_suspect_confirmation_then_separate_translation_confirmation(self):
        self.window.runtime_table.selectRow(0)
        self.window.start_translation = Mock()
        with patch.object(ui, "confirm", side_effect=[True, True]) as confirm:
            self.window.add_runtime()
        self.assertEqual(confirm.call_count, 2)
        self.project.runtime_add.assert_called_once_with({"one"})
        self.window.start_translation.assert_called_once_with(only_ids={"one"}, runtime_incremental=True)

    def test_declined_suspect_and_existing_translation(self):
        self.window.runtime_table.selectRow(0)
        with patch.object(ui, "confirm", return_value=False):
            self.window.add_runtime()
        self.project.runtime_add.assert_not_called()
        self.project.entries[0]["translation"] = "已有"
        self.window.start_translation = Mock()
        with patch.object(ui, "confirm", return_value=True):
            self.window.add_runtime()
        self.window.start_translation.assert_not_called()

    def test_batch_blocks_paid_translation(self):
        self.window.runtime_table.selectRow(0)
        self.project.batch_pending = lambda: True
        self.window.start_translation = Mock()
        with patch.object(ui, "confirm", return_value=True), patch.object(ui, "offer_error") as error:
            self.window.add_runtime()
        error.assert_called_once()
        self.window.start_translation.assert_not_called()

    def test_english_help_and_count_sort(self):
        self.window.runtime_loaded(self.rows + [dict(id="two", source="More", kind="text", count=8, samples=[], context="", status="new")])
        self.assertEqual(self.window.runtime_table.item(0, 3).text(), "More")
        self.assertIn("%APPDATA%", ui.HELP["在游戏中收集漏译（默认关闭）"][1])

    def test_pending_can_translate_without_adding_again(self):
        self.rows[0]["status"] = "pending"
        self.window.runtime_loaded(self.rows)
        self.window.runtime_table.selectRow(0)
        self.window.start_translation = Mock()
        with patch.object(ui, "confirm", return_value=True) as confirm:
            self.window.add_runtime()
        self.project.runtime_add.assert_not_called()
        self.assertEqual(confirm.call_count, 1)
        self.window.start_translation.assert_called_once_with(only_ids={"one"}, runtime_incremental=True)

    def test_filter_clears_selection_and_details(self):
        self.window.runtime_table.selectRow(0)
        self.assertTrue(self.window.runtime_detail.toPlainText())
        self.window.runtime_search.setText("not present")
        self.assertFalse(self.window.selected_runtime())
        self.assertFalse(self.window.runtime_detail.toPlainText())

    def test_ignore_excludes_pending(self):
        self.rows[0]["status"] = "pending"
        self.window.runtime_loaded(self.rows)
        self.window.runtime_table.selectRow(0)
        self.assertFalse(self.window.runtime_ignore_button.isEnabled())
        self.window.ignore_runtime(True)
        self.project.runtime_ignore.assert_not_called()

    def test_failed_match_shows_existing_translation(self):
        self.rows[0]["kind"] = "failed"
        self.project.by_id = {"one": {"translation": "现有译文"}}
        self.window.runtime_loaded(self.rows)
        self.window.runtime_table.selectRow(0)
        self.assertIn("现有译文", self.window.runtime_detail.toPlainText())

    def test_collect_unsaved_save_reopen_and_language(self):
        self.assertEqual(self.window.runtime_save_status.property("state"), "saved")
        with patch.object(backend, "save_settings", wraps=backend.save_settings) as save:
            self.window.runtime_collect.setChecked(True)
            self.assertEqual(self.window.runtime_save_status.property("state"), "dirty")
            self.assertTrue(self.window.has_unsaved_profiles() or self.window._runtime_collect != bool(self.window.settings.get("collect_runtime", False)))
            self.window.change_language("en")
            self.assertTrue(self.window.runtime_collect.isChecked())
            self.assertEqual(self.window.runtime_save_status.property("state"), "dirty")
            self.window.load_profile()
            self.assertTrue(self.window.runtime_collect.isChecked())
            save.assert_not_called()
            self.assertTrue(self.window.save_settings())
            self.assertEqual(self.window.runtime_save_status.property("state"), "saved")
            save.assert_called_once()
        reopened = ui.Window(auto_start=False)
        try:
            self.assertTrue(reopened.runtime_collect.isChecked())
            self.assertEqual(reopened.runtime_save_status.property("state"), "saved")
        finally:
            with patch.object(ui, "confirm", return_value=True):
                reopened.close()
            reopened.deleteLater()

    def test_limit_notice_only_after_read(self):
        self.assertTrue(self.window.runtime_limit_notice.isHidden())
        self.window.runtime_read_complete((self.rows, True))
        self.assertFalse(self.window.runtime_limit_notice.isHidden())
        self.window.runtime_read_complete((self.rows, False))
        self.assertTrue(self.window.runtime_limit_notice.isHidden())

    def test_save_button_explicitly_saves_all_profiles(self):
        self.assertEqual(self.window.runtime_save_button.text(), "保存设置和模型方案")
        self.window.runtime_collect.setChecked(True)
        with patch.object(backend, "save_settings", wraps=backend.save_settings) as save:
            self.window.runtime_save_button.click()
            save.assert_called_once()
