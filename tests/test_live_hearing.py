import unittest
import game
import live_hearing

class HearingTests(unittest.TestCase):
    def test_only_visible_fields_and_referenced_branches(self):
        data=b'''const x=t=>{const n=t.x?"First deadline text.":"Second deadline text.";return [{id:"discovery-today",prompt:`Not the State's to put off: ${n}.`,effect:{kind:"not player text"}}]}'''
        root=game._parse(data,'test').root_node
        values=[game._literal(n,data)[0] for n in live_hearing.candidates(root,data,game._walk,game._literal)]
        self.assertIn('First deadline text.',values)
        self.assertIn('Second deadline text.',values)
        self.assertNotIn('not player text',values)

if __name__=='__main__':unittest.main()
