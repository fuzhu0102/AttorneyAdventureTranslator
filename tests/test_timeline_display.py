import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest

import game


@unittest.skipUnless(shutil.which('node'), 'Node.js required')
class TimelineDisplayTests(unittest.TestCase):
    def test_rendering_and_boundaries(self):
        def candidate(source):
            return game._Candidate(source, 'test', source, ('{0}',), 2, 1)
        entries = [(candidate('Completed {0}'), '完成 {0}'),
                   (candidate('{0} witnesses still to book.'), '待预约 {0} 人。'),
                   (candidate('{0} still to book.'), '待预约 {0}。'),
                   (candidate('Earlier sentence. {0}'), '整段{0}'),
                   (game._Candidate('Earlier sentence.', 'test', 'prior', (), 2, 1), '先前句子。'),
                   (game._Candidate('Court record', 'test', 'renderer/timeline display', (), 2, 1), '法院记录'),
                   (game._Candidate('Planner: {0}', 'test', 'renderer/timeline display', ('{0}',), 2, 1), '计划：{0}'),
                   (game._Candidate('Updated {0}', 'test', 'renderer/timeline display', ('{0}',), 2, 1), '更新：{0}')]
        entries += [(game._Candidate('Focus {0} {1}%', 'test', 'focus', ('{0}', '{1}'), 2, 2), '专注 {0} {1}%'),
                    (game._Candidate('Trial prep', 'test', 'trial', (), 2, 1), '庭审准备'),
                    (game._Candidate('High urgency: reallocate hours and escalate prep.', 'test', 'urgency', (), 2, 1), '紧急提示。'),
                    (game._Candidate('Investigation', 'test', 'category', (), 2, 1), '调查'),
                    (game._Candidate('other', 'test', 'renderer/calendar category', (), 2, 1), '其他'),
                    (candidate('Review and disclose: {0}'), '审查并披露：{0}'),
                    (game._Candidate('The patrol car recording before the stop and the field sobriety tests.', 'test', 'evidence', (), 2, 1), '巡逻车记录。')]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'package.json').write_text('{"type":"module"}')
            (root / 'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root / 'facade.js').write_bytes(game._localization('./vendor.js', entries))
            (root / 'test.mjs').write_text('''import assert from 'node:assert/strict';
import {localize,j} from './facade.js';
assert.equal(localize('Earlier sentence. 2 witnesses still to book. (CR-2026-072)'), '先前句子。 待预约 2 人。 (CR-2026-072)');
assert.equal(localize('Earlier sentence.\\nCompleted 2026-01-14'), '先前句子。\\n完成 2026-01-14');
assert.equal(localize('Completed 2026 01 14'), '完成 2026 01 14');
assert.equal(localize('2 still to book.'), '待预约 2。');
assert.equal(localize('Anyone still to book.'), 'Anyone still to book.');
assert.equal(localize('Completed private information'), 'Completed private information');
assert.equal(j.jsx('span',{className:'timeline-entry-icon',children:'pin'}).props.children,'📌');
assert.equal(j.jsx('span',{className:'other',children:'pin'}).props.children,'pin');
assert.equal(j.jsx('p',{className:'timeline-entry-description',children:'此前——2 still to book。 后文'}).props.children,'此前——待预约 2。 后文');
assert.equal(j.jsx('p',{className:'other',children:'此前——2 still to book。 后文'}).props.children,'此前——2 still to book。 后文');
assert.equal(j.jsx('p',{className:'timeline-entry-description',children:'Updated 2026-01-16T00:00:00.000Z'}).props.children,'更新：2026-01-16T00:00:00.000Z');
assert.equal(j.jsx('h4',{className:'timeline-entry-title',children:'Planner: Investigate'}).props.children,'计划：Investigate');
assert.deepEqual(j.jsxs('span',{className:'timeline-meta-item',children:[{},'COURT_RECORD']}).props.children,[{},'法院记录']);
assert.equal(j.jsx('span',{className:'other',children:'COURT_RECORD'}).props.children,'COURT_RECORD');
assert.deepEqual(j.jsxs('span',{className:'task-item-category',children:[{},'INVESTIGATION']}).props.children,[{},'调查']);
assert.equal(j.jsx('span',{className:'px-2 py-0.5 rounded-full text-xs bg-[color:var(--color-bg-tertiary)] text-[color:var(--color-text-primary)]',children:'other'}).props.children,'其他');
assert.equal(j.jsx('span',{className:'elsewhere',children:'other'}).props.children,'other');
assert.equal(j.jsxs('span',{children:['Focus ','Trial prep',' ',0,'%']}).props.children,'专注 庭审准备 0%');
assert.deepEqual(j.jsxs('div',{children:['CR-2026-072',' - High urgency: reallocate hours and escalate prep.']}).props.children,['CR-2026-072',' - 紧急提示。']);
assert.equal(j.jsx('div',{className:'text-[color:var(--color-text-secondary)] text-xs',children:'2 still to book。 Updated 2026-01-16T00:00:00.000Z'}).props.children,'待预约 2。 更新：2026-01-16T00:00:00.000Z');
assert.equal(j.jsx('h4',{className:'task-item-title',children:'Review and disclose: The patrol car recording before the stop...'}).props.children,'审查并披露：巡逻车记录。...');
assert.equal(j.jsx('h4',{className:'task-item-title',children:'Review and disclose: Unrelated evidence...'}).props.children,'审查并披露：Unrelated evidence...');
''', encoding='utf8')
            subprocess.run(['node', str(root / 'test.mjs')], check=True)

    def test_generated_candidates(self):
        found = {}
        game._script_candidates(b'const x=`Completed ${o}`;const y=`${n} witnesses still to book.`;',
                                'release/build/assets/index-12345678.js', found, {})
        self.assertTrue({'Completed {0}', '{0} witnesses still to book.', '{0} still to book.'}
                        <= {item.source for item in found.values()})
