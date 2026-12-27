import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
import backend
import glossary_file as gf
import engine
import ui

class GlossaryFileTests(unittest.TestCase):
    def test_csv_tsv_txt_bom_and_duplicates(self):
        self.assertEqual(gf.parse('\ufeffSource,Translation\n"First, term","译,文"\nfirst,一\n'.encode(),'.csv'), [('First, term','译,文'),('first','一')])
        self.assertEqual(gf.parse('原文\t译文\nChecking\t支票账户\n'.encode(),'.tsv'), [('Checking','支票账户')])
        self.assertEqual(gf.parse('a = 一\na = 一\n\nb = 二'.encode(),'.txt'), [('a','一'),('b','二')])

    def test_failures_and_atomic_merge(self):
        for data, ext, code, line in [(b'a,b,c', '.csv','invalid_row',1), (b'a=x\na=y', '.txt','conflict',2), (b'\xff','.txt','encoding',None), (b'a=x\nwrong','.txt','invalid_row',2)]:
            with self.subTest(code=code), self.assertRaises(gf.GlossaryError) as caught: gf.parse(data,ext)
            self.assertEqual((caught.exception.code,caught.exception.line),(code,line))
        with self.assertRaises(gf.GlossaryError) as caught: gf.merge('a = 一',gf.parse(b'\nSource,Translation\nA,two','.csv'))
        self.assertEqual((caught.exception.code,caught.exception.line),('existing_conflict',3))
        self.assertEqual(gf.merge('notes\na = 一',gf.parse('a=一\nb=二'.encode(),'.txt')), 'notes\na = 一\nb = 二')
        with self.assertRaises(gf.GlossaryError): gf.merge('x' * gf.MAX_CHARS,[('a','b')])

    def test_batch_filter_longest_and_handwritten_fallback(self):
        terms='cause = 原因\nprobable cause = 合理根据\nCourt = 法院\n原告 = Plaintiff'
        self.assertEqual(gf.filter_for_sources(terms,['PROBABLE CAUSE','The Court','原告']), 'probable cause = 合理根据\nCourt = 法院\n原告 = Plaintiff')
        self.assertEqual(gf.filter_for_sources(terms,['because']), '')
        for raw in ('Instructions: preserve names\ncause = 原因', 'cause = 原因\nCAUSE = 理由'):
            self.assertEqual(gf.filter_for_sources(raw,['cause']),raw)
        entry={'id':'a','source':'probable cause'}
        rendered=engine._llm_text([entry],{'glossary':terms},'zh-CN','quick')
        self.assertIn('probable cause = 合理根据',rendered)
        self.assertNotIn('Court = 法院',rendered)
        custom=engine._llm_text([entry],{'glossary':terms,'prompt':'{glossary}\n{text}'},'zh-CN','quick')
        self.assertIn(terms,custom)
        no_matches=engine._llm_text([{'id':'b','source':'hello'}],{'glossary':terms},'zh-CN','quick')
        self.assertNotIn('Court = 法院',no_matches)

    def test_match_longest_boundaries_and_unicode(self):
        hits=gf.match('probable cause causes 原文', [('cause','原因'),('probable cause','理由'),('原文','译文')])
        self.assertEqual([x[2] for x in hits],['probable cause','原文'])
        self.assertEqual(gf.match('CAUSE', [('cause','原因')])[0][2], 'cause')

    def test_translation_with_equals_stays_structured(self):
        line='FTA = 未出庭 (FTA = Failure to Appear)'
        terms=line+'\nCourt = 法院'
        self.assertEqual(gf.filter_for_sources(terms,['FTA matter']), line)
        rendered=engine._llm_text([{'id':'a','source':'FTA matter'}],{'glossary':terms},'zh-CN','quick')
        self.assertIn(line, rendered)
        self.assertNotIn('Court = 法院', rendered)
        self.assertEqual(gf.merge(line, gf.parse('Court=法院'.encode(),'.txt')),
                         line+'\nCourt = 法院')

    def test_pair_rejects_unicode_line_separators(self):
        for separator in ('\u2028', '\u2029', '\x85', '\x0b', '\x0c'):
            for data in (f'a,"译{separator}文"\n'.encode(), f'"原{separator}文",译\n'.encode()):
                with self.subTest(separator=separator, data=data), self.assertRaises(gf.GlossaryError) as caught:
                    gf.parse(data, '.csv')
                self.assertEqual(caught.exception.code, 'invalid_row')

class GlossaryImportUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication(['glossary-test'])
    def test_import_edits_only_draft_and_cancel_error_is_atomic(self):
        with TemporaryDirectory() as temp, patch.object(backend,'DATA',Path(temp)):
            path=Path(temp)/'terms.csv';path.write_text('Source,Translation\nCase,案件\n',encoding='utf8')
            w=ui.Window(auto_start=False)
            try:
                w.glossary.setPlainText('Old = 旧')
                with patch.object(ui.QFileDialog,'getOpenFileName',return_value=(str(path),'')):
                    w.import_glossary()
                self.assertEqual(w.glossary.toPlainText(),'Old = 旧\nCase = 案件')
                self.assertTrue(w.has_unsaved_prompt_profiles())
                self.assertFalse((Path(temp)/'config.json').exists())
                path.write_text('Case,别名',encoding='utf8')
                with patch.object(ui.QFileDialog,'getOpenFileName',return_value=(str(path),'')), patch.object(ui,'offer_error') as error:
                    w.import_glossary()
                self.assertTrue(error.called)
                self.assertEqual(w.glossary.toPlainText(),'Old = 旧\nCase = 案件')
                w.change_language('en')
                self.assertEqual(w.import_glossary_button.text(),'Import glossary')
            finally: w.deleteLater()

if __name__ == '__main__': unittest.main()
