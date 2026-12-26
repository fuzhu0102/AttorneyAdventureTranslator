import unittest
import meaning_cues


class MeaningTests(unittest.TestCase):
    def test_review_tracks_the_conflicting_slot_not_the_whole_line(self):
        for role, wrong, right, hint in (
            ('minimum required character count', '{0} 分钟', '至少 {0} 字符', '文本长度'),
            ('complete quantity phrase stating the number of criminal charges',
             '案号 {0}', '共 {0}', '案件编号'),
        ):
            binding = {'{0}':role}
            self.assertIn(hint, self.cue('Value {0}', wrong, slot_meanings=binding)['review_check'])
            self.assertNotIn(hint, self.cue('Value {0}', right, slot_meanings=binding).get('review_check',''))
            self.assertNotIn(hint, self.cue('Value {0}', wrong).get('review_check',''))

    def test_plea_time_evidence_calendar_and_advocacy_senses(self):
        cases = [
            ('The judge will take a plea.', '法官接受认罪', 'renderer/ArraignmentOverlay/p/children', '不认罪'),
            ('The exhibit was not received for admissibility.', '证物已收到', 'renderer/TrialView/p/children', '能否采纳'),
            ('{0} on {1} was struck.', '{0}于{1}被击中。', 'renderer/Main game/planner outcome', '事项被取消'),
            ('An hour and a quarter before the hearing.', '听证前半小时', 'renderer/Main game/game data/message', '75分钟'),
            ('Advocacy risk: high', '辩方风险：高', 'renderer/ArraignmentOverlay/span/children', '控方和辩方均可见'),
        ]
        for source, current, key, expected in cases:
            with self.subTest(source=source):
                self.assertIn(expected, self.cue(source, current, key)['review_check'])
                self.assertNotIn('reading', self.cue(source, key=key, context_kind='shared'))
        negatives = [
            ('Take a plea.', 'renderer/Other/p/children'),
            ('The exhibit was received for admissibility.', 'renderer/Other/p/children'),
            ('A package was received.', 'renderer/TrialView/p/children'),
            ('{0} on {1} was struck.', 'renderer/Other/planner outcome'),
            ('A quarter of the class arrived.', 'renderer/Main game/game data/message'),
            ('Advocacy risk: high', 'renderer/Other/span/children'),
        ]
        for source, key in negatives:
            with self.subTest(source=source):
                self.assertNotIn('reading', self.cue(source, key=key))

    def test_release_reporting_and_venue_senses_require_matching_context(self):
        cases = [
            ('Reporting and no-contact order', '报告与禁止接触令',
             'renderer/ArraignmentOverlay/game data/text', {}, '按要求报到'),
            ('The first appearance hearing will set release within 48 hours.', '48小时内必须释放',
             'renderer/CaseWorkspaceView/game data/text', {}, '决定是否释放'),
            ('Use the log button after the hearing.', '查看日志按钮',
             'renderer/ArraignmentOverlay/game data/text', {}, '记入案卷'),
            ('Move to remove', '申请法官回避', 'renderer/VersusApp/game data/options',
             {'field_role': 'Question asks where the case is filed in federal court.'}, '移送的是案件'),
        ]
        for source, current, key, context, expected in cases:
            with self.subTest(source=source):
                result = self.cue(source, current, key, **context)
                self.assertIn(expected, result['review_check'])
                self.assertNotIn('reading', self.cue(source, key=key, context_kind='shared', **context))
        negatives = [
            ('Reporting the news', 'renderer/ArraignmentOverlay/game data/text', {}),
            ('Reporting and no-contact order', 'renderer/Other/game data/text', {}),
            ('Set release date for the product', 'renderer/CaseWorkspaceView/game data/text', {}),
            ('Use the log button', 'renderer/Other/game data/text', {}),
            ('Move to remove', 'renderer/VersusApp/game data/options', {}),
            ('Move to remove', 'renderer/Other/game data/options', {'field_role': 'venue'}),
        ]
        for source, key, context in negatives:
            with self.subTest(source=source, key=key):
                self.assertNotIn('reading', self.cue(source, key=key, **context))

    def test_rest_and_alcohol_limit_senses_are_scoped(self):
        relied = self.cue('The conviction rests on this exhibit.', key='renderer/VersusApp/game data/text')
        self.assertIn('依据', relied['reading'])
        self.assertIn('review_check', self.cue('The conviction rests on this exhibit.', '判决休庭',
                                              key='renderer/VersusApp/game data/text'))
        action = self.cue('Rest the Defense', key='renderer/TrialView/button/children')
        self.assertIn('不再提出证据', action['reading'])
        self.assertIn('review_check', self.cue('Rest the Defense', '辩方休庭',
                                              key='renderer/TrialView/button/children'))
        limit = self.cue('Breath alcohol exceeded the per-se limit.', key='renderer/TrialView/game data/text')
        self.assertIn('酒精检测值的法定阈值', limit['reading'])
        for source, key in [('Take a rest on Sunday.', 'renderer/Main game/game data/text'),
                            ('The rest on Monday was refreshing.', 'renderer/TrialView/game data/text'),
                            ('Rest the Defense', 'renderer/Other/button/children'),
                            ('A per-se limit on parking duration.', 'renderer/TrialView/game data/text')]:
            with self.subTest(source=source, key=key):
                self.assertNotIn('reading', self.cue(source, key=key))
        self.assertNotIn('reading', self.cue('The conviction rests on this exhibit.',
                                             key='renderer/VersusApp/game data/text', context_kind='shared'))

    def test_charge_degree_and_class_require_explicit_nonshared_evidence(self):
        source = 'Criminal Trespass in the Second Degree'
        for severity in ('MISDEMEANOR', 'GROSS_MISDEMEANOR', 'FELONY'):
            with self.subTest(severity=severity):
                reading = self.cue(source, charge_severity=severity)['reading']
                self.assertIn(severity, reading)
                self.assertIn('保留级别', reading)
                self.assertIn('勿把分类添进名称', reading)
                self.assertNotIn('reading', self.cue(source, charge_severity=severity, context_kind='shared'))
        for severity in ('MISDEMEANOR', 'GROSS_MISDEMEANOR'):
            with self.subTest(severity=severity):
                result = self.cue(source, '二级重罪非法侵入', charge_severity=severity)
                self.assertIn('轻重罪类别与游戏数据冲突', result['review_check'])
                self.assertNotIn('review_check', self.cue(source, '二级非法侵入', charge_severity=severity))
        self.assertIn('review_check', self.cue(source, '二级轻罪非法侵入', charge_severity='FELONY'))
        self.assertNotIn('review_check', self.cue(source, '二级重罪非法侵入'))
        self.assertNotIn('reading', self.cue(source, charge_severity='UNKNOWN'))
        self.assertNotIn('review_check', self.cue(source, '二级重罪非法侵入',
                                                   charge_severity='MISDEMEANOR', context_kind='shared'))

    def test_police_referrals_are_scoped_to_prosecutor_intake(self):
        positive = [
            ('Referrals from law enforcement require a conflict check before charges are filed.',
             'renderer/PracticeDashboard/div/children'),
            ('You declined the referral, so there is no case to try. That is a charging decision too.',
             'renderer/PracticeDashboard/div/children'),
            ('{0} referrals are waiting in Intake for a charging decision.',
             'renderer/PracticeDashboard/game data/line'),
            ('{0} referrals waiting{1}',
             'renderer/PracticeDashboard/span intake-referral-count/aria-label'),
            ('Referral Queue', 'renderer/PracticeDashboard/component/title'),
            ('The referrals are waiting', 'renderer/OpeningIntro/game data begin/heading'),
        ]
        for source, key in positive:
            with self.subTest(source=source, key=key):
                self.assertIn('警方移送', self.cue(source, key=key)['reading'])
                self.assertNotIn('reading', self.cue(source, key=key, context_kind='shared'))
        negative = [
            ('Medical referral to a specialist', 'renderer/PracticeDashboard/div/children'),
            ('Private client referral from another attorney', 'renderer/PracticeDashboard/div/children'),
            ('Referral Queue', 'renderer/CaseWorkspaceView/component/title'),
            ('The referrals are waiting', 'renderer/TutorialManager/game data begin/heading'),
            ('{0} referrals waiting{1}', 'renderer/CaseWorkspaceView/span/children'),
        ]
        for source, key in negative:
            with self.subTest(source=source, key=key):
                self.assertNotIn('reading', self.cue(source, key=key))

    def test_witness_impeachment_and_procedural_senses_are_scoped(self):
        self.assertIn('质疑证人', self.cue('Impeach the witness with prior convictions.')['reading'])
        self.assertIn('review_check', self.cue('Impeaching witness credibility', '弹劾证人'))
        for source in ('Impeach the president after a witness testified.', 'Impeach the senator.', 'A witness testified.'):
            self.assertNotIn('reading', self.cue(source))
        for source in ('Pretrial diversion agreement', 'The diversion agreement was signed.'):
            self.assertIn('刑事案件分流', self.cue(source)['reading'])
        for source in ('Diversion of traffic', 'A transfer agreement'):
            self.assertNotIn('reading', self.cue(source))
        self.assertIn('正式询问', self.cue('Order a deposition of the witness.')['reading'])
        for source in ('Order a deposition.', 'Interview the witness.', 'A geological deposition'):
            self.assertNotIn('reading', self.cue(source))

    def test_attachments_follow_slot_semantics_and_preserve_dates(self):
        source = 'Offer extended on {0} for {1}, with hearing on {2}.'
        meanings = {'{0}':'case number or case identifier','{1}':'list of criminal charges','{2}':'hearing date'}
        result = self.cue(source, '于{0}对{1}提出提议，听证定于{2}。', slot_meanings=meanings)
        self.assertIn('{0}', result['review_check'])
        self.assertNotIn('{2} 是', result.get('reading','') + result.get('review_check',''))
        caption = self.cue('Counsel writes on {0}.','律师于{0}写信。',slot_meanings={'{0}':'case caption containing defendant name and optional case number, not a person name or date'})
        self.assertIn('案名',caption['review_check'])
        date = self.cue('Hearing is on {0}.','听证定于{0}。',slot_meanings={'{0}':'hearing date'})
        self.assertNotIn('review_check',date)
        self.assertNotIn('reading',date)

    def test_optional_actions_and_mandatory_are_distinct(self):
        key='renderer/VersusApp/game data/options'
        optional=self.cue('Object within two days or let the ruling stand.','必须在两日内提出异议。',key)
        self.assertIn('review_check',optional)
        mandatory=self.cue('You must object within two days or let the ruling stand.','必须在两日内提出异议。',key)
        self.assertNotIn('review_check',mandatory)
        self.assertNotIn('reading',self.cue('Let the clerk know.',key=key))

    def test_gross_misdemeanor_and_career_practice_scope(self):
        self.assertIn('reading',self.cue('Gross misdemeanor'))
        self.assertNotIn('reading',self.cue('Gross negligence'))
        self.assertNotIn('reading',self.cue('Misdemeanor'))
        key='renderer/TutorialWelcomeScreen/div/children'
        self.assertIn('reading',self.cue('Continue into practice with or without the tutorial.',key=key))
        self.assertNotIn('reading',self.cue('Continue into practice exam.',key=key))
        self.assertNotIn('reading',self.cue('Continue into practice with or without the tutorial.',key='renderer/VersusApp/div/children'))

    def test_outcome_requires_evidence_from_the_same_label(self):
        import field_usage
        for label, result, expected in [('Plea struck', 'accepted', 'reached'), ('Plea rejected', 'rejected', 'rejected')]:
            e = {'source':label,'key':'renderer/Main game/span/children'}
            self.assertIsNone(field_usage.clarify_legal_source(e,'zh-CN'))
            e['field_role'] = 'Visible outcome label for the recorded result: plea ' + result + '.'
            self.assertIn(expected, field_usage.clarify_legal_source(e,'zh-CN'))
            self.assertIsNone(field_usage.clarify_legal_source(e,'en'))
            self.assertIsNone(field_usage.clarify_legal_source(dict(e, context_kind='shared'),'zh-CN'))

    def test_procedural_meanings_stay_with_their_sources(self):
        self.assertNotIn('reading', self.cue('Mint'))
        self.assertIn('reading', self.cue('Mint', field_role='A selectable visual color or tone, not a material.'))
        for status, label in [('accepted', 'Plea struck'), ('rejected', 'Plea rejected')]:
            evidence = 'Visible outcome label for the recorded result: plea ' + status + '.'
            self.assertIn('review_check', self.cue(label, '抗辩被驳回',field_role=evidence))
            self.assertNotIn('reading', self.cue(label))
        self.assertIn('reading', self.cue('Immigration risks for aggravated felonies'))
        self.assertNotIn('reading', self.cue('Felony sentencing'))
        key = 'renderer/TutorialManager/game data practice_tab/title'
        self.assertIn('review_check', self.cue('Practice: discipline and burnout','练习与自律',key))
        self.assertNotIn('reading', self.cue('Organization and discipline',key=key))
        self.assertNotIn('reading', self.cue('Print the array'))
        self.assertNotIn('reading', self.cue('A plain error in typing'))

    def test_field_role_and_boundary(self):
        for source, current in [('Police welfare check', '福利检查'),
                                ('competency proceedings', '刑事责任能力程序'),
                                ('supervising lawyer under APR 9', '4月9日'),
                                ('officer interviews are arranged through the prosecutor', '警方询问')]:
            self.assertIn('review_check', self.cue(source, current))
        for source in ('An attorney competency hearing', 'professional competency proceedings',
                       'A check for welfare benefits', 'A license restoration track',
                       'The lottery on APR 9', '2 of his prior convictions were reversed.'):
            self.assertNotIn('reading', self.cue(source))
        check = self.cue('prove {0}', '证明{0}项',slot_meanings={'{0}':'applicable standard of proof, not a criminal charge'})
        self.assertNotIn('review_check', check)

    def cue(self, source, current='', key='renderer/Main game/game data/message', *,
            glossary='', review=True, chinese=True, **data):
        row = {'source':source}
        entry = dict(source=source, key=key, translation=current, **data)
        meaning_cues.apply(row, entry, review=review, chinese=chinese, glossary=glossary)
        return row

    def test_senses_not_global_replacements(self):
        for source in ('The defense offers it.', 'A civil settlement offer.',
                       'The bank offers a loan.', 'An offer of proof by the defense.',
                       'Probation after sentencing.', 'DOL employment data.',
                       'A couple walked in.', 'Continued detention', 'File this in May.'):
            self.assertNotIn('reading', self.cue(source))
        self.assertIn('reading', self.cue('DOL hearing?',key='renderer/VersusApp/game data license/prompt'))
        self.assertIn('reading', self.cue('Plea offer expired'))
        self.assertNotIn('reading', self.cue('Plea offer expired', glossary='plea offer = X'))
        self.assertNotIn('reading', self.cue('Plea offer expired', context_kind='shared'))
        self.assertIn('reading', self.cue('An advocate sat in.',field_role='Visible event type: witness interview completed.'))

    def test_review_risk_depends_on_current_and_context(self):
        s = 'Could any rational juror find every element?'
        self.assertIn('review_check',self.cue(s,'是否所有陪审员都能认定？'))
        self.assertNotIn('review_check',self.cue(s,'是否有理性陪审员能认定所有要件？'))
        for kwargs in [dict(review=False),dict(chinese=False)]:
            self.assertNotIn('review_check',self.cue(s,'是否所有陪审员都能认定？',**kwargs))
        for role,problem in [('charge name', True),('number of charges',False)]:
            cue=self.cue('Facing {0} charges','面临{0}项指控',slot_meanings={'{0}':role})
            self.assertEqual('review_check' in cue,problem)
        self.assertNotIn('review_check',self.cue('A defense request?','要提出申请吗？'))
