import unittest
import runtime_analysis as analysis

class RuntimeGroupTests(unittest.TestCase):
    def test_merge_types_and_keep_counts(self):
        records = [dict(id='1', text='Ordinary description', kind='text', count=2),
                   dict(id='2', text='Ordinary description', kind='variable', count=3)]
        rows = analysis.analyze(records, [])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['kind'], 'variable')
        self.assertEqual(rows[0]['count'], 5)
        self.assertEqual(rows[0]['samples'], ['Ordinary description'])

    def test_failed_stays_diagnostic_and_template_stays_template(self):
        entry = {'id':'e', 'source':'Found {0} examples', 'translation':'', 'variable_types':['number']}
        records = [dict(id='1', text='Found 5 examples', kind='text', template=entry['source']),
                   dict(id='2', text='Found 5 examples', kind='failed', template=entry['source'])]
        rows = analysis.analyze(records, [entry])
        self.assertEqual({row['kind'] for row in rows}, {'template','failed'})
        self.assertEqual({row['entry_id'] for row in rows}, {'e'})

    def test_contextual_name_is_suspect_but_common_title_is_not(self):
        rows = analysis.analyze([dict(text='Alice Smith', kind='text', context='witness name'),
                                 dict(text='Legal Terms', kind='text', context='header')], [])
        bysource = {row['source']:row['kind'] for row in rows}
        self.assertEqual(bysource['Alice Smith'], 'suspect')
        self.assertEqual(bysource['Legal Terms'], 'text')
