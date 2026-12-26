import unittest
from types import SimpleNamespace
from backend import _charge_context


class TutorialReferences(unittest.TestCase):
    def test_tab_references(self):
        desk = dict(id='a', key='renderer/PracticeDashboard/game data desk/label', source='Desk', translation='Local')
        guide = dict(id='b',key='renderer/TutorialManager/game data/description',source='Go back to the Desk.')
        project = SimpleNamespace(entries=[desk,guide],scan=SimpleNamespace())
        other = dict(guide,id='c',key='renderer/Other/message')
        decorated = _charge_context(project,[guide,other])
        self.assertEqual(decorated[0]['ui_labels'], {'Desk':'Local'})
        self.assertNotIn('ui_labels',other)
        self.assertNotIn('ui_labels',guide)
        project.entries.append(dict(desk,id='d',translation='Alternate'))
        self.assertEqual(_charge_context(project,[guide]),[guide])
        project.entries = [dict(desk,source='Caseload')]
        metric = dict(guide,source='Open files in the Caseload strip.')
        self.assertNotIn('ui_labels',_charge_context(project,[metric])[0])


class CrossScreenReferences(unittest.TestCase):
    def test_office_navigation_and_ambiguity(self):
        from tutorial_references import build
        label = dict(id='o', key='renderer/PracticeDashboard/h4/children', source='Office', translation='事务所')
        guide = dict(id='g', key='renderer/TutorialManager/game data/hint', source='Click "Office" in the top breadcrumb bar.')
        institution = dict(guide, id='i', source="Visit the Prosecuting Attorney's Office.")
        self.assertEqual(build([label], [guide, institution]), {'g': {'Office': '事务所'}})
        self.assertEqual(build([label, dict(label, id='other', translation='办公室')], [guide]), {})
        self.assertEqual(build([label], [dict(guide, source='Return to your Office.')]), {'g': {'Office': '事务所'}})
        self.assertEqual(build([label], [dict(guide, source='Click Officer to continue.')]), {})
        self.assertEqual(build([label], [dict(guide, source=None)]), {})
        self.assertEqual(build(None, [dict(guide, source=None)]), {})

    def test_quoted_navigation_uses_unique_actual_ui_label(self):
        from tutorial_references import build
        label = dict(key='renderer/CaseWorkspaceView/section case-needs/aria-label', source='What needs you', translation='案件待办事项')
        guide = dict(id='g', key='renderer/TutorialManager/game data/description', source='Click Attend under "What needs you" to open the hearing.')
        self.assertEqual(build([label], [guide]), {'g': {'What needs you': '案件待办事项'}})
        self.assertEqual(build([label, dict(label, translation='其他')], [guide]), {})
        self.assertEqual(build([dict(label, translation='')], [guide]), {})
        self.assertEqual(build([dict(label, key='renderer/Other/p/children')], [guide]), {})
        self.assertEqual(build([label], [dict(guide, source='She said "What needs you" yesterday.')]), {})
        self.assertEqual(build([label], [dict(guide, source='Read the phrase "What needs you".')]), {})
        self.assertEqual(build([label], [dict(guide, source='Submit it with "What needs you".')]), {'g': {'What needs you': '案件待办事项'}})
        self.assertEqual(build([label], [dict(guide, source='Continue by clicking "What needs you".')]), {'g': {'What needs you': '案件待办事项'}})
        self.assertEqual(build([label], [dict(guide, source='Discuss with "What needs you".')]), {})
        self.assertEqual(build([label], [dict(guide, key='renderer/Other/description')]), {})

    def test_component_controls_require_strong_action_and_unique_label(self):
        from tutorial_references import build
        label = dict(key='renderer/TrialView/component sentencing-pronounce/children', source='Pronounce sentence', translation='宣判')
        guide = dict(id='g', key='renderer/TutorialManager/game data/description', source='Click "Pronounce sentence".')
        self.assertEqual(build([label], [guide]), {'g': {'Pronounce sentence': '宣判'}})
        self.assertEqual(build([label], [dict(guide, source='Look under "Pronounce sentence".')]), {})
        self.assertEqual(build([label, dict(label, translation='宣布刑罚')], [guide]), {})
        self.assertEqual(build([dict(label, key='renderer/TrialView/p/children')], [guide]), {})

    def test_unquoted_complete_button_sentence(self):
        from tutorial_references import build
        button = dict(key='renderer/ArraignmentOverlay/component/children',source='Record Decision & Exit',translation='记录裁定并退出')
        guide = dict(id='g',key='renderer/TutorialManager/game data/description',source='Click Record Decision & Exit.')
        self.assertEqual(build([button],[guide]), {'g': {'Record Decision & Exit': '记录裁定并退出'}})
        for sentence in ('Click Record Decision & Exit. Then wait.', 'Click Exit.', 'Please click Record Decision & Exit.', 'Click Record Decision & Exit'):
            self.assertEqual(build([button],[dict(guide,source=sentence)]), {})
        self.assertEqual(build([button,dict(button,translation='不同')],[guide]), {})
        self.assertEqual(build([dict(button,key='renderer/Other/p/children')],[guide]), {})

    def test_referral_decision_reference_scoped_and_unique(self):
        from tutorial_references import build
        button = dict(id='b', key='renderer/PracticeDashboard/component referral-decline-btn/children', source='Decline', translation='不予起诉')
        guide = dict(id='g', key='renderer/PracticeDashboard/p/children', source='If the packet does not reach that, decline it or send it back for more investigation.')
        hearing = dict(guide, id='h', source='The court will decline to summon a grand jury; file an information or decline the referral.')
        generic = dict(guide, id='n', source='The court will decline to summon a grand jury.')
        other = dict(guide, id='x', key='renderer/Other/p/children')
        self.assertEqual(build([button], [guide, hearing, generic, other]), {'g': {'Decline': '不予起诉'}, 'h': {'Decline': '不予起诉'}})
        self.assertEqual(build([button, dict(button, id='c', translation='拒绝')], [guide]), {})
        self.assertEqual(build([dict(button, key='renderer/Other/children')], [guide]), {})
