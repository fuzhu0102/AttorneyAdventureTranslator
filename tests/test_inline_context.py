import unittest
import game
import inline_context


def collect(source):
    data=source.encode('utf8')
    root=game._parse(data,'fixture.js').root_node
    aliases,_=game._jsx_imports(root,data)
    return inline_context.collect(root,data,aliases,game._walk,game._jsx_parts,game._literal,game._name)


class InlineContextTests(unittest.TestCase):
    def test_static_labels_are_described_without_changing_skeleton(self):
        rows=collect('''import {j as e} from "./react-vendor-12345678.js";
e.jsxs("p",{children:[e.jsx("span",{children:"File Review"})," asks them to read the whole file.",e.jsx("span",{children:" Request Signature"})," asks them to sign a document."]});''')
        source='{0} asks them to read the whole file.{1} asks them to sign a document.'
        text=inline_context.describe(rows[('p',source)])
        self.assertIn('{0}: <span> static label "File Review"',text)
        self.assertIn('{1}: <span> static label "Request Signature"',text)

    def test_dynamic_value_and_names_are_never_included(self):
        rows=collect('''import {j as e} from "./react-vendor-12345678.js";
e.jsxs("p",{children:[e.jsx("strong",{children:secretPerson})," reviews ",e.jsx("span",{children:"Alice Smith"})," today."]});''')
        self.assertEqual(inline_context.describe(rows[('p','{0} reviews {1} today.')]),'')
        rows=collect('''import {j as e} from "./react-vendor-12345678.js";
e.jsxs("p",{children:[e.jsx("span",{children:"Rule:"})," related to ",e.jsx("strong",{children:secretPerson})," today."]});''')
        description=inline_context.describe(rows[('p','{0} related to {1} today.')])
        self.assertIn('Rule:',description)
        self.assertNotIn('secretPerson',description)
        self.assertIn('dynamic content omitted',description)

    def test_slot_meanings_only_include_verified_safe_labels(self):
        rows=collect('''import {j as e} from "./react-vendor-12345678.js";
e.jsxs("p",{children:[e.jsx("span",{children:"File Review"})," applies to ",e.jsx("strong",{children:secretPerson})," today."]});''')
        source='{0} applies to {1} today.'
        self.assertEqual(inline_context.slot_meanings(rows[('p',source)]),
                         {'{0}':'Inline <span> fixed UI label: "File Review"'})
        self.assertEqual(inline_context.slot_meanings(set()), {})
        self.assertEqual(inline_context.slot_meanings({(('span','Rule:'),), (('span','Note:'),)}), {})
        self.assertEqual(inline_context.slot_meanings({(('span',''),)}), {})

    def test_same_skeleton_across_parent_tags_can_be_checked_for_conflict(self):
        rows=collect('''import {j as e} from "./react-vendor-12345678.js";
e.jsxs("p",{children:[e.jsx("span",{children:"Rule:"})," applies here."]});
e.jsxs("li",{children:[e.jsx("span",{children:"Note:"})," applies here."]});''')
        source='{0} applies here.'
        combined=set().union(*(v for (tag, text),v in rows.items() if text==source))
        self.assertEqual(inline_context.describe(combined),'')

    def test_ambiguous_layout_and_interactive_nodes_are_rejected(self):
        rows=collect('''import {j as e} from "./react-vendor-12345678.js";
e.jsxs("p",{children:[e.jsx("span",{children:"Rule:"})," applies here."]});
e.jsxs("p",{children:[e.jsx("span",{children:"Note:"})," applies here."]});
e.jsxs("p",{children:[e.jsx("span",{onClick:fn,children:"Rule:"})," interactive."]});''')
        self.assertEqual(inline_context.describe(rows[('p','{0} applies here.')]),'')
        self.assertNotIn(('p','{0} interactive.'),rows)

if __name__ == '__main__': unittest.main()
