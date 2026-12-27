import os
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import ui


class DeskMoreTests(unittest.TestCase):
    def test_batch_database_error_blocks_check_and_submit(self):
        project = SimpleNamespace(batch_pending=Mock(side_effect=sqlite3.OperationalError("unavailable")))
        window = SimpleNamespace(_worker=None, project_matches=lambda: True, project=project,
                                 collect_profile=Mock(), start_job=Mock())
        with patch.object(ui, "offer_error") as error:
            ui.Window.batch_translation(window, check=True)
            ui.Window.batch_translation(window, review=True)
        self.assertEqual(error.call_count, 2)
        window.collect_profile.assert_not_called()
        window.start_job.assert_not_called()

    def test_review_database_error_blocks_work(self):
        project = SimpleNamespace(batch_pending=Mock(side_effect=sqlite3.OperationalError("unavailable")))
        window = SimpleNamespace(_worker=None, project_matches=lambda: True, project=project,
                                 collect_profile=Mock(), start_job=Mock())
        with patch.object(ui, "offer_error") as error:
            ui.Window.review(window)
        error.assert_called_once()
        window.collect_profile.assert_not_called()
        window.start_job.assert_not_called()

    def test_retranslate_all_confirms_count_and_excludes_locked(self):
        window = SimpleNamespace(project_matches=lambda: True,
            project=SimpleNamespace(entries=[{"id": "a", "translation": "译"}, {"id": "b", "locked": True}, {"id": "c"}]),
            start_translation=Mock())
        with patch.object(ui, "confirm", return_value=True) as confirm:
            ui.Window.retranslate_all(window)
        self.assertIn("2", confirm.call_args.args[2])
        window.start_translation.assert_called_once_with(only_ids={"a", "c"})

    def test_batch_submission_requires_confirmation(self):
        project = SimpleNamespace(entries=[{"id": "a"}], batch_pending=lambda: False)
        window = SimpleNamespace(_worker=None, project_matches=lambda: True, project=project,
            collect_profile=lambda: {"provider": "OpenAI", "mode": "quick"},
            validate_services=lambda services: True, start_job=Mock())
        with patch.object(ui, "confirm", return_value=False) as confirm:
            ui.Window.batch_translation(window)
        self.assertIn("1", confirm.call_args.args[2])
        window.start_job.assert_not_called()

    def test_forget_requires_confirmation(self):
        project = SimpleNamespace(batch_pending=lambda: True, batch_forget=Mock())
        window = SimpleNamespace(_worker=None, project_matches=lambda: True, project=project, refresh=Mock())
        with patch.object(ui, "confirm", return_value=False) as confirm:
            ui.Window.forget_batch(window)
        self.assertIn("重复付费", confirm.call_args.args[2])
        project.batch_forget.assert_not_called()

    def test_batch_force_submits_all_only_after_confirmation(self):
        project = SimpleNamespace(entries=[{"id": "a", "translation": "译"}, {"id": "b", "locked": True}], batch_pending=lambda: False, batch_translate=Mock())
        window = SimpleNamespace(_worker=None, project_matches=lambda: True, project=project,
            collect_profile=lambda: {"provider": "OpenAI", "mode": "quick"}, validate_services=lambda x: True,
            progress_bar=Mock(), show_progress=Mock(), start_job=Mock(), translation_complete=Mock())
        with patch.object(ui, "confirm", return_value=True) as confirm:
            ui.Window.batch_translation(window, force=True)
        self.assertIn("1", confirm.call_args.args[2])
        work = window.start_job.call_args.args[1]
        work(SimpleNamespace(cancel=Mock(), progress=SimpleNamespace(emit=Mock())))
        self.assertTrue(project.batch_translate.call_args.args[1])
        self.assertEqual(project.batch_translate.call_args.args[0]["batch_action"], "submit")

    def test_existing_batch_checks_without_submission(self):
        project = SimpleNamespace(batch_pending=lambda: True, batch_translate=Mock())
        window = SimpleNamespace(_worker=None, project_matches=lambda: True, project=project,
            collect_profile=lambda: {"provider": "OpenAI", "mode": "quick"}, validate_services=lambda x: True,
            progress_bar=Mock(), show_progress=Mock(), start_job=Mock(), translation_complete=Mock())
        ui.Window.batch_translation(window)
        window.start_job.call_args.args[1](SimpleNamespace(cancel=Mock(), progress=SimpleNamespace(emit=Mock())))
        self.assertEqual(project.batch_translate.call_args.args[0]["batch_action"], "check")

    def test_batch_help_is_bilingual(self):
        self.assertIn("24 hours", ui.tr("提交 {count:,} 条未翻译且未锁定的文本进行 Batch 异步翻译？费用取决于服务商，处理可能需要 24 小时。暂停不会取消服务端任务；重新打开应用后可继续查收。", count=1) if False else ui.ENGLISH["提交 {count:,} 条未翻译且未锁定的文本进行 Batch 异步翻译？费用取决于服务商，处理可能需要 24 小时。暂停不会取消服务端任务；重新打开应用后可继续查收。"])

