import os, unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QDialog, QTableWidget, QPushButton, QLabel
from types import SimpleNamespace
from unittest.mock import Mock
import ui

class SharedPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_rows_and_conservative_default(self):
        preview = dict(fill_count=1, update_count=1, conflict_count=0, locked_count=0, examples=[dict(kind="update",source="Source",old="Old",new="New",inferred=True)])
        dialog = ui.SharedImportPreview(None, preview)
        table = dialog.findChild(QTableWidget)
        self.assertEqual(table.rowCount(), 1)
        self.assertEqual(table.item(0,2).text(), "Old")
        self.assertEqual(table.item(0,3).text(), "New")
        self.assertIn("无导入记录", table.item(0,4).text())
        self.assertFalse(dialog.update_existing)
        dialog._accept_update()
        self.assertTrue(dialog.update_existing)
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)

    def test_update_disabled_and_update_rows_first(self):
        preview = dict(fill_count=1, update_count=0, conflict_count=1, locked_count=0, examples=[dict(kind="fill",source="A",old="",new="A"),dict(kind="update",source="B",old="old",new="new")])
        dialog = ui.SharedImportPreview(None, preview)
        buttons = {x.text(): x for x in dialog.findChildren(QPushButton)}
        self.assertFalse(buttons['确认更新并填空'].isEnabled())
        self.assertTrue(buttons['仅填空'].isDefault())
        table = dialog.findChild(QTableWidget)
        self.assertEqual(table.item(0,1).text(), 'B')
        self.assertEqual(table.item(0,3).toolTip(), 'new')

    def test_version_mismatch_disables_update_and_shows_metadata(self):
        preview = dict(fill_count=1, update_count=2, conflict_count=0, locked_count=0, examples=[], game_version='0.7.3', release_date='2026-12-27', revision='zh-CN-r2', version_mismatch=True)
        dialog = ui.SharedImportPreview(None, preview, '0.7.4')
        text = ' '.join(x.text() for x in dialog.findChildren(QLabel))
        for value in ('0.7.3', '2026-12-27', 'zh-CN-r2', '0.7.4', '只能填补'):
            self.assertIn(value, text)
        buttons = {x.text(): x for x in dialog.findChildren(QPushButton)}
        self.assertFalse(buttons['确认更新并填空'].isEnabled())
        self.assertTrue(buttons['仅填空'].isEnabled())
        dialog._accept_update()
        self.assertFalse(dialog.update_existing)
        self.assertNotEqual(dialog.result(), QDialog.DialogCode.Accepted)

    def test_finished_callback_can_start_next_job(self):
        calls=[]
        worker=SimpleNamespace(result='preview',error=None,cancel=SimpleNamespace(is_set=lambda:False),deleteLater=lambda:None)
        obj=SimpleNamespace(_worker=worker,_job_name='导入译文库',_report_error=True,_eta_timer=SimpleNamespace(stop=lambda:None),eta_display=SimpleNamespace(hide=lambda:None),progress_bar=SimpleNamespace(maximum=lambda:100),refresh=lambda **kw:None,_close_after_job=False,_confirming_close=False)
        def done(result):
            self.assertIsNone(obj._worker)
            obj._worker='second job';calls.append(result)
        obj._on_success=done
        obj.report_job_result=lambda name,callback,report,result,error,cancelled:callback(result)
        ui.Window.job_finished(obj)
        self.assertEqual(obj._worker,'second job')
        self.assertEqual(calls,['preview'])

if __name__ == "__main__": unittest.main()
