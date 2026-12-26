import unittest
import field_usage
import game
import slot_semantics


class UIContextEvidenceTests(unittest.TestCase):
    def test_exact_fields_and_shared_uses(self):
        cases = [
            ('renderer/PracticeDashboard/div/children', 'Standing ', 'Relationship score'),
            ('renderer/CaseWorkspaceView/span/children', 'Rapport', 'Relationship'),
            ('renderer/VersusApp/li/children', 'State standing with the court: ', 'credibility'),
            ('renderer/CaseWorkspaceView/input/aria-label', 'Top-up amount', 'trust account'),
            ('renderer/ExhibitArtView/component/children', 'Out of custody', "Person's custody"),
            ('renderer/CaseWorkspaceView/div/children', 'Charged', 'both'),
            ('renderer/PracticeDashboard/span/children', 'Accepted', 'general'),
            ('renderer/PracticeDashboard/span/children', 'Acceptance %', 'percentage'),
            ('renderer/PracticeDashboard/span/children', 'Avg Leverage', 'bargaining leverage'),
        ]
        for key, source, expected in cases:
            with self.subTest(source=source):
                self.assertIn(expected, field_usage.describe({'key':key,'source':source}))
                self.assertIsNone(field_usage.describe({'key':'renderer/Other/unknown','source':source}))
        for source in ('Bar standing', 'Standing to sue', 'He was standing at the bar.'):
            self.assertIsNone(field_usage.describe({'key':'renderer/PracticeDashboard/div/children','source':source}))

    def test_label_families_and_date_evidence(self):
        for source in ('· Rapport ', ' · Standing ', 'Standing '):
            self.assertIn('Relationship score', field_usage.describe({'key':'renderer/PracticeDashboard/span/children','source':source}))
        for source in ('standing with the court', 'Standing with the court', 'State standing with the court: {0}'):
            self.assertIn('credibility', field_usage.describe({'key':'renderer/VersusApp/span/children','source':source}))
        self.assertIsNone(field_usage.describe({'key':'renderer/Other/span/children','source':'standing with the court'}))
        entry = {'key':'renderer/CaseWorkspaceView/component/children','source':'Hearing on {0}'}
        self.assertIsNone(field_usage.describe(entry))
        entry['slot_meanings'] = {'{0}':'date'}
        self.assertIn('same date value', field_usage.describe(entry))
        entry['slot_meanings'] = {'{0}':'hearing subject'}
        self.assertIsNone(field_usage.describe(entry))

    def test_date_alias_and_conflict(self):
        js = 'function f(a){const d=a.date;return [`Hearing on ${d}`,`Review on ${d}`]} function g(a){return `Other ${a.name}`}'
        data = js.encode(); root = game._parse(data, 'test.js').root_node; evidence = {}
        slot_semantics.collect('test', root, data, game._walk, game._name, game._literal, game._decode_segment, evidence)
        for source in ('Hearing on {0}', 'Review on {0}'):
            self.assertEqual(slot_semantics.describe({'source':source}, evidence), {'{0}':'date'})
        self.assertEqual(slot_semantics.describe({'source':'Other {0}'}, evidence), {})
        evidence['Hearing on {0}'].add(('case number',))
        self.assertEqual(slot_semantics.describe({'source':'Hearing on {0}'}, evidence), {})

if __name__ == '__main__':
    unittest.main()
