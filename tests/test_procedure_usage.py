import json
import unittest
import engine
import field_usage


class ProcedureUsageTests(unittest.TestCase):
    def test_procedure_readings_are_scoped(self):
        cases = [
            ('renderer/Main game/visible data/courtroom', 'Dept. 8', '审判庭'),
            ('renderer/CaseWorkspaceView/p/children', 'He sits with you as co-counsel.', '共同代理'),
            ('renderer/Main game/game data/message', '{0} not offered on {1}: {2}', '案号'),
            ('renderer/CaseWorkspaceView/section case-needs/aria-label', 'What needs you', '日程'),
            ('renderer/CaseWorkspaceView/game data/help', 'Tends to prove guilt. Normal discovery, no special duty.', 'Brady'),
            ('renderer/ArraignmentOverlay/div/children', 'The court is calling the case.', '报出'),
            ('renderer/Main game/game data dep_char_2/label', 'Walk the door-opening risk', '反证'),
            ('renderer/CaseWorkspaceView/game data/text', 'Suppression flag set.', '扣住'),
            ('renderer/TrialView/preservation/text', 'suppression motion', '排除'),
            ('renderer/TrialView/game data/text', 'State Strikes', '剩余'),
            ('renderer/CaseWorkspaceView/timeline event title', 'Plea Offer Extended', '提出'),
            ('renderer/PreTrialView/game data/text', 'Open Until:', '截止'),
            ('renderer/TutorialManager/game data supervision_request_sent/text', 'when the day advances', '下一天'),
        ]
        for key, source, expected in cases:
            with self.subTest(source=source):
                entry = {'key': key, 'source': source}
                self.assertIn(expected, field_usage.planner_reading(entry, 'zh-CN'))
                self.assertIsNone(field_usage.planner_reading(entry, 'fr'))
                self.assertIsNone(field_usage.planner_reading(dict(entry, key='unrelated'), 'zh-CN'))
                self.assertIsNone(field_usage.planner_reading(dict(entry, context_kind='shared'), 'zh-CN'))

    def test_physical_doors_and_shared_titles_do_not_get_procedural_meanings(self):
        entry = {'key': 'renderer/Main game/game data/text', 'source': 'The server-room door opened.'}
        self.assertIsNone(field_usage.planner_reading(entry, 'zh-CN'))
        title = dict(key='renderer/CaseWorkspaceView/section case-needs/aria-label', source='What needs you')
        self.assertIn('reminders', field_usage.expand_display_source(title))
        self.assertIsNone(field_usage.expand_display_source(dict(title, context_kind='shared')))

    def test_event_examples_only_on_event_titles_in_translation_and_review(self):
        example = 'Client trust changed for … by ….'
        event = {'id': 'event', 'source': 'Trust Change', 'key': 'renderer/CaseWorkspaceView/timeline event title', 'event_examples': [example], 'translation': '信任变化'}
        ordinary = dict(event, id='ordinary', key='renderer/Other/text')
        for mode in ('quick', 'suggestions'):
            with self.subTest(mode=mode):
                self.assertIn('event_body_examples', engine._llm_text([event], {}, 'zh-CN', mode))
                self.assertIn(example, engine._llm_text([event], {}, 'zh-CN', mode))
                self.assertNotIn('event_body_examples', engine._llm_text([ordinary], {}, 'zh-CN', mode))
                self.assertNotIn(example, engine._llm_text([ordinary], {}, 'zh-CN', mode))

if __name__ == '__main__':
    unittest.main()
