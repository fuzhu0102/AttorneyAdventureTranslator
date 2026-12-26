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
    def test_component_visible_prop_lookup_and_hidden_controls(self):
        found=self.collect("""const Banner=({instruction:s,route:r})=>j.jsx('div',{children:s,'data-route':r});
const choices={direct:'Our witness. Ask questions.',cross:'Their witness. Lead questions.'};
j.jsx(Banner,{instruction:choices[mode],route:{a:'internal_route',b:'other_route'}[mode]});
j.jsx(Banner,{instruction:{first:'First guidance.',second:'Second guidance.'}[mode]});
const Hidden=({data:d})=>j.jsx('div',{'data-mode':d});j.jsx(Hidden,{data:{a:'hidden_a',b:'hidden_b'}[mode]});""")
        self.assertEqual(set(found), {'Our witness. Ask questions.','Their witness. Lead questions.','First guidance.','Second guidance.'})

    def test_instruction_lookup_has_specific_context(self):
        data=b'''import {j} from "./react-vendor-12345678.js"; const Box=({instruction:s})=>j.jsx("p",{children:s});j.jsx(Box,{instruction:{a:"First instruction.",b:"Second instruction."}[mode]});'''
        root=game._parse(data,'fixture').root_node; aliases,_=game._jsx_imports(root,data)
        result=list(visible_lookup.candidates(root,data,game._walk,game._name,game._literal,game._scope,game._jsx_parts,aliases))
        self.assertEqual([field for field,_ in result], ['display lookup instruction'] * 2)

    def test_no_input_or_non_rendering_data(self):
        found=self.collect('const secret={x:"Not visible"};j.jsx("input",{value:secret[x]}); const Box=({status:s})=>check(s);j.jsx(Box,{status:x?"Raw token":"Other token"});')
        self.assertEqual(found,[])
    def test_rendered_branches_and_shadowing(self):
        found=self.collect('''const labels={a:"Draft",b:"Extended to Defense"};
const fallback={a:"Fallback label"}; const conditions={a:"Never a condition"};
j.jsx("p",{children:conditions[x] ? labels[x] : (ready && (fallback[x] ?? labels[x]))});
j.jsx("p",{title:[labels[x], ok || fallback[x]]});
j.jsx("p",{className:labels[x], href:labels[x]});
function hidden(labels){return j.jsx("p",{children:labels[x] ?? x});}''')
        self.assertEqual(set(found), {'Draft','Extended to Defense','Fallback label'})

    def test_branch_context_keeps_original_lookup_context(self):
        data=b'''import {j} from "./react-vendor-12345678.js";const labels={a:"Draft"};j.jsx("p",{children:labels[x]});j.jsx("p",{children:ok?labels[x]:x});'''
        root=game._parse(data,'fixture').root_node; aliases,_=game._jsx_imports(root,data)
        result=list(visible_lookup.candidates(root,data,game._walk,game._name,game._literal,game._scope,game._jsx_parts,aliases))
        self.assertEqual([field for field,_ in result], ['display lookup','display branch label'])
if __name__=='__main__': unittest.main()
