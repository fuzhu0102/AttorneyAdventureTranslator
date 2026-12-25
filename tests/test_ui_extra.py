import unittest
import game
import ui_extra

class TutorialReturnsTests(unittest.TestCase):
    def test_only_tutorial_visible_callbacks(self):
        data = b'const x={description:a=>{const x=()=>"private";if(a)return "Visible text";return "Other text"},targetElement:a=>"not shown",hint:()=>"Hint text"};'
        tree = game._parse(data, 'test')
        items = list(ui_extra.tutorial_returns(tree.root_node, data, 'TutorialManager-test.js', game._walk))
        self.assertEqual([data[n.start_byte:n.end_byte].decode() for _, n in items],
                         ['"Visible text"', '"Other text"', '"Hint text"'])
        self.assertEqual(list(ui_extra.tutorial_returns(tree.root_node, data, 'other.js', game._walk)), [])

    def test_display_field_local_binding(self):
        data = b'const f=()=>{const a=flag?"Visible warning.":"Other warning.", secret="Internal error.";return {prompt:a, id:secret}};'
        tree = game._parse(data, 'test')
        found = list(ui_extra.visible_bindings(tree.root_node, data, game._walk))
        self.assertEqual(len(found), 1)
        self.assertIn(b'Visible warning', data[found[0][1].start_byte:found[0][1].end_byte])

    def test_sentence_filter(self):
        data = b'flag?"A jury trial is not held without you, and the court records your absence.":"Internal error: invalid state detected for operation."'
        tree = game._parse(data, 'test')
        expr = tree.root_node.named_children[0].named_children[0]
        found = list(ui_extra.complete_sentences(expr, data, game._literal))
        self.assertEqual(len(found), 1)
        self.assertIn(b'A jury trial', data[found[0].start_byte:found[0].end_byte])

    def test_direct_sentence_branches_exclude_condition_and_diagnostics(self):
        data = b'const f=()=>flag?"Too late. A motion to continue must be made before trial expires.":"Sustained. Qualify the witness under ER 702 before requesting an opinion."; const g=()=>{return "A defendant in custody must be before a judge by tomorrow."}; const h=()=>"Internal error: failed to create the component for this screen.";'
        tree = game._parse(data, 'test')
        found = [game._literal(n, data)[0] for n in ui_extra.direct_sentences(tree.root_node, data, game._walk, game._literal)]
        self.assertEqual(len(found), 3)
        self.assertTrue(any(x.startswith('Too late.') for x in found))
        self.assertTrue(any(x.startswith('Sustained.') for x in found))
        self.assertTrue(any(x.startswith('A defendant') for x in found))

    def test_visible_state_setter_and_unrelated_logging(self):
        data = b'const C=()=>{const [message,setMessage]=React.useState("");setMessage("Your schedule looks clear for now, counselor. No double bookings today."); log("This internal system message should never be displayed to the player.");return jsx("p",{children:message})};'
        tree = game._parse(data, 'test')
        found = [game._literal(n, data)[0] for n in ui_extra.direct_sentences(tree.root_node, data, game._walk, game._literal)]
        self.assertEqual(found, ['Your schedule looks clear for now, counselor. No double bookings today.'])

    def test_callback_assignment_to_displayed_state(self):
        data = b'const C=()=>{const [text,setText]=React.useState("");useEffect(()=>{let line=null;line="Fine. There were irregularities with that item. Look at the chain of custody.";setText(line)},[]);return jsx("div",{children:text})};'
        tree = game._parse(data, 'test')
        found = [game._literal(n, data)[0] for n in ui_extra.direct_sentences(tree.root_node, data, game._walk, game._literal)]
        self.assertEqual(len(found), 1)
        self.assertIn('irregularities', found[0])

if __name__ == '__main__': unittest.main()
