import unittest

import game


class EvidenceTaskTitleTests(unittest.TestCase):
    def test_static_prefixes_preserve_existing_candidate_and_skip_dynamic(self):
        data = '''const evidence = [
          {tags:['forensic'], title:'Breath', describe:(e,t)=>`Evidential breath test printout: two samples, ${t.value}.`},
          {tags:['statement'], title:'Report', describe:(e,t)=>{return `The arresting officer’s report: ${t.count} blocks.`}},
          {tags:['other'], title:'Dynamic', describe:(e,t)=>`${t.name}: description.`},
          {tags:['other'], title:'Long', describe:(e,t)=>'This is an exceptionally long evidence title that will be truncated by the game before its first punctuation: detail.'},
          {title:'Other', describe:()=>`Not evidence: description.`}
        ];'''.encode()
        found = {}
        game._record(found, 'Evidential breath test printout', 'existing', 'existing-key', (), 2)
        previous = found[('Evidential breath test printout', ())].entry()['id']
        game._script_candidates(data, 'release/build/assets/index-12345678.js', found, {})
        sources = {item.source for item in found.values()}
        self.assertIn('The arresting officer’s report', sources)
        self.assertNotIn('Not evidence', sources)
        self.assertFalse(any('{0}' in text and text.endswith(':') for text in sources))
        self.assertIn('This is an exceptionally long evidence title that will be...', sources)
        self.assertEqual(found[('Evidential breath test printout', ())].entry()['id'], previous)
