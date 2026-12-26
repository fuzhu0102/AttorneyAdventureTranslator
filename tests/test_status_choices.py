import unittest
import engine
import game
import ui_extra
import prompt_profiles
import prompt_legacy_v018b7


class StatusChoicesTests(unittest.TestCase):
    def labels(self, code):
        data = code.encode()
        root = game._parse(data, 'sample.js').root_node
        return [[s for node,s in group] for group in
                ui_extra.status_choices(root, data, game._walk, game._literal)]

    def test_displayed_scale(self):
        code = '''function f(i) {
            let r="Quiet", c="good";
            return i>75?(r="Chaotic",c="red"):i>40?(r="Tense",c="yellow"):i>20&&(r="Unsettled"),
                e.jsx("span",{className:c,children:r});
        }'''
        self.assertEqual(self.labels(code), [['Quiet','Chaotic','Tense','Unsettled']])
        self.assertEqual(self.labels(code.replace('children:r','title:r')), [])
        self.assertEqual(self.labels(code.replace('r="Tense"','r=other')), [])
        self.assertEqual(self.labels(code.replace('r="Tense"','r="machine_key"')), [])
        self.assertEqual(self.labels(code.replace('children:r','children:()=>r')), [])

    def test_unchanged_custom_review(self):
        for old in (prompt_legacy_v018b7.DEFAULT_REVIEW_PROMPT, prompt_legacy_v018b7.DEFAULT_REVIEW_PROMPT_EN):
            for text, expected in [(old, engine.DEFAULT_REVIEW_PROMPT), (old+'!', old+'!')]:
                self.assertEqual(prompt_profiles.normalize({'review_prompt':text})['review_prompt'], expected)

    def test_or_in_a_bail_choice_is_not_a_conjunction(self):
        item = dict(id='bail', source='OR — contest blanket surrender', key='renderer/VersusApp/game data/options')
        self.assertIn('release on personal recognizance', engine._llm_text([item], {}, 'zh-CN', 'context'))
        self.assertNotIn('personal recognizance', engine._llm_text([dict(item, source='Yes OR no')], {}, 'zh-CN', 'context'))

    def test_identity_procedure_and_canonical_reference(self):
        item = dict(id='case', source='Assault 2: a show-up identification', key='renderer/VersusApp/game data/desc',
                    charge_labels={'Assault 2':'test reference'}, translation='sample')
        for mode in ('context','suggestions'):
            prompt = engine._llm_text([item], {}, 'zh-CN', mode)
            self.assertIn('single-suspect identification', prompt)
            self.assertIn('test reference', prompt)
            self.assertNotIn('test reference', engine._llm_text([item], {'glossary':'Assault 2 = preferred'}, 'zh-CN', mode))
            self.assertNotIn('single-suspect', engine._llm_text([dict(item,source='Did they show up?')], {}, 'zh-CN', mode))
