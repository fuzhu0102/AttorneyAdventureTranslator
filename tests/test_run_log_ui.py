import os
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication
import ui


class RunLogUITests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_empty_error_and_copy(self):
        fake=SimpleNamespace(recent=Mock(return_value=''),directory=Mock())
        with patch.dict(sys.modules, {'run_log':fake}):
            dialog=ui.RunLogDialog(None)
            self.assertEqual(dialog.status.text(),'暂无可用日志。')
            self.assertFalse(dialog.copy_button.isEnabled())
            fake.recent.return_value='{"time":"2026-01-01T00:00:00+00:00","event":"scan_end","count":3}'
            dialog.reload()
            self.assertTrue(dialog.copy_button.isEnabled())
            clipboard=Mock()
            with patch.object(ui.QApplication,'clipboard',return_value=clipboard):
                dialog.copy_log()
            clipboard.setText.assert_called_once_with(dialog.content.toPlainText())
            self.assertIn('扫描结束',dialog.content.toPlainText())
            self.assertNotIn('{',dialog.content.toPlainText())
            fake.recent.side_effect=RuntimeError('private raw exception')
            dialog.reload()
            self.assertNotIn('private',dialog.status.text()+dialog.content.toPlainText())
            self.assertFalse(dialog.copy_button.isEnabled())
            dialog.close()

    def test_unavailable_folder_is_friendly(self):
        fake=SimpleNamespace(recent=lambda:'',directory=Mock(side_effect=OSError('secret')))
        with patch.dict(sys.modules, {'run_log':fake}):
            dialog=ui.RunLogDialog(None)
            dialog.open_folder()
            self.assertEqual(dialog.status.text(),'日志目录尚不可用。')
            dialog.close()

    def test_open_before_scan_and_compact_layout(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from PySide6.QtGui import QFontMetrics
        import backend
        with TemporaryDirectory() as temp, patch.object(backend, 'DATA', Path(temp)):
            window=ui.Window(auto_start=False)
            try:
                window.resize(790,510)
                window.show()
                self.app.processEvents()
                self.assertIsNone(window.project)
                self.assertTrue(window.run_log_button.isEnabled())
                self.assertGreaterEqual(window.run_log_button.width(),QFontMetrics(window.run_log_button.font()).horizontalAdvance(window.run_log_button.text())+12)
                window.change_language('en')
                self.app.processEvents()
                self.assertGreaterEqual(window.run_log_button.width(),QFontMetrics(window.run_log_button.font()).horizontalAdvance(window.run_log_button.text())+12)
                with patch.object(ui.RunLogDialog,'exec',return_value=0) as show:
                    window.run_log_button.click()
                    show.assert_called_once()
            finally:
                with patch.object(ui,'confirm',return_value=True):window.close()
                window.deleteLater()
                self.app.processEvents()
                ui.set_language(self.app, "zh-CN")
