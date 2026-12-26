"""The translator sees verified roles, not program expressions or answer keys."""
import unittest
from types import SimpleNamespace

import engine
import event_texts
import game
import slot_semantics


class SemanticContextTests(unittest.TestCase):
    def test_review_flags_missing_classification_without_requiring_digits(self):
        item = dict(id='a', source='Placed on Level 3 observation.', translation='已安排观察。')
        prompt = engine._llm_text([item], {}, 'zh-CN', 'suggestions')
        self.assertIn('review_check', prompt)
        self.assertNotIn('review_check', engine._llm_text([item], {}, 'zh-CN', 'context'))
        for equivalent in ('安排了三级观察。', '已安排第3级观察。'):
            prompt = engine._llm_text([dict(item, translation=equivalent)], {}, 'zh-CN', 'suggestions')
            self.assertNotIn('review_check', prompt)

    def test_rendered_arrays_and_count_branches_retain_slot_identity(self):
        data = (b'import{j as h}from"./react-vendor-abcdef01.js";'
                b'const app=x=>h.jsxs("div",{children:["Case ",x.caseNumber,": ",x.daysRemaining,'
                b'x.daysRemaining===1?" day":" days"," for ",x.clientName]});'
                b'const log={text:`Docket ${x.caseNumber}: ${n} ${n===1?"item":"items"} for ${x.defendantName}`};')
        root = game._parse(data, 'test').root_node
        evidence, found = {}, {}
        observe = slot_semantics.collect('Main game', root, data, game._walk, game._name,
                                         game._literal, game._decode_segment, evidence)
        game._script_candidates(data, 'index-abcdef01.js', found, {}, root=root, observe=observe)
        for suffix in ('', 's'):
            for src, role in [('Case {0}: {1} day' + suffix + ' for {2}', 'client name'),
                              ('Docket {0}: {1} item' + suffix + ' for {2}', 'defendant name')]:
                self.assertIn(src, {c.source for c in found.values()})
                meanings = slot_semantics.describe({'source': src}, evidence)
                self.assertEqual(meanings['{0}'], 'case number')
                self.assertEqual(meanings['{2}'], role)

    def test_conditional_event_keeps_slots_aligned_in_all_modes(self):
        data = b'const event={id:1,type:"court",message:`Logged ${flag?`for ${x.clientName} `:""}in case ${x.caseNumber}.`};'
        root = game._parse(data, 'test').root_node
        evidence, found = {}, {}
        args = ('Main game', root, data, game._walk, game._name, game._literal, game._decode_segment)
        observe = slot_semantics.collect(*args, evidence)
        event_texts.collect(*args, game._scope, game._record, found, observe=observe)
        items = {x.source: x.entry() for x in found.values()}
        short = items['Logged in case {0}.']
        long = items['Logged for {0} in case {1}.']
        self.assertEqual(slot_semantics.describe(short, evidence), {'{0}': 'case number'})
        meanings = slot_semantics.describe(long, evidence)
        self.assertEqual(meanings, {'{0}': 'client name', '{1}': 'case number'})
        long.update(slot_meanings={**meanings, '{2}': 'invalid slot'}, translation='draft')
        for mode in ('quick', 'context', 'review', 'hybrid', 'suggestions'):
            for custom in (False, True):
                cfg = {'retry_feedback': {long['id']: 'keep placeholders'}}
                if custom:
                    cfg.update(prompt='{text}', review_prompt='{text}')
                rendered = engine._llm_text([long], cfg, 'zh-CN', mode)
                for text in ('slot_meanings', 'client name', 'case number', 'keep placeholders'):
                    self.assertIn(text, rendered)
                for text in ('invalid slot', 'x.clientName', 'x.caseNumber'):
                    self.assertNotIn(text, rendered)

    def test_reference_limits_and_no_duplicate_review_target(self):
        def candidate(source):
            return game._Candidate(source, 'same record', 'test/text', (), 2, 1, ('test', 'object', 1))
        group = [candidate(s) for s in ('Earlier text.', 'Current option.', 'Later text.')]
        item = group[1].entry()
        key = item['id']
        ref = candidate('Associated question?').entry()
        refs = [{'source': ref['source'], 'context': ref['context']}]
        scan = SimpleNamespace(_context_shared=set(), _context_positions={key: 1}, _candidates={key: group[1]},
                               _context_groups={group[1].group: group}, _context_related={key: refs})
        self.assertEqual(game.batch_context(scan, [item], 0), [])
        window, = game.batch_context(scan, [item], 1)
        self.assertEqual(window['related'], refs)
        self.assertEqual(len(window['before']) + len(window['after']), 1)
        prompt = engine._llm_text([dict(e, translation='draft') for e in (item, ref)],
                                  {'batch_context': [window]}, 'zh-CN', 'suggestions')
        self.assertEqual(prompt.count(ref['source']), 1)
        refs[0]['source'] = group[0].source
        self.assertNotIn('related', game.batch_context(scan, [item], 1)[0])
