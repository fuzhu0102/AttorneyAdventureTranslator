import unittest
import translation_checks as checks


class TranslationChecksTests(unittest.TestCase):
    def test_discovery_deadline_avoids_duplicate_preposition(self):
        meaning={'{0}':'discovery deadline phrase, including its own time preposition; not a bare date'}
        source='The State will provide discovery {0}.'
        self.assertIn('时间介词',checks.validate(source,'控方将在{0}提供开示。','zh-CN',meaning))
        self.assertIsNone(checks.validate(source,'控方将{0}提供开示。','zh-CN',meaning))
        self.assertIsNone(checks.validate('The State will provide discovery by {0}.','控方将在{0}提供开示。','zh-CN',meaning))
        self.assertIsNone(checks.validate(source,'控方将在{0}提供开示。','en',meaning))
        self.assertIsNone(checks.validate(source,'控方将在{0}提供开示。','zh-CN',{}))

    def test_only_reject_incompatible_typed_variables(self):
        for role, wrong, good in [
            ('criminal charge name', '面临{0}项指控', '面临{0}指控'),
            ('level of public interest', '{0}项公共利益', '公众关注度为{0}'),
            ('optional complete sentence', '已改期至{0}', '已改期。{0}'),
            ('applicable standard of proof', '证明{0}的每项要件', '按{0}的标准证明每项要件'),
            ('applicable standard of proof', '就{0}中的每一项要件', '达到{0}的证明标准'),
        ]:
            with self.subTest(role=role):
                self.assertTrue(checks.validate('x {0}', wrong, 'zh-CN', {'{0}': role}))
                self.assertIsNone(checks.validate('x {0}', good, 'zh-CN', {'{0}': role}))
                self.assertIsNone(checks.validate('x {0}', wrong, 'zh-CN', {'{0}': 'count'}))
                self.assertIsNone(checks.validate('x {0}', wrong, 'en', {'{0}': role}))

    def test_reject_explicit_dates_only_for_verified_reference_slots(self):
        source = 'On {0}, {1}; hearing date {2}; person {3}.'
        meanings = {'{0}':'case number or case identifier','{1}':'list of criminal charges',
                    '{2}':'hearing date','{3}':'defendant name'}
        bad = ['动议已于{0}撤回。','提议已于{1}提出。','案号日期为{0}。',
               '提交时间为{1}。','听证定于{0}。','材料已于{0}正式送达。']
        for text in bad:
            with self.subTest(text=text):
                self.assertIn('不是日期',checks.validate(source,text,'zh-CN',meanings))
                self.assertIsNone(checks.validate(source,text,'en',meanings))
                self.assertIsNone(checks.validate(source,text,'zh-CN',{}))
        good = ['{0}案中已提出{1}，听证定于{2}。','关于{0}，已提交{1}。',
                '基于{1}提出动议。','已于{0}案中提出动议。','动议于{0}提出。',
                '在{0}提出指控。','日期为{2}，被告为{3}。',
                '案号{0}，罪名{1}，庭期{2}。']
        for text in good:
            with self.subTest(text=text): self.assertIsNone(checks.validate(source,text,'zh-CN',meanings))
        caption={'{0}':'case caption containing defendant name and optional case number, not a person name or date'}
        self.assertIsNotNone(checks.validate('On {0}','已于{0}提出动议。','zh',caption))
        self.assertIsNone(checks.validate('On {0}','就{0}提出动议。','zh',caption))
        self.assertIsNone(checks.validate('On {0}','已于{0}提出动议。','zh',{'{0}':'unknown'}))
        self.assertIsNone(checks.validate('On {1}','已于{0}提出动议。','zh',caption))

    def test_reversals_and_correct_rulings(self):
        bad = [('Overruled. Counsel may continue.', '反对成立。律师继续。'),
               ('Overruled!', '异议有效。'), ('Sustained. Rephrase.', '异议不成立。请重新提问。'),
               ('Sustained.', '驳回异议。')]
        for source, translated in bad:
            with self.subTest(source=source, translated=translated):
                self.assertIsNotNone(checks.validate(source, translated, 'zh-CN'))
        good = [('Overruled.', '异议不成立。'), ('Overruled.', '驳回异议。'),
                ('Sustained.', '异议成立。'), ('Sustained.', '反对有效。'),
                ('Overruled.', '裁定驳回。'), ('Sustained.', '裁定成立。'),
                ('Overruled.', '异议不成立。另一个反对成立。'),
                ('Sustained.', '异议未被驳回。'),
                ('The objection was overruled.', '反对成立。')]
        for source, translated in good:
            with self.subTest(source=source, translated=translated):
                self.assertIsNone(checks.validate(source, translated, 'zh-CN'))
        self.assertIsNone(checks.validate('Overruled.', '反对成立。', 'en'))

    def test_duplicate_long_condition_only(self):
        source='Conditions:\n- If the defense requests, the State will not oppose the lower limit.\n- Other condition.'
        line='  - 若辩方请求，控方不反对幅度下限（21 个月）'
        self.assertIsNotNone(checks.validate(source, '条件：\n'+line+'\n'+line+'\n其他条件。', 'zh-CN'))
        self.assertIsNone(checks.validate(source, '条件：\n'+line+'\n其他条件。', 'zh-CN'))
        self.assertIsNone(checks.validate('First line\nFirst line', line+'\n'+line, 'zh-CN'))
        self.assertIsNone(checks.validate(source, '如果你愿意，行。\n如果你愿意，行。', 'zh-CN'))
        self.assertIsNone(checks.validate(source, '证人：如果你不愿意，那么我们就不必继续进行下去了。\n证人：如果你不愿意，那么我们就不必继续进行下去了。', 'zh-CN'))
        self.assertIsNone(checks.validate(source, '若价格达到指定限额，    请按照相应的表格字段填写信息。\n若价格达到指定限额，    请按照相应的表格字段填写信息。', 'zh-CN'))

if __name__ == '__main__':
    unittest.main()
