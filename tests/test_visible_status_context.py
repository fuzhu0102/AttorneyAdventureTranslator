import unittest
from collections import defaultdict
import game

class VisibleStatusContextTests(unittest.TestCase):
    def test_only_tablist_labels_share_group_and_ids_are_stable(self):
        data=b'''import {j as m} from "./react-vendor-abcdef01.js";
const view=m.jsx("div",{role:"tablist","aria-label":"Library sections",children:[["terms","Terms"],["rules","Rules of Law"]].map(([k,v])=>m.jsx("button",{role:"tab",children:v}))});
const hidden="LOW", other="STABLE";'''
        dest={}; groups=defaultdict(dict); path='index-abcdef01.js'
        game._script_candidates(data,path,dest,groups)
        occurrences={x.source:x for values in groups.values() for x in values.values() if x.key.endswith('/visible status')}
        terms=occurrences['Terms']; rules=occurrences['Rules of Law']
        self.assertEqual(terms.group,rules.group)
        self.assertIn('interface tab',terms.context)
        self.assertNotEqual(occurrences['LOW'].group,occurrences['STABLE'].group)
        self.assertNotEqual(terms.group,occurrences['LOW'].group)
        expected=game._sha(game._json_bytes([terms.key,terms.source,terms.expanded]))[:32]
        self.assertEqual(terms.entry()['id'],expected)

    def test_plain_array_does_not_create_tab_group(self):
        data=b'const labels=[["a","Terms"],["b","Rules of Law"]];'
        dest={};groups=defaultdict(dict)
        game._script_candidates(data,'index-abcdef01.js',dest,groups)
        items={x.source:x for values in groups.values() for x in values.values() if x.key.endswith('/visible status')}
        self.assertNotEqual(items['Terms'].group,items['Rules of Law'].group)

if __name__ == '__main__': unittest.main()
