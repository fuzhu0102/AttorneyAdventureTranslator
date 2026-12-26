import json
import unittest
import engine
import field_usage


class PracticeUsageTests(unittest.TestCase):
    def check(self, key, source, expected, **extra):
        value=field_usage.describe(dict(key=key,source=source,**extra))
        self.assertIsNotNone(value)
        self.assertIn(expected,value)

    def prompt_rows(self, entries, *, mode, target='zh-CN', custom=False):
        config = ({'review_prompt': 'CUSTOM {text}'} if mode == 'suggestions' else {'prompt': 'CUSTOM {text}'}) if custom else {}
        rendered = engine._llm_text(entries, config, target, mode)
        first = rendered.index('"id": ' + json.dumps(entries[0]['id']))
        start = rendered.rfind('[', 0, first)
        return json.JSONDecoder().raw_decode(rendered[start:])[0], rendered

    def test_planner_urgency_is_inline_per_row(self):
        values=[('High pressure','最高档'),('Elevated','中间档'),('Custody pressure','因当事人在押，协商更紧迫')]
        entries=[{'id':str(i),'source':source,'key':'renderer/PracticeDashboard/span/children','translation':'旧译'} for i,(source,_) in enumerate(values)]
        for mode in ('context','suggestions'):
            with self.subTest(mode=mode):
                rows,_=self.prompt_rows(entries,mode=mode)
                for row, (_,level) in zip(rows,values):
                    self.assertIn(level,row['usage'])
                    for _,other in values:
                        if other != level:self.assertNotIn(other,row['usage'])
                    self.assertEqual(row['usage'],field_usage.planner_reading(entries[int(row['id'])],'zh-CN'))

    def test_referral_inline_placeholders_are_specific(self):
        key='renderer/Main game/referral summary'
        singular='{0} suspect is held on a referral waiting in Intake. File charges or release by {1}, or the jail releases them uncharged.'
        plural='{0} suspects are held on a referral waiting in Intake. File charges or release by {1}, or the jail releases them uncharged. {2} more referrals are waiting.'
        entries=[{'id':'a','source':singular,'key':key,'translation':'旧译'}, {'id':'b','source':plural,'key':key,'translation':'旧译'}]
        for mode in ('context','suggestions'):
            with self.subTest(mode=mode):
                rows,_=self.prompt_rows(entries,mode=mode)
                for row in rows:
                    self.assertIn('{0}',row['usage']);self.assertIn('{1}',row['usage'])
                    self.assertIn('看守所会放人',row['usage'])
                self.assertNotIn('{2}',rows[0]['usage'])
                self.assertIn('{2}是另外待处理的案件数',rows[1]['usage'])

    def test_planner_reading_does_not_change_english_custom_or_music(self):
        entry={'id':'a','source':'High pressure','key':'renderer/PracticeDashboard/span/children','translation':'旧译'}
        music={'id':'b','source':'High Pressure','key':'renderer/Main game/game data/title','field_role':'Audio track title.','translation':'旧译'}
        self.assertIsNone(field_usage.planner_reading(entry,'en'))
        self.assertIsNone(field_usage.planner_reading(music,'zh-CN'))
        for mode in ('context','suggestions'):
            with self.subTest(mode=mode):
                english,_=self.prompt_rows([entry,music],mode=mode,target='en')
                self.assertEqual(english[0]['usage'],field_usage.describe(entry))
                self.assertEqual(english[1]['usage'],'Audio track title.')
                self.assertNotIn('任务紧迫程度',english[0]['usage'])
                chinese,_=self.prompt_rows([entry,music],mode=mode)
                self.assertIn('任务紧迫程度',chinese[0]['usage']);self.assertEqual(chinese[1]['usage'],'Audio track title.')
                custom,text=self.prompt_rows([entry,music],mode=mode,custom=True)
                self.assertNotIn('任务紧迫程度',text)
                self.assertNotIn('任务紧迫程度',custom[0].get('usage',''))

    def test_referral_unpack_preserves_source_and_tokens(self):
        sources = [
            '{0} suspect is held on a referral waiting in Intake. File charges or release by {1}, or the jail releases them uncharged.',
            '{0} suspects are held on a referral waiting in Intake. File charges or release by {1}, or the jail releases them uncharged. {2} more referrals are waiting.',
        ]
        for mode in ('context', 'suggestions'):
            for source in sources:
                entry={'id':'a','source':source,'translation':'旧译','key':'renderer/Main game/referral summary','placeholders':['{0}','{1}','{2}']}
                with self.subTest(mode=mode,source=source):
                    rows,_=self.prompt_rows([entry],mode=mode)
                    row=rows[0]
                    self.assertEqual(row['original_source'],source)
                    self.assertEqual(row['source'],field_usage.unpack_referral(entry))
                    self.assertIn('{0}',row['source']);self.assertIn('{1}',row['source'])
                    self.assertEqual('{2}' in row['source'],'{2}' in source)
                    for token in ('{0}','{1}','{2}'):
                        self.assertEqual(row['source'].count(token),source.count(token))
                    self.assertEqual(row['placeholders'],[token for token in ('{0}','{1}','{2}') if token in source])
                    custom,_=self.prompt_rows([entry],mode=mode,custom=True)
                    self.assertEqual(custom[0]['source'],source)
                    self.assertNotIn('original_source',custom[0])
                    config={'glossary':'referral=用户术语'}
                    rendered=engine._llm_text([entry],config,'zh-CN',mode)
                    pos=rendered.index('"id": "a"');row=json.JSONDecoder().raw_decode(rendered[rendered.rfind('[',0,pos):])[0][0]
                    self.assertEqual(row['source'],source)
                    self.assertNotIn('original_source',row)
                    other=dict(entry,key='renderer/Other/game data/line')
                    rows,_=self.prompt_rows([other],mode=mode)
                    self.assertEqual(rows[0]['source'],source)
                    self.assertNotIn('original_source',rows[0])

    def test_recovery_and_capacity_scoped(self):
        for key,source in [('renderer/PracticeDashboard/p/children','No recovery blocks scheduled yet.'),
            ('renderer/PracticeDashboard/div/children','Recovery Blocks'),
            ('renderer/PracticeDashboard/button schedule-recovery-1h-btn/children','Schedule 1h recovery')]:
            self.check(key,source,'wellbeing')
        self.check('renderer/Main game/visible status','No recovery blocks scheduled.','wellbeing')
        self.check('renderer/PracticeDashboard/div/children','Wellness Capacity','hours')
        self.assertIsNone(field_usage.describe({'key':'renderer/Other/div/children','source':'Recovery Blocks'}))
        self.assertIsNone(field_usage.describe({'key':'renderer/PracticeDashboard/p/children','source':'Recovery Blocks','context_kind':'shared'}))

    def test_career_practice_not_all_practice(self):
        self.check('renderer/PracticeDashboard/component/label','Days Practiced','legal career')
        self.check('renderer/Main game/visible status','Days practiced','legal career')
        self.check('renderer/PracticeDashboard/div/children','Enable Practice V2 and assign active cases to surface pacing insights.','case-management')
        self.check('renderer/Main game/game data/subtitle','Fresh practice, full tutorial support','new legal career')
        value=field_usage.describe({'key':'renderer/LawSchoolDashboard/game data exam_ethics_mpre/title','source':'MPRE (Practice)'})
        self.assertFalse(value and 'not a training exercise' in value)

    def test_contact_date_and_elapsed_days(self):
        self.check('renderer/PracticeDashboard/div/children',' · Met {0}','date this person was first met')
        self.check('renderer/PracticeDashboard/span/children','{0}d ago','days since the last contact')
        self.assertIsNone(field_usage.describe({'key':'renderer/Other/span/children','source':'{0}d ago'}))
        self.assertIsNone(field_usage.describe({'key':'renderer/PracticeDashboard/span/children','source':'{0}d ago','context_kind':'shared'}))

    def test_referrals_and_custody(self):
        self.check('renderer/Main game/referral summary','{0} suspect is held on a referral waiting in Intake.','not physically in the intake office')
        self.check('renderer/PracticeDashboard/game data/line','{0} referral is waiting in Intake for a charging decision.','not people detained',context_kind='shared')
        self.check('renderer/PracticeDashboard/span intake-referral-count/aria-label','{0} referral waiting{1}','detained suspects')
        self.check('renderer/PracticeDashboard/component/children','Open Intake','does not itself accept',context_kind='shared')
        self.check('renderer/Main game/planner action','REVIEW REFERRALS','police case referrals')
        self.assertIsNone(field_usage.describe({'key':'renderer/Other/component/children','source':'Open Intake'}))

    def test_review_referrals_details(self):
        root='renderer/Main game/game data review-referrals/'
        self.check(root+'title','Charging Decision Due','not yet made')
        self.check(root+'title','Referrals Waiting','counts referrals')
        text='{0} suspects are held on a referral waiting in Intake. File charges or release by {1}, or the jail releases them uncharged.{2}'
        self.check(root+'detail',text,'not additional detained suspects')
        self.check(root+'detail',text,'releases them without charge')
        dynamic = text.replace('{2}', '{3}').replace('{1}', '{2}').replace('suspects are', '{1}')
        self.check(root+'detail',dynamic,'{3} is a separate suffix')
        self.check(root+'detail',dynamic,'Intake tab')
        self.check(root+'detail','{0} referrals are waiting in Intake for a charging decision.','without assuming detention')
        self.assertIsNone(field_usage.describe({'key':'renderer/Other/title','source':'Charging Decision Due'}))
        value=field_usage.describe({'key':'renderer/PracticeDashboard/span/children','source':'High pressure'})
        self.assertNotIn('Custody pressure',value)

    def test_career_results_and_reputation(self):
        for source in ('Wins','Losses'):
            self.check('renderer/PracticeDashboard/p/children',source,'case outcomes')
        self.check('renderer/PracticeDashboard/span/children','Case Record','litigation results')
        self.check('renderer/PracticeDashboard/span/children','Overall standing','0–100')
        self.assertIsNone(field_usage.describe({'key':'renderer/Other/p/children','source':'Wins'}))
        self.assertIsNone(field_usage.describe({'key':'renderer/PracticeDashboard/p/children','source':'Wins','context_kind':'shared'}))

    def test_exact_pressure_case_and_location(self):
        for text in ('High pressure','Elevated','Custody pressure'):
            self.check('renderer/PracticeDashboard/span/children',text,'urgency or priority')
        self.assertIsNone(field_usage.describe({'key':'renderer/PracticeDashboard/span/children','source':'High Pressure'}))
        self.assertIsNone(field_usage.describe({'key':'renderer/Other/span/children','source':'High pressure'}))

if __name__=='__main__':unittest.main()
