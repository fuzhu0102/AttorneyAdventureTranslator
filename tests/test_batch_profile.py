import os,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication
import backend,ui

class BatchProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_defaults_eligibility_and_address_retention(self):
        self.assertFalse(ui.normalize_profile({})['batch_enabled'])
        self.assertEqual(ui.normalize_profile({})['batch_base_url'],'')
        with tempfile.TemporaryDirectory() as d, patch.object(backend,'DATA',Path(d)):
            window=ui.Window(auto_start=False)
            try:
                ui.set_combo(window.primary_fields.provider,'Custom')
                ui.set_combo(window.mode,'quick')
                window.batch_enabled.setChecked(True)
                window.batch_base_url.setText('https://example.invalid/v1')
                self.assertTrue(window.collect_profile()['batch_enabled'])
                self.assertTrue(window.batch_base_url.isEnabled())
                ui.set_combo(window.primary_fields.provider,'OpenAI')
                self.assertFalse(window.batch_base_url.isEnabled())
                self.assertTrue(window.batch_address_row.isHidden())
                self.assertIn('官方地址', window.batch_settings_note.text())
                self.assertEqual(window.batch_base_url.text(),'https://example.invalid/v1')
                ui.set_combo(window.primary_fields.provider,'Custom')
                self.assertFalse(window.batch_address_row.isHidden())
                self.assertEqual(window.collect_profile()['batch_base_url'],'https://example.invalid/v1')
                ui.set_combo(window.mode,'hybrid')
                self.assertFalse(window.batch_enabled.isEnabled())
                self.assertIn('仅支持', window.batch_settings_note.text())
                self.assertFalse(window.collect_profile()['batch_enabled'])
            finally:
                with patch.object(ui,'confirm',return_value=True):window.close()
                window.deleteLater()

    def test_manual_save_survives_restart(self):
        with tempfile.TemporaryDirectory() as d, patch.object(backend, 'DATA', Path(d)):
            first = ui.Window(auto_start=False)
            ui.set_combo(first.primary_fields.provider, 'Custom')
            ui.set_combo(first.mode, 'quick')
            first.batch_enabled.setChecked(True)
            first.batch_base_url.setText('https://example.invalid/v1')
            self.assertTrue(first.save_settings())
            with patch.object(ui, 'confirm', return_value=True): first.close()
            second = ui.Window(auto_start=False)
            try:
                self.assertTrue(second.batch_enabled.isChecked())
                self.assertEqual(second.batch_base_url.text(), 'https://example.invalid/v1')
            finally:
                with patch.object(ui, 'confirm', return_value=True): second.close()

    def test_unsaved_changes_do_not_persist(self):
        with tempfile.TemporaryDirectory() as d, patch.object(backend, 'DATA', Path(d)):
            first = ui.Window(auto_start=False)
            ui.set_combo(first.primary_fields.provider, 'Custom')
            first.batch_enabled.setChecked(True)
            first.batch_base_url.setText('https://unsaved.invalid/v1')
            with patch.object(ui, 'confirm', return_value=True): first.close()
            second = ui.Window(auto_start=False)
            try:
                self.assertFalse(second.batch_enabled.isChecked())
                self.assertEqual(second.batch_base_url.text(), '')
            finally:
                with patch.object(ui, 'confirm', return_value=True): second.close()

if __name__=='__main__':unittest.main()
