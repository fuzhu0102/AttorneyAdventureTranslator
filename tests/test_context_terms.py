import json
import unittest

import context_terms
import engine


class ContextTermsTests(unittest.TestCase):
    def test_tort_only_with_civil_context(self):
        for text in ('a battery', 'battery power', 'a neuropsych battery'):
            self.assertNotIn('battery', context_terms.senses(text))
        self.assertIn('Civil tort',context_terms.senses('a battery', field_role='Case brief: torts')['battery'])
        self.assertNotIn('battery',context_terms.senses('battery power', field_role='Case brief: torts'))

    def test_case_names_are_distinct_from_witnesses(self):
        def hints(text, **kwargs):
            return context_terms.senses(text, target='zh-CN', **kwargs)
        self.assertIn('Brady', hints('Brady disclosure')['Brady'])
        self.assertIn('Batson', hints('A Batson challenge'))
        self.assertNotIn('Brady', hints('Officer Brady stopped the vehicle and collected evidence.'))
        self.assertNotIn('Brady', hints('Brady disclosure', glossary='Brady = local term'))
        self.assertNotIn('Terry', hints('Contact Terry tomorrow.'))
        self.assertNotIn('Brady', hints('Brady audit', protected_spans=[(0, 5)]))

    def test_rule_exceptions_are_not_instruction_objections(self):
        cases = (
            ('component h2h-instructions-rest/children', 'No exceptions', 'No objections'),
            ('component h2h-instructions-rest/children', 'State {0} exception{1}', 'Raise {0} objection{1}'),
            ('visible data/display lookup', 'Lighter (defense)', 'Lighter voice (defense)'),
            ('div/children', '{0} moves', '{0} makes a motion'),
            ('game data/payoff', 'Granted, the exhibit is out.', 'If the court grants the motion'),
        )
        for field, source, expected in cases:
            item = {'source':source, 'id':'a', 'key':'renderer/VersusApp/' + field}
            self.assertIn(expected, engine._llm_text([item], {}, 'zh-CN', 'context'))
            self.assertNotIn(expected, engine._llm_text([dict(item, key='renderer/VersusApp/game data/text')], {}, 'zh-CN', 'context'))

    def test_jury_ellipsis_is_scoped_and_keeps_original(self):
        entry = {'id':'a', 'key':'renderer/VersusApp/game data/explanation',
                 'source':'The challenge is denied. {0} is a reason this rule presumes invalid.',
                 'translation':'异议驳回。{0}属于该规则推定无效的理由。'}
        for mode in ('context','suggestions'):
            prompt = engine._llm_text([entry], {}, 'zh-CN', mode)
            self.assertIn('The request to excuse this prospective juror is denied. {0}', prompt)
            self.assertIn('original_source', prompt)
            self.assertIn(entry['source'], prompt)
            self.assertNotIn('request to excuse', engine._llm_text([dict(entry, key='other')], {}, 'zh-CN', mode))
            self.assertNotIn('request to excuse', engine._llm_text([entry], {}, 'fr', mode))
            self.assertNotIn('request to excuse', engine._llm_text([entry], {'glossary':'challenge = 术语'}, 'zh-CN', mode))

    def test_challenge_depends_on_jury_context(self):
        text = 'The challenge is denied. The objection is sustained.'
        self.assertFalse(context_terms.senses(text))
        self.assertIn('challenge', context_terms.senses(text, context='VersusApp'))
        self.assertNotIn('challenge', context_terms.senses('Challenge a traffic stop before the jury.'))
        self.assertIn('FTAs', context_terms.senses('No FTAs'))
        self.assertNotIn('FTAs', context_terms.senses('Sign FTAs'))
        self.assertNotIn('exculpatory', context_terms.senses('An exculpatory item', 'exculpatory = user term'))

    def test_trial_usage_in_both_default_workflows(self):
        entries = [
            {'id':'a', 'source':'Next matter', 'translation':'下一案件', 'key':'renderer/VersusApp/component/children'},
            {'id':'b', 'source':'In person', 'translation':'亲自出庭', 'key':'renderer/CaseWorkspaceView/game data/label'},
        ]
        for mode in ('context', 'suggestions'):
            prompt = engine._llm_text(entries, {}, 'zh-CN', mode)
            self.assertIn('same case', prompt)
            self.assertIn('not necessarily a court appearance', prompt)

    def test_terms_case_whitespace_boundary_and_plural(self):
        for text in ("PROBABLE   CAUSE", "reasonable suspicion", "beyond a reasonable doubt",
                     "chain of custody", "four corners of the affidavits", "constructive possession",
                     "withdraw as counsel", "complaining witnesses"):
            with self.subTest(text=text):
                self.assertEqual(len(context_terms.senses(text)), 1)
        self.assertEqual(context_terms.senses("improbable causeway"), {})
        self.assertEqual(context_terms.senses("the four corners of a room"), {})

    def test_offer_communication_not_deadline(self):
        for text in ("extend a plea offer", "extended the offer", "extending this offer"):
            self.assertIn("Communicate an offer.", context_terms.senses(text).values())
        for text in ("extend the offer by three days", "extended the offer until Friday",
                     "extend the offer for a week", "extend the offer deadline", "extension of the offer"):
            self.assertEqual(context_terms.senses(text), {})

    def test_discovery_requires_legal_context(self):
        for text in ("discovery of evidence", "discovery is exciting", "make a discovery"):
            self.assertEqual(context_terms.senses(text), {})
        for text in ("discovery request", "discovery and Brady", "discovery evidence", "motion to compel discovery", "discovery disclosures"):
            self.assertTrue(context_terms.senses(text))

    def test_glossary_and_longest_limit(self):
        self.assertEqual(context_terms.senses("probable cause", "PROBABLE CAUSE = 用户术语"), {})
        self.assertEqual(context_terms.senses("extend a plea offer", "plea offer = 用户术语"), {})
        self.assertEqual(context_terms.senses("four corners of the document", "four corners = 用户术语"), {})
        found = context_terms.senses("probable cause, chain of custody, reasonable suspicion, beyond a reasonable doubt")
        self.assertEqual(len(found), 3)
        self.assertIn("beyond a reasonable doubt", found)
        self.assertNotIn("probable cause", found)

    def test_engine_scope_and_review(self):
        entry = {"id": "a", "source": "Probable cause and chain of custody {0}", "translation": "可能原因和羁押链 {0}"}
        rendered = engine._llm_text([entry], {}, "zh-CN", "suggestions")
        self.assertIn('"term_senses"', rendered)
        self.assertIn('法律门槛', rendered)
        self.assertIn('证据的保管和流转', rendered)
        self.assertIn('{0}', rendered)
        custom = engine._llm_text([entry], {"review_prompt": "CUSTOM {text}"}, "zh-CN", "suggestions")
        self.assertNotIn('"term_senses"', custom)
        self.assertNotIn('法律门槛', custom)
        english = engine._llm_text([entry], {}, "en", "suggestions")
        self.assertNotIn('法律门槛', english)
        excluded = engine._llm_text([entry], {"glossary": "probable cause = 规则"}, "zh-CN", "suggestions")
        self.assertNotIn('法律门槛', excluded)
        self.assertIn('证据的保管和流转', excluded)
        normal = engine._llm_text([dict(entry, translation="其他")], {}, "zh-CN", "suggestions")
        self.assertNotIn('法律门槛', normal)
        custom_translation = engine._llm_text([entry], {"prompt": "CUSTOM {text}"}, "zh-CN", "quick")
        self.assertNotIn('"term_senses"', custom_translation)

    def test_protected_placeholder_is_not_a_term(self):
        entry = {"id": "a", "source": "{probable cause}", "placeholders": ["{probable cause}"]}
        self.assertNotIn('"term_senses"', engine._llm_text([entry], {}, "zh-CN", "quick"))

    def test_chinese_hints_require_proven_context_and_glossary_priority(self):
        role = 'Ground for a courtroom objection to the question. Name the defect in the examination, not a personality trait.'
        for source, fragment in [('Argumentative', '突出“争辩”'), ('Leading', '暗示所要的回答')]:
            with self.subTest(source=source):
                self.assertIn(fragment, context_terms.senses(source, target='zh-CN', field_role=role)[source])
                self.assertEqual(context_terms.senses(source, target='zh-CN'), {})
                self.assertEqual(context_terms.senses(source, target='zh-CN', field_role=role.replace('question.', 'answer.')), {})
                self.assertEqual(context_terms.senses(source, source + '=用户定义', target='zh-CN', field_role=role), {})
        self.assertIn('合理根据', context_terms.senses('probable cause for arrest', target='zh-CN')['probable cause'])
        self.assertEqual(context_terms.senses('probable cause of the fire', target='zh-CN'), {})
        self.assertEqual(context_terms.senses('probable cause for the breakdown', target='zh-CN'), {})
        self.assertIn('文书所载', context_terms.senses('four corners of the affidavit', target='zh-CN')['four corners of the affidavit'])
        self.assertEqual(context_terms.senses('second chair', target='zh-CN'), {})
        self.assertIn('次席律师', context_terms.senses('second chair at trial', target='zh-CN')['second chair'])
        self.assertEqual(context_terms.senses('verdict', target='zh-CN'), {})
        self.assertIn('陪审团', context_terms.senses('jury returned a verdict', target='zh-CN')['verdict'])
        self.assertEqual(context_terms.senses('jury returned a verdict', 'verdict=用户词', target='zh-CN'), {})
        self.assertEqual(context_terms.senses('second chair at trial', target='en'), {})

    def test_chinese_request_contains_specific_objection_hint(self):
        entry = {'id':'a', 'source':'Argumentative', 'field_role':'Ground for a courtroom objection to the question. Verified.'}
        text = engine._llm_text([entry], {}, 'zh-CN', 'context')
        self.assertIn('突出“争辩”', text)
        self.assertNotIn('突出“争辩”', engine._llm_text([entry], {'glossary':'Argumentative=用户术语'}, 'zh-CN', 'context'))
        self.assertNotIn('突出“争辩”', engine._llm_text([entry], {'prompt':'CUSTOM {text}'}, 'zh-CN', 'context'))

    def test_prejudice_dismissals_and_strickland(self):
        for source, part in [('dismissed without prejudice', '不排除'), ('dismissal is with prejudice', '排除就同一事项'), ('dismiss the charges without prejudice', '不排除')]:
            with self.subTest(source=source):
                self.assertIn(part, next(iter(context_terms.senses(source, target='zh-CN').values())))
        for source in ('dismiss the jury with prejudice', 'dismissal was delayed because of prejudice', 'without prejudice'):
            self.assertEqual(context_terms.senses(source, target='zh-CN'), {})
        self.assertEqual(context_terms.senses('dismissed without prejudice', 'without prejudice=用户译法', target='zh-CN'), {})
        self.assertIn('案件结果', next(iter(context_terms.senses('Strickland prejudice prong', target='zh-CN').values())))
        self.assertEqual(context_terms.senses('prejudice prong', target='zh-CN'), {})
        self.assertIn('case outcome', next(iter(context_terms.senses('prejudice prong', target='en', context='Strickland').values())))

    def test_per_se_questioning_plea_and_assault(self):
        self.assertIn('数值高低和采样时间范围', next(iter(context_terms.senses('blood alcohol per-se limit', target='zh-CN').values())))
        self.assertIn('comparison', next(iter(context_terms.senses('breath per se limit', target='en').values())))
        self.assertEqual(context_terms.senses('per se limit of the contract', target='zh-CN'), {})
        self.assertIn('追问的主题', next(iter(context_terms.senses('line of questioning', target='zh-CN').values())))
        self.assertEqual(context_terms.senses('line of inquiry', target='zh-CN'), {})
        senses = context_terms.senses('extend a plea offer', target='zh-CN')
        self.assertIn('认罪协商', senses['plea offer'])
        self.assertEqual(context_terms.senses('plea offer', 'plea offer=自定义', target='zh-CN'), {})
        role = 'One element of an alleged offense, not the offense name. Preserve the requirement without adding an act.'
        self.assertIn('不得无依据缩窄', context_terms.senses('Assault', target='zh-CN', field_role=role)['Assault'])
        self.assertEqual(context_terms.senses('Assault', target='zh-CN'), {})
        self.assertEqual(context_terms.senses('Assault', 'Assault=自定义', target='zh-CN', field_role=role), {})
        self.assertIn('do not narrow', context_terms.senses('Assault', target='en', field_role=role)['Assault'])
        self.assertLessEqual(len(context_terms.senses('breath per se limit; plea offer; line of questioning; reasonable suspicion', target='zh-CN')), 3)

    def test_four_corners_review(self):
        entry = {"id": "a", "source": "four corners of the affidavit", "translation": "文件的四角"}
        self.assertIn('只能依据文书内记载的内容', engine._llm_text([entry], {}, "zh-CN", "suggestions"))

    def test_account_and_unchanged_ui_checks_are_scoped(self):
        account = {"id":"a", "source":"Checking", "translation":"核查中", "key":"renderer/PracticeDashboard/span/children", "field_role":"Checking bank account name; the adjacent value is its balance."}
        self.assertIn('named bank account', engine._llm_text([account], {}, 'zh-CN', 'suggestions'))
        self.assertNotIn('named bank account', engine._llm_text([account], {}, 'en', 'suggestions'))
        self.assertNotIn('named bank account', engine._llm_text([account], {'review_prompt':'CUSTOM {text}'}, 'zh-CN', 'suggestions'))
        for source in ('Rapport', ' · Rapport ', 'open case'):
            entry = {"id":"a", "source":source, "translation":source, "key":"renderer/Test/span/children"}
            self.assertIn('Text is unchanged', engine._llm_text([entry], {}, 'zh-CN', 'suggestions'))
        for source in ('DNA', 'Ambicity', '"Rapport"', 'John Smith'):
            entry = {"id":"a", "source":source, "translation":source, "key":"renderer/Test/span/children"}
            self.assertNotIn('Text is unchanged', engine._llm_text([entry], {}, 'zh-CN', 'suggestions'))

    def test_court_original_fallback_is_rejected_only_for_chinese(self):
        entry={"id":"x", "source":"Ambicity County District Court", "translation":"Ambicity County District Court"}
        for text in ('Ambicity County District Court', 'ambicity  county district court'):
            with self.assertRaisesRegex(engine.TranslationError, '仅保留地名'):
                engine._validated_translation(entry, text, 1, target='zh-CN')
        self.assertEqual(engine._validated_translation(entry, 'Ambicity County District Court', 1, target='en'),entry['source'])
        self.assertEqual(engine._validated_translation(entry, 'Ambicity 县地区法院', 1, target='zh-CN'),'Ambicity 县地区法院')
        with self.assertRaisesRegex(engine.TranslationError, '仅保留地名'):
            engine._review_row(entry, {'status':'keep','translation':'','reason':''},1,target='zh-CN')

if __name__ == "__main__":
    unittest.main()
