import unittest
import career_usage


class CareerUsageTests(unittest.TestCase):
    def test_verified_slot_and_question_readings(self):
        from field_usage import clarify_legal_source
        def clarify(text, **fields):
            return clarify_legal_source(dict(key='renderer/Main game/game data/message',source=text,**fields),'zh-CN')
        message='Filed on {0}.'
        self.assertEqual(clarify(message,slot_meanings={'{0}':'case number'}),'Filed in case {0}.')
        self.assertIsNone(clarify(message,slot_meanings={'{0}':'date'}))
        role='Courtroom decision prompt. Select from multiple available actions.'
        self.assertIn('What request',clarify('No funds. Request?',field_role=role))
        self.assertIsNone(clarify('Grant the Request?',field_role=role))
        self.assertIsNone(clarify('Search warrant photographs'))
        evidence='Evidence item title. Same item description: The room when the warrant was served.'
        self.assertIn('scene',clarify('Search warrant photographs',field_role=evidence))
    def test_deputies_have_different_offices(self):
        from field_usage import describe
        for key, source, meaning in [
                ('OpeningIntro/game data boss/paragraphs', 'The director and the other deputies.', 'public defenders'),
                ('Main game/visible sentence/text', 'Begin the day and the court sits without you: another deputy covers the calendar.', 'prosecutor'),
                ('CaseWorkspaceView/span/children', 'the Chief Criminal Deputy', 'prosecuting attorney')]:
            self.assertIn(meaning,describe(dict(key='renderer/'+key,source=source)))
        self.assertNotIn('prosecuting attorney', describe(dict(key='renderer/Main game/game data/name',source='Supervising deputy sheriff')) or '')

    def test_court_short_forms_require_local_evidence(self):
        import field_usage
        for key, source, expansion in [
            ('CaseWorkspaceView/span/children','Clerk/JA','Clerk/judicial assistant'),
            ('CaseWorkspaceView/span/children','SOR: {0}','Standard of review: {0}'),
            ('Main game/game data/message','Meet the judge’s JA.','Meet the judge’s judicial assistant.'),
        ]:
            entry=dict(key='renderer/'+key,source=source)
            self.assertEqual(field_usage.clarify_legal_source(entry,'zh-CN'), expansion)
            self.assertIsNone(career_usage.expand(dict(entry,context_kind='shared')))
            self.assertIsNone(career_usage.expand(dict(entry,key='renderer/Other/span/children')))
        self.assertIsNone(career_usage.expand(dict(key='renderer/Main game/game data/message',source='From JA.')))

    def test_trial_and_arraignment_senses(self):
        from field_usage import describe
        self.assertIn('vote estimate', describe(dict(key='renderer/TrialView/span/children',source='{0} NG')))
        self.assertIn('charging document',describe(dict(key='renderer/JudgeTemperamentGauge/li/children',source='information')))
        self.assertIn('charging document',describe(dict(key='renderer/Main game/game data/message',source='State filed an amended information on {0}: {1}.')))
        self.assertNotIn('charging document', describe(dict(key='renderer/Main game/game data/message',source='The court has general legal information.')) or '')

    def check(self, key, source, expected, **kwargs):
        result=career_usage.describe(dict(key=key,source=source,**kwargs))
        self.assertIsNotNone(result); self.assertIn(expected,result)

    def test_installment_count_and_date(self):
        key='renderer/PracticeDashboard/div/children'
        for source in ('{0} payment left · next {1}', '{0} payments left · next {1}'):
            self.check(key,source,'{0} is the number of payments remaining; {1} is the next payment due date')
        self.check(key,'{0} payment{1} left · next {2}','{1} is a plural suffix')
        self.assertIsNone(career_usage.describe({'key':key,'source':'{0} payment{1} left · next {1}'}))
        self.assertIsNone(career_usage.describe({'key':'renderer/Other/div/children','source':'{0} payment left · next {1}'}))

    def test_appearance_and_license(self):
        self.check('renderer/Main game/game data/label','First appearance on {0}','scheduled date')
        self.check('renderer/PracticeDashboard/game data/label','On Probation','not a criminal sentence')
        self.assertIsNone(career_usage.describe({'key':'renderer/TrialView/game data/label','source':'On Probation'}))
        self.assertIsNone(career_usage.describe({'key':'renderer/PracticeDashboard/game data/label','source':'On Probation','context_kind':'shared'}))

    def test_supervisor_and_witness(self):
        self.check('renderer/Main game/game data/message','Cannot negotiate without an approved supervisor ticket.','authorization request')
        key='renderer/Main game/game data witness_question/question'
        self.check(key,'If I put you up, the State may ask what you have heard about {0}.','testify',field_role='Question asked of a witness.')
        self.assertIsNone(career_usage.describe({'key':key,'source':'If I put you up at the hotel, where will you sleep?','field_role':'Question asked of a witness.'}))
        self.assertIsNone(career_usage.describe({'key':key,'source':'If I put you up, the State may ask what you have heard about {0}.'}))

    def test_restoration_and_panel(self):
        key='renderer/CaseWorkspaceView/div/children'
        source='⚠ Plea negotiations are gated while the case is on the restoration or dismissal track.'
        self.check(key,source,'competency to stand trial')
        self.assertIsNone(career_usage.describe({'key':'renderer/Other/div/children','source':source}))
        self.check('renderer/CaseWorkspaceView/component/children','Panel rejected','individual issue')
        self.assertIsNone(career_usage.describe({'key':'renderer/Other/component/children','source':'Panel rejected'}))

    def test_in_person_case_sensitive(self):
        self.check('renderer/CaseWorkspaceView/game data/label','In person','contacting or notifying')
        self.check('renderer/JudgeTemperamentGauge/option/children','In Person','court appearance mode')
        self.assertIsNone(career_usage.describe({'key':'renderer/CaseWorkspaceView/game data/label','source':'In Person'}))

    def test_courtroom_decorum_is_gauge_not_case_status(self):
        for word in ('Courtroom Decorum', 'Orderly', 'Unsettled', 'Tense', 'Chaotic'):
            for field in ('span/children', 'visible status'):
                key='renderer/JudgeTemperamentGauge/'+field
                self.check(key,word,'not whether a case or issue is settled')
        entry={'key':'renderer/JudgeTemperamentGauge/visible status','source':'Unsettled'}
        self.assertEqual(career_usage.expand(entry),'Slightly disorderly')
        self.assertIsNone(career_usage.describe({'key':'renderer/Other/span/children','source':'Unsettled'}))
        self.assertIsNone(career_usage.expand(dict(entry,context_kind='shared')))

    def test_continuance_case_counts_and_status(self):
        key='renderer/PracticeDashboard/span/children'
        entry={'key':key,'source':'At cap {0} / Near {1}'}
        self.assertIn('number of cases at',career_usage.describe(entry))
        self.assertIn('number of cases near',career_usage.describe(entry))
        expanded=career_usage.expand(entry)
        self.assertEqual(expanded.count('{0}'),1);self.assertEqual(expanded.count('{1}'),1)
        self.assertIn('continuance cap',expanded)
        for label in ('At cap ', ' / Near ', 'At Cap', 'Near Cap'):
            self.check(key,label,'Continuance-limit status')
        self.assertIsNone(career_usage.describe({'key':'renderer/Other/span/children','source':'At cap {0} / Near {1}'}))
        self.assertIsNone(career_usage.expand({'key':key,'source':'At cap {0} / Near {1}','context_kind':'shared'}))
        self.check(key,'{0} continuances remaining','Number of continuances remaining')

    def test_license_expansion_is_scoped(self):
        entry={'key':'renderer/PracticeDashboard/game data/label','source':'On Probation'}
        self.assertEqual(career_usage.expand(entry),'On professional disciplinary probation')
        self.assertIn('not a criminal sentence',career_usage.describe(entry))
        self.assertIsNone(career_usage.expand({'key':'renderer/TrialView/game data/label','source':'On Probation'}))
        self.assertIsNone(career_usage.expand(dict(entry,context_kind='shared')))

    def test_shared_fragment_no_role_claim(self):
        value=career_usage.describe({'key':'renderer/Main game/game data/description','source':'{0} for {1}'})
        self.assertIn('unrelated contexts',value)
        self.assertNotIn('Settlement proceeds',value)
        self.assertNotIn('case number',value)

if __name__ == '__main__':unittest.main()