if __name__ == "__main__":
    unittest.main()


class DeskInteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import backend
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name)
        self.patch = patch.object(backend, "DATA", self.data)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.window = ui.Window(auto_start=False)
        self.addCleanup(self.cleanup_window)
        self.window.project_folder = str(self.data)
        self.window.project_target = "zh-CN"
        self.window.folder.setText(str(self.data))
        self.window.set_target("zh-CN")
        class Project:
            version = "1"
            entries = [{"id": "1", "source": "Hello", "translation": "", "locked": False}]
            installed = False
            unfinished_ids = set()
            review_remaining = 0
            pending = None
            review_calls = []
            translate_calls = []
            translate_configs = []
            def batch_pending(self):
                return self.pending is not None
            def batch_operation(self):
                return self.pending
            def batch_forget(self):
                self.pending = None
            def batch_translate(self, config, force, cancel, progress):
                self.translate_calls.append((config["batch_action"], force))
                self.translate_configs.append(dict(config))
                progress(0, 1, "正在提交异步批处理…")
                if config["batch_action"] == "submit":
                    self.pending = "translate"
                    return "批处理已提交，请稍后再次点击查收。"
                self.pending = None
                self.entries[0]["translation"] = "你好"
                return "批处理完成，已保存 1/1 条，其余留待补译。"
            def batch_review(self, config, cancel, progress):
                self.review_calls.append(config["batch_action"])
                if config["batch_action"] == "submit":
                    self.pending = "review"
                    return "复核批次已提交"
                self.pending = None
                return "复核建议已保存"
        self.project = Project()
        self.project.entries = [dict(entry) for entry in self.project.entries]
        self.project.review_calls = []
        self.project.translate_calls = []
        self.project.translate_configs = []
        self.window.project = self.project
        self.batch_enabled = True
        self.window.collect_profile = lambda: {"provider": "OpenAI", "mode": "quick", "batch_enabled": self.batch_enabled}
        self.window.validate_services = lambda services: True
        self.window.resize(790, 510)
        self.window.show()
        self.window.refresh(reload_memory=True)
        self.app.processEvents()

    def cleanup_window(self):
        with patch.object(ui, "confirm", return_value=True):
            self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        ui.set_language(self.app, "zh-CN")

    def wait(self):
        import time
        end = time.monotonic() + 5
        while self.window._worker is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.005)
        self.assertIsNone(self.window._worker)
        self.app.processEvents()

    def test_submit_check_and_forget_clicks(self):
        with patch.object(ui, "confirm", return_value=True):
            self.window.translate_button.click()
            self.wait()
            self.assertEqual(self.project.pending, "translate")
            self.assertFalse(self.window.translate_button.isEnabled())
            self.assertTrue(self.window.batch_forget_button.isVisible())
            self.assertNotEqual(self.window.progress_bar.maximum(), 0)
            self.batch_enabled = False
            self.window.refresh()
            self.assertTrue(self.window.batch_button.isEnabled())
            self.window.batch_button.click()
            self.wait()
            self.assertFalse(self.project.pending)
            self.assertEqual(self.project.entries[0]["translation"], "你好")
            self.assertIn("1/1", self.window.progress_message.text())
            self.batch_enabled = True
            self.window.retranslate_all_button.click()
            self.wait()
            self.assertEqual(self.project.pending, "translate")
            self.assertEqual(self.project.translate_calls, [("submit", False), ("check", False), ("submit", True)])
            self.window.batch_forget_button.click()
            self.assertFalse(self.project.pending)
            self.assertFalse(self.window.batch_forget_button.isVisible())
            self.assertTrue(self.window.retranslate_all_button.isEnabled())

    def test_review_controls_are_on_a_separate_card(self):
        def card(widget):
            while widget is not None and widget.objectName() != 'Card':
                widget = widget.parentWidget()
            return widget
        translation_card = card(self.window.translate_button)
        review_card = card(self.window.review_button)
        self.assertIsNotNone(translation_card)
        self.assertIsNotNone(review_card)
        self.assertIsNot(translation_card, review_card)
        self.assertIs(card(self.window.review_cancel_button), review_card)

    def test_batch_review_submit_then_check_without_changing_translation(self):
        self.project.entries[0]['translation'] = '旧译'
        self.window.refresh()
        with patch.object(ui, 'confirm', return_value=True):
            self.window.review_button.click()
            self.wait()
            self.assertEqual(self.project.pending, 'review')
            self.assertEqual(self.project.entries[0]['translation'], '旧译')
            self.assertFalse(self.window.translate_button.isEnabled())
            self.assertFalse(self.window.retranslate_all_button.isEnabled())
            self.assertFalse(self.window.review_button.isEnabled())
            self.batch_enabled = False
            self.window.refresh()
            self.assertTrue(self.window.batch_button.isEnabled())
            self.window.batch_button.click()
            self.wait()
        self.assertIsNone(self.project.pending)
        self.assertEqual(self.project.review_calls, ['submit', 'check'])
        self.assertEqual(self.project.entries[0]['translation'], '旧译')

    def test_batch_disabled_keeps_live_translation_and_review(self):
        self.batch_enabled = False
        self.project.translate = Mock(return_value='实时翻译完成')
        self.project.review = Mock(return_value='实时复核完成')
        with patch.object(ui, 'confirm', return_value=True):
            self.window.translate_button.click()
            self.wait()
            self.project.translate.assert_called_once()
            self.assertEqual(self.project.translate_calls, [])
            self.project.entries[0]['translation'] = '已有译文'
            self.window.refresh()
            self.window.review_button.click()
            self.wait()
        self.project.review.assert_called_once()
        self.assertEqual(self.project.review_calls, [])

    def test_selected_retranslation_submits_only_selected_unlocked_ids(self):
        self.project.entries = [
            {'id': '1', 'source': 'First', 'translation': '一', 'locked': False},
            {'id': '2', 'source': 'Second', 'translation': '二', 'locked': False},
            {'id': '3', 'source': 'Third', 'translation': '三', 'locked': True},
        ]
        self.window.selected_memory_entries = lambda: [self.project.entries[0], self.project.entries[2]]
        self.window.refresh()
        with patch.object(ui, 'confirm', return_value=True):
            self.window.retranslate_selected()
            self.wait()
            self.assertEqual(self.project.pending, 'translate')
            self.assertEqual(self.project.translate_configs[0].get('only_ids'), {'1'})
            self.assertTrue(self.project.translate_calls[0][1])
            self.window.batch_button.click()
            self.wait()
        self.assertEqual([x[0] for x in self.project.translate_calls], ['submit', 'check'])

    def test_small_window_button_text_fits_both_languages(self):
        from PySide6.QtGui import QFontMetrics
        for language in ("zh-CN", "en"):
            ui.set_language(self.app, language)
            with patch.object(ui, "confirm", return_value=True):
                self.window.close()
            self.window.deleteLater()
            self.app.processEvents()
            # Rebuild because changing language rebuilds visible controls.
            with patch.object(ui.backend, "load_settings", return_value={"ui_language": language}):
                self.window = ui.Window(auto_start=False)
            self.assertEqual(self.window.ui_language, language)
            self.window.resize(790, 510)
            self.window.show()
            self.app.processEvents()
            for control in (self.window.translate_button, self.window.retranslate_all_button,
                            self.window.batch_button, self.window.review_button, self.window.review_cancel_button,
                            self.window.review_suggestions_button):
                self.assertGreaterEqual(control.width(), QFontMetrics(control.font()).horizontalAdvance(control.text()) + 12,
                                        (language, control.text(), control.width()))
