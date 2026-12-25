import unittest
import game, visible_lookup

class LookupTests(unittest.TestCase):
    def collect(self, source):
        data=('import {j} from "./react-vendor-12345678.js";'+source).encode()
        root=game._parser().parse(data).root_node
        aliases,_=game._jsx_imports(root,data)
        return [game._literal(n,data)[0] for _,n in visible_lookup.candidates(root,data,game._walk,game._name,game._literal,game._scope,game._jsx_parts,aliases)]
    def test_inline_and_bound_lookup(self):
        found=self.collect('const labels={a:"Helpful description.",b:"Another description."}; j.jsx("p",{children:labels[v]}); j.jsx("div",{title:{one:"One tab",two:"Another tab"}[v]});')
        self.assertEqual(set(found),{'Helpful description.','Another description.','One tab','Another tab'})
    def test_component_prop_conditional(self):
        found=self.collect('const Box=({status:s})=>j.jsx("span",{children:s});j.jsx(Box,{status:x?"Produced on demand":"Produced voluntarily"});')
        self.assertEqual(set(found),{'Produced on demand','Produced voluntarily'})
    def test_no_input_or_non_rendering_data(self):
        found=self.collect('const secret={x:"Not visible"};j.jsx("input",{value:secret[x]}); const Box=({status:s})=>check(s);j.jsx(Box,{status:x?"Raw token":"Other token"});')
        self.assertEqual(found,[])
if __name__=='__main__': unittest.main()
