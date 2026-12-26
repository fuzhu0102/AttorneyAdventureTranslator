import unittest
from types import SimpleNamespace
import game
import panel_actions


def scan(js, texts):
    data = js.encode()
    root = game._parser().parse(data).root_node
    items = []
    for text, field in texts:
        pos = data.index(text.encode())
        items.append(SimpleNamespace(source=text, expanded=False, position=(pos, pos), key='ui/' + field))
    groups = {('test.js', 'ui'): {str(i): item for i, item in enumerate(items)}}
    evidence = {}
    panel_actions.collect('test', 'test.js', root, data, groups, game._walk, game._name, game._literal, evidence)
    return items, evidence


class PanelActionTests(unittest.TestCase):
    def test_one_button(self):
        items, evidence = scan('x.jsxs("div",{children:[x.jsx("p",{children:"Description"}),x.jsx("button",{onClick:f,disabled:false,title:"Begin",children:"Begin Day"})]})', [('Description', 'children'), ('Begin Day', 'children')])
        self.assertEqual(panel_actions.describe({}, items[0], evidence), ('Description in a panel with one action button.', ('Begin Day',)))

    def test_portrait_description_button(self):
        js = 'x.jsxs("div",{children:[x.jsx("div",{children:x.jsx(Avatar,{speakerId:person,thumbnail:true})}),x.jsxs("div",{children:[x.jsx("p",{children:"Heading"}),x.jsx("p",{children:"Description"})]}),x.jsx(Button,{onClick:f,disabled:false,title:"Details",children:"Consult"})]})'
        items, evidence = scan(js, [('Heading', 'children'), ('Description', 'children'), ('Consult', 'children')])
        self.assertEqual(panel_actions.describe({}, items[1], evidence)[1], ('Consult',))
        self.assertEqual(panel_actions.describe({}, items[0], evidence), (None, ()))
        items, evidence = scan(js.replace('speakerId:person,thumbnail:true', 'other:person'), [('Description', 'children'), ('Consult', 'children')])
        self.assertEqual(panel_actions.describe({}, items[0], evidence), (None, ()))

    def test_multiple_buttons_no_guess(self):
        items, evidence = scan('x.jsxs("div",{children:[x.jsx("p",{children:"Description"}),x.jsx("button",{onClick:f,children:"One"}),x.jsx("button",{onClick:g,children:"Two"})]})', [('Description', 'children'), ('One', 'children'), ('Two', 'children')])
        self.assertEqual(panel_actions.describe({}, items[0], evidence), (None, ()))

    def test_same_button_title(self):
        items, evidence = scan('x.jsx("button",{onClick:f,title:"Open schedule",children:"Begin Day"})', [('Open schedule', 'title'), ('Begin Day', 'children')])
        self.assertEqual(panel_actions.describe({}, items[1], evidence)[1], ('Open schedule',))
        self.assertEqual(panel_actions.describe({'context_kind': 'shared'}, items[1], evidence), (None, ()))

    def test_countdown_only_number_branch(self):
        data = b'x.jsx(Z,{children:typeof n=="number"?n<0?`Speedy expired (${d})`:`Speedy ${n}d (${d})`:`Speedy ${d}`})'
        root = game._parser().parse(data).root_node
        items = []
        for fragment, source in [(b'Speedy expired', 'Speedy expired ({0})'), (b'Speedy ${n}d', 'Speedy {0}d ({1})'), (b'Speedy ${d}', 'Speedy {0}')]:
            pos = data.index(fragment)
            items.append(SimpleNamespace(source=source, expanded=True, position=(pos, pos), key='ui/children'))
        groups = {('test.js', 'ui'): {str(i): item for i, item in enumerate(items)}}
        evidence = {}
        panel_actions.collect('test', 'test.js', root, data, groups, game._walk, game._name, game._literal, evidence)
        self.assertEqual(panel_actions.describe({}, items[1], evidence), ('Countdown showing days remaining and a date.', ()))
        self.assertEqual(panel_actions.describe({}, items[0], evidence), (None, ()))
        self.assertEqual(panel_actions.describe({}, items[2], evidence), (None, ()))

    def test_conflict(self):
        item = SimpleNamespace(source='Same', expanded=False)
        evidence = {'panel_actions:sites': {('Same', False): {None, ('role', ('label',))}}}
        self.assertEqual(panel_actions.describe({}, item, evidence), (None, ()))

if __name__ == '__main__':
    unittest.main()
