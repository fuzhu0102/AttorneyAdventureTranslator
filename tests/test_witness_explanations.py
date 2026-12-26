import unittest
import game
import witness_explanations as module

DATA=b'''const direct={FOUNDATION:"Direct foundation.",HEARSAY:"Direct hearsay."};
const cross={FOUNDATION:"Cross foundation.",HEARSAY:"Cross hearsay."};
const noise={FOUNDATION:"Hidden internal.",HEARSAY:"Hidden other."};
const row={question:"Q",intent:mode==="direct"?direct[item.tag]:cross[item.tag]};
const other={intent:flag?"Visible conditional.":`Previous ${row.intent} continues.`};
view.jsx("span",{children:row.intent});'''

class WitnessExplanationsTests(unittest.TestCase):
    def test_structural_flow_and_non_display_data(self):
        root=game._parse(DATA,'fixture').root_node; found={}
        module.collect('VersusApp',root,DATA,game._walk,game._name,game._literal,game._record,found)
        sources={x.source for x in found.values()}
        self.assertEqual(sources,{'Direct foundation.','Direct hearsay.','Cross foundation.','Cross hearsay.','Visible conditional.','Previous {0} continues.'})
        self.assertTrue(all(x.key=='renderer/VersusApp/question intent' for x in found.values()))
        other={}; module.collect('Other',root,DATA,game._walk,game._name,game._literal,game._record,other);self.assertFalse(other)
        no_anchor=DATA.replace(b'children:row.intent',b'children:row.question')
        missing={};module.collect('VersusApp',game._parse(no_anchor,'fixture').root_node,no_anchor,game._walk,game._name,game._literal,game._record,missing);self.assertFalse(missing)
