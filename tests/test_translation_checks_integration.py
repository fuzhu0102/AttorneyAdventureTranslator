import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import backend
import engine
import game
import slot_semantics


class TranslationCheckIntegrationTests(unittest.TestCase):
    def test_review_keep_and_revise_use_ruling_check(self):
        entry = {'id': 'r', 'source': 'Overruled. The objection is rejected.',
                 'translation': '异议成立。理由不充分。'}
        with self.assertRaises(engine.TranslationError):
            engine._review_row(entry, {'status':'keep','translation':'','reason':''}, 1, target='zh-CN')
        with self.assertRaises(engine.TranslationError):
            engine._review_row(entry, {'status':'revise','translation':'异议成立。仍然支持。','reason':'修订'}, 1, target='zh-CN')
        self.assertEqual(engine._review_row(entry, {'status':'revise','translation':'异议驳回。理由不充分。','reason':'纠正裁定'}, 1, target='zh-CN')['translation'], '异议驳回。理由不充分。')
        self.assertEqual(engine._review_row(dict(entry, translation='异议驳回。理由不充分。'), {'status':'keep','translation':'','reason':''}, 1, target='zh-CN')['translation'], '')
        self.assertEqual(engine._review_row(entry, {'status':'keep','translation':'','reason':''}, 1, target='en')['translation'], '')

    def test_translation_validation_checks_reversal_and_duplicated_condition(self):
        entry = {'source':'Sustained. The question is improper.'}
        with self.assertRaises(engine.TranslationError):
            engine._validated_translation(entry, '异议驳回。问题不当。', 1, target='zh-CN')
        self.assertEqual(engine._validated_translation(entry, '异议成立。问题不当。', 1, target='zh-CN'), '异议成立。问题不当。')
        duplicate = '如果被告未在规定时间内提交材料，法院可以根据现有记录作出决定。'
        multi = {'source':'If the person fails to file, the court may rule.\nIf the evidence is insufficient, the court may dismiss.'}
        with self.assertRaises(engine.TranslationError):
            engine._validated_translation(multi, duplicate+'\n'+duplicate, 1, target='zh-CN')

    def test_real_default_prompts_carry_reading_and_review_check(self):
        prior = {'id':'prior','source':'The jury heard {0} of your prior convictions.',
                 'key':'renderer/TrialView/visible sentence/text','translation':'如果作证，陪审团会听到你此前有{0}项前科。'}
        default = engine._llm_text([prior], {}, 'zh-CN', 'suggestions')
        self.assertIn('review_check', default)
        self.assertIn('前科总数未知', default)
        clean = engine._llm_text([dict(prior, translation='如果作证，陪审团会听到你的{0}项前科。')], {}, 'zh-CN', 'suggestions')
        self.assertIn('reading', clean)
        self.assertIn('前科总数未知', clean)
        self.assertNotIn('前科总数未知', engine._llm_text([prior], {'review_prompt':'CUSTOM {text}'}, 'zh-CN', 'suggestions'))

    def test_scanner_to_backend_prompt_keeps_charge_slot(self):
        data = b'''import {W as fmt} from "./index-12345678.js";
        const tutorial={id:"intro",title:"Cases",description:e=>{const t=Object.values(e.practice?.cases||{})[0];return `Client ${t.defendant.name} faces ${fmt(t.charges[0])} charges.`}};'''
        root = game._parse(data, 'TutorialManager-12345678.js').root_node
        evidence = {}
        observe = slot_semantics.collect('TutorialManager', root, data, game._walk, game._name, game._literal, game._decode_segment, evidence, ('index-12345678.js', {'W'}))
        candidates = {}
        game._script_candidates(data, 'release/build/assets/TutorialManager-12345678.js', candidates, {}, root=root, observe=observe)
        source = "Client {0} faces {1} charges."
        candidate = candidates[(source, ('{0}', '{1}'))]
        entry = candidate.entry()
        entry['slot_meanings'] = slot_semantics.describe(entry, evidence)
        entry['translation'] = '我们为你分配了当事人{0}，其面临{1}项指控。'
        self.assertEqual(entry['slot_meanings']['{1}'], 'criminal charge name, not the number of charges')
        scan = SimpleNamespace(_charge_catalog=[], fingerprint='test-scan')
        with tempfile.TemporaryDirectory() as temp:
            project = object.__new__(backend.Project)
            project.scan, project.entries, project.target, project.memory = scan, [entry], 'zh-CN', Path(temp)
            with project._database() as db:
                db.execute('INSERT INTO memory VALUES (?,?,?,?,?,?)',
                           ('zh-CN', entry['id'], source, entry['key'], entry['translation'], 0))
            pending = backend._charge_context(project, project._queue_review())
            with patch.object(backend.game, 'batch_context', return_value=[]):
                batch, settings = next(backend._review_batches(scan, pending, {'review_context_depth':1}))
        self.assertEqual(batch[0]['slot_meanings'], entry['slot_meanings'])
        prompt = engine._llm_text(batch, settings, 'zh-CN', 'suggestions')
        self.assertIn('criminal charge name, not the number of charges', prompt)
        self.assertIn('review_check', prompt)
        self.assertIn('代表罪名', prompt)
        self.assertIn('变量后使用数量单位', prompt)
        translation = engine._llm_text(batch, {}, 'zh-CN', 'context')
        self.assertIn('criminal charge name, not the number of charges', translation)
