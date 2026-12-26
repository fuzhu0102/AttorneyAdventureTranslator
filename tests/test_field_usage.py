import copy
import json
import unittest

import engine
import field_usage
import messages
import prompt_profiles


class FieldUsageTests(unittest.TestCase):
    def test_evidence_found_and_disclosed_are_separate_metrics(self):
        for path, source, expected in (
            ('kanban evidence discovered percentage', 'Discovery', '已发现'),
            ('span/children', 'Case Discovery', '已发现'),
            ('game data/label', 'Discovery {0}%', '已发现'),
            ('game data/label', 'Disclosed {0}%', '已向辩方移交'),
            ('p/children', 'No discovery packets received yet.', '控辩共用'),
        ):
            item = dict(key='renderer/CaseWorkspaceView/' + path, source=source)
            self.assertIn(expected, field_usage.planner_reading(item, 'zh-CN'))
            self.assertIsNone(field_usage.planner_reading(item, 'fr'))
        general = dict(key='renderer/CaseWorkspaceView/component/children', source='Discovery')
        self.assertIsNone(field_usage.planner_reading(general, 'zh-CN'))

    def test_discovery_procedure_reading_tracks_slot_and_outcome(self):
        key='renderer/ArraignmentOverlay/game data/text'
        phrase={'key':key,'source':'The State will provide discovery {0}.', 'slot_meanings':{'{0}':'discovery deadline phrase'}}
        self.assertIn('前面别再加“在”',field_usage.planner_reading(phrase,'zh-CN'))
        result={'key':key,'source':'The court notes it. {0}, so that meets it.', 'slot_meanings':{'{0}':'complete sentence explaining the discovery deadline'}}
        self.assertIn('尚未交付',field_usage.planner_reading(result,'zh-CN'))
        self.assertIn('已先交部分',field_usage.planner_reading(dict(result,source='The court notes it. {0}.'),'zh-CN'))
        for entry in (phrase,result):
            self.assertIsNone(field_usage.planner_reading(dict(entry,context_kind='shared'),'zh-CN'))
            self.assertIsNone(field_usage.planner_reading(dict(entry,key='renderer/Other/game data/text'),'zh-CN'))
            self.assertIsNone(field_usage.planner_reading(entry,'en'))
            self.assertIsNone(field_usage.planner_reading(dict(entry,slot_meanings={}), 'zh-CN'))

    def test_visible_lists_and_first_appearance_readings_are_scoped(self):
        key = 'renderer/career/report display'
        cases = [
            ('Wellness warnings', 'Time to rest.', ('工作量', '身心状态')),
            ('Testimony advice', 'You may testify.', ('被告', '作证', 'case 指控方的论证', '不等于有无指控')),
            ('Closing argument errors', 'Burden rests with the State.', ('法官', '举证责任')),
            ('Discovery court remarks', 'The motion was served.', ('法官', '送达文书')),
            ('Career • first appearance • court reasons', 'The State requests detention.', ('法官', '控方', '法院认定')),
            ('Career • first appearance • release conditions', 'No contact.', ('释放条件', '不得做什么')),
            ('Career • first appearance • outcome', 'Held pending bond', ('保释金', '仍在押')),
            ('Career • first appearance • release conditions', 'civil standby', ('被告取回物品', '执法人员', '第三方')),
            ('Career • first appearance • court reasons', 'personal recognizance', ('本人具结', '无需第三人担保')),
            ('Career • first appearance • court reasons', 'presumption of release', ('未推翻释放推定', '条号')),
        ]
        for context, source, expected in cases:
            with self.subTest(context=context, source=source):
                entry = {'key': key, 'context': context, 'source': source}
                result = field_usage.planner_reading(entry, 'zh-CN')
                for phrase in expected:
                    self.assertIn(phrase, result)
                self.assertIsNone(field_usage.planner_reading({**entry, 'context_kind': 'shared'}, 'zh-CN'))
                self.assertIsNone(field_usage.planner_reading({**entry, 'key': 'renderer/Other'}, 'zh-CN'))
                self.assertIsNone(field_usage.planner_reading(entry, 'en-US'))
        self.assertIsNone(field_usage.planner_reading(
            {'key': key, 'context': 'Unrelated list', 'source': 'Held pending bond'}, 'zh-CN'))

    def test_daily_report_planner_and_end_day_are_scoped(self):
        cases = [
            ('renderer/Main game/day report next heading', 'Next up', ('下一项待办', '没有翻页')),
            ('renderer/Main game/visible status', 'Missed in court', ('日报分栏', '错过')),
            ('renderer/Main game/visible status', 'What it cost you', ('不利后果', '财务收支另列')),
            ('renderer/Main game/visible status', 'What your work produced', ('工作成果',)),
            ('renderer/Main game/visible status', 'New on the docket', ('警方移送', '不一定有开庭')),
            ('renderer/Main game/visible status', 'Money', ('本日收支',)),
            ('renderer/Main game/game data/message', 'Planner action: {0}', ('日程表', '已执行')),
            ('renderer/Main game/game data/message', 'Incident referral {0}: {1} — {2}', ('检方移送', '尚未决定是否起诉')),
            ('renderer/Main game/button end-day-button/title', 'End day', ('确认框', '下一天')),
            ('renderer/Main game/component end-day-confirm-button/children', 'Confirm and end day', ('确认执行', '推进日期')),
        ]
        for key, source, expected in cases:
            with self.subTest(source=source):
                entry = {'key': key, 'source': source}
                result = field_usage.planner_reading(entry, 'zh-CN')
                for phrase in expected:
                    self.assertIn(phrase, result)
                self.assertIsNone(field_usage.planner_reading({**entry, 'context_kind': 'shared'}, 'zh-CN'))
                self.assertIsNone(field_usage.planner_reading({**entry, 'key': 'renderer/Other'}, 'zh-CN'))
                self.assertIsNone(field_usage.planner_reading(entry, 'en-US'))
        for source in ('A court docket', 'What it cost the customer', 'New on the calendar'):
            with self.subTest(source=source):
                self.assertIsNone(field_usage.planner_reading(
                    {'key': 'renderer/Main game/visible status', 'source': source}, 'zh-CN'))
        for source in ('Medical referral to a specialist', 'Private client referral', 'Planner available'):
            with self.subTest(source=source):
                self.assertIsNone(field_usage.planner_reading(
                    {'key': 'renderer/Main game/game data/message', 'source': source}, 'zh-CN'))

    def test_monthly_statement_and_intake_count_readings_are_scoped(self):
        cases = [
            ('renderer/PracticeDashboard/span/title',
             'Unpaid when this statement was taken (2026-12-01)', ('报表', '未付', '日期')),
            ('renderer/PracticeDashboard/span/children', '{0} default', ('违约', '债务笔数', '不是累计次数')),
            ('renderer/PracticeDashboard/span/children', '{0} unpaid', ('尚未支付', '账单数量')),
            ('renderer/PracticeDashboard/span intake-referral-count/aria-label',
             '{0} referrals waiting{1}', ('待处理', '移送案件数', '在押人数')),
        ]
        for key, source, expected in cases:
            with self.subTest(source=source):
                entry = {'key': key, 'source': source}
                result = field_usage.planner_reading(entry, 'zh-CN')
                for phrase in expected:
                    self.assertIn(phrase, result)
                self.assertIsNone(field_usage.planner_reading({**entry, 'context_kind': 'shared'}, 'zh-CN'))
                self.assertIsNone(field_usage.planner_reading({**entry, 'key': 'renderer/Other/span/children'}, 'zh-CN'))
                self.assertIsNone(field_usage.planner_reading(entry, 'en-US'))
        for source in ('{0} defaults', '{0} paid', 'Other unpaid account'):
            with self.subTest(source=source):
                self.assertIsNone(field_usage.planner_reading(
                    {'key': 'renderer/PracticeDashboard/span/children', 'source': source}, 'zh-CN'))
        self.assertIsNone(field_usage.planner_reading(
            {'key': 'renderer/PracticeDashboard/span/title', 'source': 'Unpaid invoices today'}, 'zh-CN'))

    def test_win_streak_role_with_and_without_judge(self):
        key = 'renderer/Main game/event message'
        source = 'Win streak of {0} ended in {1}'
        entry = {'key': key, 'source': source}
        plain = field_usage.planner_reading(entry, 'zh-CN')
        self.assertIn('{0} 是连续获胜的案件数', plain)
        self.assertIn('{1} 是终结连胜的案号', plain)
        self.assertNotIn('{2}', plain)
        with_judge = field_usage.planner_reading(dict(entry, source=source + ' before {2}'), 'zh-CN')
        self.assertIn('{2} 是审理该案的法官', with_judge)
        self.assertIsNone(field_usage.planner_reading(dict(entry, context_kind='shared'), 'zh-CN'))
        self.assertIsNone(field_usage.planner_reading(dict(entry, key='renderer/Other'), 'zh-CN'))
        self.assertIsNone(field_usage.planner_reading(dict(entry, source='A winning streak'), 'zh-CN'))
        self.assertIsNone(field_usage.planner_reading(entry, 'en'))

    def test_planner_reading_scopes_interviews_and_acceptance(self):
        cases = [
            ('renderer/Main game/visible sentence/text', '{0} of {1} witness interviews booked on {2}: {3}', ('{0} 已预约', '{1} 是总数', '{2} 是案号', '{3}')),
            ('renderer/Main game/visible sentence/text', '{0} Each planned action books one more interview.', ('预约进度', '每安排一次')),
            ('renderer/career/report display', '{0} witness interview to book on {1}', ('{0} 是待预约次数', '{1} 是案号')),
            ('renderer/career/report display', '{0} witness interviews to book on {1}', ('{0} 是待预约次数', '{1} 是案号')),
            ('renderer/JudgeTemperamentGauge/game data support_docs/label', 'Program acceptances', ('项目同意接收', '证明材料')),
        ]
        for key, source, expected in cases:
            with self.subTest(source=source):
                entry = {'key': key, 'source': source}
                result = field_usage.planner_reading(entry, 'zh-CN')
                for phrase in expected:
                    self.assertIn(phrase, result)
                self.assertIsNone(field_usage.planner_reading({**entry, 'context_kind': 'shared'}, 'zh-CN'))
                self.assertIsNone(field_usage.planner_reading({**entry, 'key': 'renderer/Other'}, 'zh-CN'))
                self.assertIsNone(field_usage.planner_reading(entry, 'en-US'))

    def test_field_and_source_are_both_scoped(self):
        prefix = 'renderer/VersusApp/'
        cases = [
            ('visible data/display property', 'Produced', 'Discovery status'),
            ('visible data/display property', 'Not produced', 'Discovery status'),
            ('visible enum/role', 'lay', 'Witness capacity'),
            ('visible enum/role', 'officer', 'Witness capacity'),
            ('visible data/juror occupation', 'Line cook', "juror's day job"),
            ('visible data/display lookup', 'The State', 'prosecuting party'),
        ]
        for field, source, expected in cases:
            with self.subTest(field=field, source=source):
                self.assertIn(expected, field_usage.describe({'key': prefix + field, 'source': source}))
                self.assertIsNone(field_usage.describe({'key': 'renderer/Other/' + field, 'source': source}))
        self.assertIsNone(field_usage.describe({'key': prefix + 'visible data/display property', 'source': 'Other'}))
        self.assertIsNone(field_usage.describe({'key': prefix + 'visible data/display lookup', 'source': 'Other'}))
        self.assertIsNone(field_usage.describe({'source': 'Produced'}))

    def test_usage_is_per_entry_across_request_modes(self):
        rows = [dict(id='a', source='Produced', key='renderer/VersusApp/visible data/display property', translation='old'),
                dict(id='b', source='Produced', key='renderer/Other/visible data/display property', translation='old')]
        for mode in ('quick', 'context', 'suggestions'):
            with self.subTest(mode=mode):
                text = engine._llm_text(rows, {'prompt': '{text}', 'review_prompt': '{text}'}, 'zh-CN', mode)
                self.assertEqual(text.count('Discovery status of an exhibit'), 1)
                self.assertIn('"id": "a"', text)
                self.assertIn('"id": "b"', text)

    def test_builtin_migration_and_custom_preservation(self):
        for prompt, review in ((engine.V016_PROMPT, engine.V016_REVIEW_PROMPT),
                               (messages.V016_PROMPT_EN, messages.V016_REVIEW_PROMPT_EN),
                               (engine.LEGACY_DEFAULT_PROMPT, engine.LEGACY_DEFAULT_REVIEW_PROMPT),
                               (messages.LEGACY_DEFAULT_PROMPT_EN, messages.LEGACY_DEFAULT_REVIEW_PROMPT_EN)):
            with self.subTest(prompt=prompt[:20]):
                original = {'active_profile': 'model', 'profiles': {'model': {'prompt': prompt, 'review_prompt': review, 'protected_key': 'opaque'}}}
                before = copy.deepcopy(original)
                migrated = prompt_profiles.migrate(original)
                selected = migrated['prompt_profiles'][migrated['active_prompt_profile']]
                self.assertEqual(selected['prompt'], engine.DEFAULT_PROMPT)
                self.assertEqual(selected['review_prompt'], engine.DEFAULT_REVIEW_PROMPT)
                self.assertEqual(original, before)
                self.assertEqual(migrated['profiles']['model']['protected_key'], 'opaque')
                self.assertEqual(prompt_profiles.migrate(migrated), migrated)
        custom = engine.V016_PROMPT + '\nCustom instruction.'
        result = prompt_profiles.migrate({'profiles': {'m': {'prompt': custom, 'review_prompt': 'custom review'}}})
        profile = result['prompt_profiles'][result['active_prompt_profile']]
        self.assertEqual(profile['prompt'], custom)
        self.assertEqual(profile['review_prompt'], 'custom review')

    def test_witness_role_usage_is_scoped_to_office(self):
        key = 'renderer/career/witness prep role'
        recorder = field_usage.describe({'key': key, 'source': 'Deputy County Recorder'})
        other = field_usage.describe({'key': key, 'source': 'Deputy Sheriff'})
        self.assertIn('witness role', recorder.lower())
        self.assertIn('subordinate officeholder', recorder)
        self.assertIn('registers documents and liens', recorder)
        self.assertNotIn('county recorder', other.lower())
        self.assertIn('military ranks', other)
        first = field_usage.describe({'key': 'renderer/career/report display', 'source': 'Test', 'context': 'Career • first appearance notice'})
        self.assertIn('until this hearing, not until trial', first)

    def test_async_submission_carries_only_matching_field_usage(self):
        from threading import Event
        from unittest.mock import patch
        import tempfile
        import batch_jobs
        from test_batch_jobs import FakeAPI, FakeProject
        for mode in ('quick', 'context'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as root, patch.object(batch_jobs, 'BatchAPI', FakeAPI):
                project = FakeProject(root)
                project.entries[0].update(source='Produced', key='renderer/VersusApp/visible data/display property')
                project.entries[1].update(source='Produced', key='renderer/Other/visible data/display property')
                config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test', 'batch_size': 2, 'mode': mode, 'context_depth': 0}
                batch_jobs.run(project, config, False, Event(), lambda *args: None)
                contents = [r['body']['messages'][1]['content'] for r in FakeAPI.requests]
                self.assertEqual(sum(c.count('Discovery status of an exhibit') for c in contents), 1)
