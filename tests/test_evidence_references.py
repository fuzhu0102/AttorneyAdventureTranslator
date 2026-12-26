import unittest
from types import SimpleNamespace
import evidence_references as er
import backend
import engine

def e(i,key,source,translation=''):
    return {'id':i,'key':key,'source':source,'translation':translation}

class EvidenceReferencesTests(unittest.TestCase):
    def setUp(self):
        self.anchors=[e('i','renderer/CaseWorkspaceView/game data/label','Impeachment (Giglio)','质证（Giglio）'),
          e('b','renderer/CaseWorkspaceView/game data/label','Exculpatory (Brady)','有利证据 (Brady)'),
          e('a','renderer/ArraignmentOverlay/component/label','Arraignment','提审'),
          e('a2','renderer/MasterDocumentViewer/docket hearing type','Arraignment','提审'),
          e('l','renderer/TrialView/span/children','Leading','诱导'),
          e('q','renderer/VersusApp/game data/label','Argumentative','争辩'),
          e('h','renderer/ExhibitArtView/game data/heading','Hearsay','传闻')]
    def test_matching_and_real_label_stripping(self):
        rows=[e('p','x','<b>Impeaching</b> exculpatory evidence at arraignments; hearsay and leading questions. An argumentative objection.'),
              e('g','x','Giglio impeachment and Brady exculpatory material')]
        result=er.build(self.anchors,rows)
        self.assertEqual(result['p'],{'Impeaching':'质证','exculpatory':'有利证据','arraignments':'提审','hearsay':'传闻','leading':'诱导','argumentative':'争辩'})
        self.assertEqual(result['g'],{'impeachment':'质证','exculpatory':'有利证据'})
    def test_conflict_pending_and_wrong_context(self):
        rows=[e('p','x','impeach the president; a leading role and an argumentative person.'),e('a','x','Arraignment')]
        anchors=self.anchors+[e('a3','renderer/CaseWorkspaceView/visible label','Arraignment','其他')]
        result=er.build(anchors,rows)
        self.assertEqual(result,{})
    def test_untranslated_and_unrelated_parentheses(self):
        p=e('p','x','impeachment')
        raw=e('i','renderer/CaseWorkspaceView/game data/label','Impeachment (Giglio)','Impeachment (Giglio)')
        self.assertEqual(er.build([raw],[p]),{})
        raw['translation']='质证（说明）'
        self.assertEqual(er.build([raw],[p])['p'],{'impeachment':'质证（说明）'})

    def test_invalid_anchor_and_backend_integration(self):
        bad=[e('bad','renderer/ExhibitArtView/game data/heading','Hearsay','{0}')]
        p=e('p','x','Hearsay')
        self.assertEqual(er.build(bad,[p]),{})
        project=SimpleNamespace(scan=SimpleNamespace(),entries=self.anchors)
        self.assertEqual(backend._charge_context(project,[p])[0]['legal_labels'],{'Hearsay':'传闻'})
        self.assertNotIn('legal_labels',p)

    def test_review_queue_reuses_labels_across_requests_but_not_inside_one(self):
        project = SimpleNamespace(scan=SimpleNamespace(), entries=self.anchors)
        item = e('x', 'renderer/TrialView/button/children', 'Impeach with a recording', '弹劾')
        group = backend._charge_context(project, [item, self.anchors[0]], review=True)
        request = engine._llm_text(group[:1], {}, 'zh-CN', 'suggestions')
        self.assertIn('legal_labels', request)
        self.assertIn('质证', request)
        self.assertIn('按完整分句', request)
        self.assertNotIn('legal_labels', engine._llm_text(group, {}, 'zh-CN', 'suggestions'))
        translated = backend._charge_context(project, [item, self.anchors[0]])
        self.assertNotIn('legal_labels', translated[0])

    def test_generation_guards_and_user_choices(self):
        p = e('p', 'renderer/TrialView/button/children', 'Impeach with audio', '质疑证人')
        p['legal_labels'] = {'Impeach':'质证'}
        self.assertIn('legal_labels', engine._llm_text([p], {}, 'zh-CN', 'context'))
        for mode, config in [('context', {'prompt':'CUSTOM {text}'}),
                             ('suggestions', {'review_prompt':'CUSTOM {text}'}),
                             ('context', {'glossary':'Impeach=用户术语'})]:
            self.assertNotIn('legal_labels', engine._llm_text([p], config, 'zh-CN', mode))
        p['placeholders'] = ['Impeach']
        self.assertNotIn('legal_labels', engine._llm_text([p], {}, 'zh-CN', 'context'))

    def test_condition_and_slot_context_is_scoped(self):
        checks = [
            ('CaseWorkspaceView/span/children','Held in court','尚未完成'),
            ('CaseWorkspaceView/button/title','Cannot be closed out until {0}.','日程状态'),
            ('CaseWorkspaceView/component/title','Area clear','剩余隐藏线索'),
            ('CaseWorkspaceView/game data premium/label','Premium','调查方式'),
            ('CaseWorkspaceView/h3/children','Defense Roster','专家证人'),
            ('career/report display','Interview with {0} booked for {1} at {2}.','{2} 是当天时刻'),
            ('CaseWorkspaceView/hearing and clerk labels','Service of notice','书记员事务'),
        ]
        for key, source, hint in checks:
            row = e('x', 'renderer/'+key, source, '旧译')
            for mode in ('context','suggestions'):
                self.assertIn(hint, engine._llm_text([row], {}, 'zh-CN', mode))
                other = dict(row, key='renderer/Other/span/children')
                self.assertNotIn(hint, engine._llm_text([other], {}, 'zh-CN', mode))

    def test_control_expansion_preserves_original_text_and_user_terms(self):
        row = e('x', 'renderer/CaseWorkspaceView/button/title',
                'Cannot be closed out until {0}.', '在 {0} 之前无法结案。')
        for mode in ('context', 'suggestions'):
            text = engine._llm_text([row], {}, 'zh-CN', mode)
            self.assertIn('marked complete before {0}', text)
            self.assertIn(row['source'], text)
            for extra in ({'context_kind':'shared'}, {'key':'renderer/TrialView/button/title'}):
                self.assertNotIn('marked complete before', engine._llm_text([dict(row, **extra)], {}, 'zh-CN', mode))
            self.assertNotIn('marked complete before', engine._llm_text([row], {'glossary':'closed out=用户术语'}, 'zh-CN', mode))

if __name__=='__main__':unittest.main()
