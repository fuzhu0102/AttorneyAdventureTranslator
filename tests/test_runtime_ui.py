import json
import os
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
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
        self.assertIn("%APPDATA%", ui.HELP["清空记录…"][1])
        self.assertIn("translation-memory/translations.db", ui.HELP["清空记录…"][1])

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

    def test_leaving_project_clears_runtime_limit_notice(self):
        self.window.runtime_read_complete((self.rows, True))
        self.assertFalse(self.window.runtime_limit_notice.isHidden())
        self.window.set_target("ja")
        self.assertFalse(self.window.project_matches())
        self.assertFalse(self.window._runtime_near_limit)
        self.assertTrue(self.window.runtime_limit_notice.isHidden())

    def test_database_error_progress_retranslates_after_language_switch(self):
        self.window._record_database_error("无法打开译文库：database is locked")
        self.assertIn("无法打开译文库：database is locked", self.window.progress_message.text())
        self.window.change_language("en")
        self.assertIn("Could not open the translation memory: database is locked",
                      self.window.progress_message.text())
        self.assertNotIn("无法打开译文库", self.window.progress_message.text())

    def test_refresh_queries_batch_pending_once_and_reuses_it(self):
        pending = Mock(return_value=True)
        self.project.batch_pending = pending
        self.window.refresh()
        self.assertEqual(pending.call_count, 1)
        self.assertFalse(self.window.translate_button.isEnabled())
        self.assertFalse(self.window.retranslate_button.isEnabled())

    def test_save_button_explicitly_saves_all_profiles(self):
        self.assertEqual(self.window.runtime_save_button.text(), "保存设置和模型方案")
        self.window.runtime_collect.setChecked(True)
        with patch.object(backend, "save_settings", wraps=backend.save_settings) as save:
            self.window.runtime_save_button.click()
            save.assert_called_once()

    def test_change_language_preserves_runtime_table_and_saves_language_only(self):
        backend.save_settings({
            "ui_language": "zh-CN",
            "profiles": {"默认": {"provider": "Ollama", "model": "saved-model"}},
            "active_profile": "默认",
            "prompt_profiles": {"默认": {"prompt": "saved-prompt", "review_prompt": "saved-review", "glossary": "a=b"}},
            "active_prompt_profile": "默认",
        })
        self.window.primary_fields.model.setText("draft-model")
        self.window.prompt.setPlainText("draft-prompt")
        self.window.runtime_loaded(self.rows + [dict(
            id="two", source="More", kind="text", count=8, samples=[], context="", status="new",
        )])
        self.window.runtime_search.setText("Hello")
        ui.set_combo(self.window.runtime_filter, "suspect")
        self.window.runtime_table.selectRow(0)
        self.assertEqual([item["id"] for item in self.window.selected_runtime()], ["one"])

        self.window.change_language("en")

        self.assertEqual(self.window.ui_language, "en")
        self.assertEqual(self.window.runtime_table.rowCount(), 1)
        self.assertEqual(self.window.runtime_table.item(0, 3).text(), "Hello")
        self.assertEqual(self.window.runtime_search.text(), "Hello")
        self.assertEqual(self.window.runtime_filter.currentData(), "suspect")
        self.assertEqual([item["id"] for item in self.window.selected_runtime()], ["one"])
        self.assertIn("screen", self.window.runtime_detail.toPlainText())
        self.assertEqual(self.window.primary_fields.model.text(), "draft-model")
        self.assertEqual(self.window.prompt.toPlainText(), "draft-prompt")
        disk = backend.load_settings()
        self.assertEqual(disk["ui_language"], "en")
        self.assertEqual(disk["profiles"]["默认"]["model"], "saved-model")
        self.assertEqual(disk["prompt_profiles"]["默认"]["prompt"], "saved-prompt")

    def test_change_language_ignores_language_save_failure(self):
        self.window.runtime_loaded(self.rows)
        with patch.object(backend, "save_ui_language", side_effect=OSError("disk full")):
            self.window.change_language("en")
        self.assertEqual(self.window.ui_language, "en")
        self.assertEqual(self.window.nav_buttons[0].text(), "Workspace")
        self.assertEqual(self.window.runtime_table.rowCount(), 1)

    def test_clear_records_button_clears_database_and_table(self):
        root = Path(self.temp.name)
        folder = root / "game"
        archive = folder / "resources" / "app.asar"
        archive.parent.mkdir(parents=True)
        archive.write_bytes(b"original")
        scan = lambda _: SimpleNamespace(
            fingerprint=backend._sha(archive), version="1", entries=[], _candidates={},
        )
        with patch.object(backend, "game", SimpleNamespace(scan=scan)), \
                patch.dict(os.environ, {"APPDATA": str(root)}):
            project = backend.Project(str(folder), "zh-CN")
            log = root / "attorney-adventure" / "AttorneyAdventureTranslator" / f"{project.scan.fingerprint}-zh-CN.jsonl"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(json.dumps({"id": "one", "text": "Hello runtime.", "kind": "text"}) + "\n", encoding="utf-8")
            rows = project.runtime_items(refresh=True)
            self.assertEqual(len(rows), 1)
            added = project.runtime_add([rows[0]["id"]])
            self.assertEqual(len(added), 1)
            entry_id = next(iter(added))
            with project._database() as db:
                db.execute("INSERT INTO pending VALUES (?,?,?)", (*project._review_key, entry_id))
            project.unfinished_ids.add(entry_id)
            self.window.folder.setText(str(folder))
            self.window.set_target("zh-CN")
            self.window.scanned(project, str(folder), "zh-CN")
            self.assertEqual(self.window.runtime_table.rowCount(), 1)
            self.assertEqual(self.window.memory_model.rowCount(), 1)
            self.window.runtime_table.selectRow(0)
            self.assertTrue(self.window.runtime_detail.toPlainText())
            self.assertTrue(self.window.runtime_clear_button.isEnabled())
            with patch.object(ui, "confirm", return_value=True):
                self.window.runtime_clear_button.click()
            self.assertEqual(self.window.runtime_table.rowCount(), 0)
            self.assertEqual(self.window._runtime_rows, [])
            self.assertEqual(self.window.runtime_detail.toPlainText(), "")
            self.assertIn("0", self.window.runtime_summary.text())
            self.assertEqual(self.window.memory_model.rowCount(), 0)
            self.assertFalse(self.window.runtime_clear_button.isEnabled())
            self.assertEqual(project.entries, [])
            self.assertEqual(project.by_id, {})
            self.assertFalse(project.unfinished_ids)
            self.assertEqual(project.runtime_items(), [])
            with project._database() as db:
                for table in ("runtime_events", "runtime_review", "runtime_seen", "runtime_analysis_revision"):
                    count = db.execute(
                        f"SELECT count(*) FROM {table} WHERE lang=? AND version=?",
                        project._review_key,
                    ).fetchone()[0]
                    self.assertEqual(count, 0)
                pending = db.execute(
                    "SELECT count(*) FROM pending WHERE lang=? AND version=?",
                    project._review_key,
                ).fetchone()[0]
                self.assertEqual(pending, 0)

    def test_clear_records_hides_translated_runtime_metadata_after_rescan(self):
        root = Path(self.temp.name)
        folder = root / "game"
        archive = folder / "resources" / "app.asar"
        archive.parent.mkdir(parents=True)
        archive.write_bytes(b"original")
        scan = lambda _: SimpleNamespace(
            fingerprint=backend._sha(archive), version="1", entries=[], _candidates={},
        )
        with patch.object(backend, "game", SimpleNamespace(scan=scan)), \
                patch.dict(os.environ, {"APPDATA": str(root)}):
            project = backend.Project(str(folder), "zh-CN")
            log = root / "attorney-adventure" / "AttorneyAdventureTranslator" / f"{project.scan.fingerprint}-zh-CN.jsonl"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text("".join(
                json.dumps({"id": str(n), "text": f"The court scheduled {n} hearings today."}) + "\n"
                for n in (1, 2, 3)
            ), encoding="utf-8")
            rows = project.runtime_items(refresh=True)
            row = next(item for item in rows if item["kind"] == "template")
            entry_id = next(iter(project.runtime_add([row["id"]])))
            project.edit(entry_id, "法院今天安排了{0}场听证。", False)
            self.window.folder.setText(str(folder))
            self.window.set_target("zh-CN")
            self.window.scanned(project, str(folder), "zh-CN")
            self.assertEqual(self.window.runtime_table.rowCount(), 1)
            with patch.object(ui, "confirm", return_value=True):
                self.window.runtime_clear_button.click()
            self.assertEqual(self.window.runtime_table.rowCount(), 0)
            self.assertEqual(self.window._runtime_rows, [])
            reopened = backend.Project(str(folder), "zh-CN")
            self.window.scanned(reopened, str(folder), "zh-CN")
            self.assertEqual(self.window.runtime_table.rowCount(), 0)
            self.assertEqual(self.window._runtime_rows, [])
            self.assertEqual(reopened.runtime_items(), [])

    def test_clear_records_is_blocked_by_pending_or_unknown_batch_state(self):
        self.window.runtime_table.selectRow(0)
        self.project.runtime_clear = Mock()
        self.project.batch_pending = lambda: True
        self.window.refresh()
        self.assertFalse(self.window.runtime_clear_button.isEnabled())
        with patch.object(ui, "confirm") as confirm, patch.object(ui, "offer_error") as error:
            self.window.clear_runtime()
        confirm.assert_not_called()
        self.project.runtime_clear.assert_not_called()
        error.assert_called_once()

        self.project.batch_pending = Mock(side_effect=sqlite3.OperationalError("database is locked"))
        self.window.refresh()
        self.assertFalse(self.window.runtime_clear_button.isEnabled())
        with patch.object(ui, "confirm") as confirm, patch.object(ui, "offer_error") as error:
            self.window.clear_runtime()
        confirm.assert_not_called()
        self.project.runtime_clear.assert_not_called()
        error.assert_called_once()

    def test_sqlite_errors_are_handled_for_ignore_and_forget(self):
        self.window.runtime_table.selectRow(0)
        self.project.runtime_ignore = Mock(side_effect=sqlite3.OperationalError("database is locked"))
        with patch.object(ui, "offer_error") as error:
            self.window.ignore_runtime(True)
        error.assert_called_once()
        self.project.batch_pending = lambda: True
        self.project.batch_forget = Mock(side_effect=sqlite3.OperationalError("database is locked"))
        with patch.object(ui, "confirm", return_value=True), patch.object(ui, "offer_error") as error:
            self.window.forget_batch()
        error.assert_called_once()
        self.project.batch_forget.assert_called_once()

    def test_sqlite_errors_are_handled_for_add_and_clear(self):
        self.window.runtime_table.selectRow(0)
        self.project.runtime_add = Mock(side_effect=ValueError("bad database"))
        self.project.runtime_clear = Mock(side_effect=OSError("disk error"))
        with patch.object(ui, "confirm", return_value=True), patch.object(ui, "offer_error") as error:
            self.window.add_runtime()
        error.assert_called_once()
        with patch.object(ui, "confirm", return_value=True), patch.object(ui, "offer_error") as error:
            self.window.clear_runtime()
        error.assert_called_once()

    def test_refresh_degrades_when_batch_pending_raises_sqlite_error(self):
        self.project.batch_pending = Mock(side_effect=sqlite3.OperationalError("database is locked"))
        with patch.object(ui, "offer_error") as error:
            self.window.refresh()
        error.assert_not_called()
        self.assertIn("database is locked", self.window._database_error)
        self.assertIn("database is locked", self.window.progress_message.text())
        self.assertTrue(self.window.runtime_collect.isEnabled())
        self.assertTrue(self.window.runtime_save_button.isEnabled())
        self.assertTrue(self.window.runtime_read.isEnabled())
        self.assertFalse(self.window.translate_button.isEnabled())
        self.assertFalse(self.window.retranslate_all_button.isEnabled())
        self.assertFalse(self.window.batch_button.isEnabled())
        self.assertFalse(self.window.batch_force_button.isEnabled())
        self.assertFalse(self.window.resume_button.isEnabled())

    def test_scanned_and_translation_complete_degrade_on_runtime_db_error(self):
        project = SimpleNamespace(
            entries=[], version="1", installed=False, unfinished_ids=set(), review_remaining=0,
            runtime_items=Mock(side_effect=sqlite3.OperationalError("database is locked")),
            batch_pending=lambda: False,
        )
        self.window.scanned(project, self.window.game_folder(), self.window.target_tag())
        self.assertEqual(self.window._runtime_rows, [])
        self.assertEqual(self.window.runtime_table.rowCount(), 0)
        self.assertIn("database is locked", self.window._database_error)
        self.assertIn("已载入", self.window.progress_message.text())
        self.assertIn("database is locked", self.window.progress_message.text())
        self.window._database_error = ""
        self.window.translation_complete("done", False)
        self.assertIn("database is locked", self.window._database_error)
        self.assertIn("done", self.window.progress_message.text())
        self.assertIn("database is locked", self.window.progress_message.text())

    def test_busy_disables_runtime_collect_and_save(self):
        self.window._worker = SimpleNamespace(cancel=Event())
        try:
            self.window.refresh()
            self.assertFalse(self.window.runtime_collect.isEnabled())
            self.assertFalse(self.window.runtime_save_button.isEnabled())
        finally:
            self.window._worker = None
        self.window.refresh()
        self.assertTrue(self.window.runtime_collect.isEnabled())
        self.assertTrue(self.window.runtime_save_button.isEnabled())

    def test_changing_directory_or_target_language_clears_old_runtime_rows(self):
        self.assertEqual(self.window.runtime_table.rowCount(), 1)
        self.window.set_target("ja")
        self.assertFalse(self.window.project_matches())
        self.assertEqual(self.window._runtime_rows, [])
        self.assertEqual(self.window.runtime_table.rowCount(), 0)
        self.window.set_target("zh-CN")
        self.window.runtime_loaded(self.rows)
        self.assertEqual(self.window.runtime_table.rowCount(), 1)
        self.window.folder.setText(str(Path(self.temp.name) / "other"))
        self.assertEqual(self.window._runtime_rows, [])
        self.assertEqual(self.window.runtime_table.rowCount(), 0)

    def test_runtime_controls_have_accessible_names(self):
        self.assertEqual(self.window.runtime_table.accessibleName(), "漏译记录")
        self.assertEqual(self.window.runtime_search.accessibleName(), "搜索原文、样本或上下文")
        self.assertEqual(self.window.runtime_filter.accessibleName(), "分类")
        self.assertEqual(self.window.runtime_detail.accessibleName(), "记录详情")
