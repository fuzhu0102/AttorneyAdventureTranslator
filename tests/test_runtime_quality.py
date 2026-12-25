import unittest
import runtime_analysis as a

class RuntimeQualityTests(unittest.TestCase):
    def test_ambiguous_template_is_not_failure(self):
        entries = [{'id':'a','source':'{0} scheduled','translation':'已安排 {0}'}]
        result = a.analyze([{'text':'Nothing scheduled','kind':'text','count':1}], entries)
        self.assertEqual(result[0]['kind'], 'suspect')
        self.assertEqual(result[0]['entry_id'], '')

    def test_variable_phrases_and_references(self):
        rows = [{'text':'not to testify','kind':'variable','template':'Decision: {0}'},
                {'text':'A small baggie','kind':'variable','template':'Found {0}.'},
                {'text':'ER 403','kind':'variable','template':'Apply {0}.'},
                {'text':'Jane Smith','kind':'variable','template':'Judge {0} presides.'},
                {'text':'Mason Parker','kind':'variable','template':'Welcome {0}.'}]
        result = a.analyze(rows, [])
        self.assertEqual({x['source'] for x in result}, {'not to testify','A small baggie','Mason Parker'})
        self.assertEqual(next(x for x in result if x['source']=='Mason Parker')['kind'], 'suspect')

    def test_typed_template_rejects_wrong_capture(self):
        entries=[{'id':'a','source':'Wait {0} days.','translation':'等待 {0} 天。','variable_types':['number']}]
        r=a.analyze([{'text':'Wait several days.','kind':'text'}],entries)
        self.assertFalse(r[0]['entry_id'])

if __name__ == '__main__': unittest.main()
