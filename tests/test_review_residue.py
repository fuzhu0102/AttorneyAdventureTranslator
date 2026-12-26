import unittest
import engine,review_residue

class ResidueTests(unittest.TestCase):
    def test_neighbor_month_is_evidence_only_for_an_unsupported_date(self):
        window = {'before': [{'source': 'Discharge summary (November 2024)'}]}
        current = '2024年11月出院。'
        self.assertTrue(review_residue.borrowed_date('Discharged in December 2024.', current, window))
        for source in ('Discharged in November 2024.', 'Date 2024-11-19', 'Date 11/2024'):
            self.assertFalse(review_residue.borrowed_date(source, current, window))
        self.assertFalse(review_residue.borrowed_date('Discharged.', current, None))

    def test_singular_they_is_scoped_to_a_known_person(self):
        entry = dict(id='x', source='They are in holding until it is heard.', translation='他们仍被羁押。',
                     context='Career • first appearance notice', key='renderer/career/report display')
        self.assertIn('修正复数指代', engine._llm_text([entry], {}, 'zh-CN', 'suggestions'))
        entry['context'] = 'Ordinary report'
        self.assertNotIn('修正复数指代', engine._llm_text([entry], {}, 'zh-CN', 'suggestions'))

    def test_prose_and_notes(self):
        self.assertEqual(review_residue.candidates('The person called.', '这位 complainant 打了电话。'), ['complainant'])
        self.assertEqual(review_residue.candidates('The person called.', '「complainant」意为投诉人。'), ['「complainant」意为'])
        self.assertLessEqual(len(review_residue.candidates('text','甲 alpha 乙 beta 丙 gamma 丁 delta 戊')),3)
    def test_exclusions(self):
        for text in ['适用 probable cause（合理根据）。','前往 kestrel 街1140号。','名为“customer”的电子表格。','例如“三级 assault、拒捕”。','访问 https://example.com/test 网址。']:
            self.assertEqual(review_residue.candidates('Visit Kestrel Street',text),[],text)
    def test_actual_request_and_boundaries(self):
        entry={'id':'x','source':'The person called.','translation':'这位 complainant 打了电话。'}
        default=engine._llm_text([entry],{},'zh-CN','suggestions')
        self.assertIn('核对残留的普通英文或译者附注',default)
        custom=engine._llm_text([entry],{'review_prompt':'TEXT {text}'},'zh-CN','suggestions')
        self.assertNotIn('核对残留的普通英文或译者附注',custom)
        other=engine._llm_text([entry],{},'ja','suggestions')
        self.assertNotIn('核对残留的普通英文或译者附注',other)
        en=engine._llm_text([entry],{'ui_language':'en'},'zh-CN','suggestions')
        self.assertTrue('核对残留的普通英文' in en or 'Check residual ordinary English' in en)
if __name__=='__main__': unittest.main()
