import unittest
import game, mapped_labels

class MappedLabelsTests(unittest.TestCase):
    def scan(self, text):
        data=text.encode(); root=game._parser().parse(data).root_node
        return [game._literal(n,data)[0] for _,n in mapped_labels.candidates('Example',root,data,game._walk,game._name,game._literal,game._scope)]
    def test_tuple_and_object_rows(self):
        data='''const a=[["route-a","Alpha"],["route-b","Beta"],["route-c","Gamma"]];a.map(([key,label])=>j.jsx("button",{key:key,children:label}));const b=[{id:"i1",caption:"Delta"},{id:"i2",caption:"Epsilon"}];b.map(x=>j.jsx("span",{title:x.caption}));'''
        result=self.scan(data)
        self.assertEqual(set(result),{'Alpha','Beta','Gamma','Delta','Epsilon'})
    def test_outer_const_and_shadowing(self):
        self.assertEqual(self.scan('const rows=[["internal","Open the menu"]];function view(){return rows.map(([key,label])=>j.jsx("span",{children:label}))}'), ['Open the menu'])
        self.assertEqual(self.scan('const rows=[["internal","Never shown"]];function view(rows){return rows.map(([key,label])=>j.jsx("span",{children:label}))}'), [])
        self.assertEqual(self.scan('const rows=[["internal","Never shown"]];rows.map(([key,label])=>other.map(label=>j.jsx("span",{children:label})))'), [])

    def test_reject_keys_and_logic(self):
        self.assertEqual(self.scan('[["a","Choice"]].map(([id,label])=>j.jsx("input",{value:label,children:label}))'),[])
        self.assertEqual(self.scan('[["a","Choice"]].map(([id,label])=>call(label))'),[])
        self.assertEqual(self.scan('[{id:"secret",name:"Open"}].map(x=>j.jsx("div",{children:x.id,onClick:()=>go(x.id)}))'),[])
if __name__ == '__main__': unittest.main()
