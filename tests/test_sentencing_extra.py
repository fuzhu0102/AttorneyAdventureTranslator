import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest

import game


class SentencingExtraTests(unittest.TestCase):
    def test_extracts_only_visible_outcome_and_record(self):
        source = b'''function ruling(n,a){let j="STANDARD RANGE";if(n>3)j="DOWNWARD DEPARTURE";else j="UPWARD DEPARTURE";return `Standard range on this conviction is ${n} to ${a} months.`} const display=x=>x.departure.toLowerCase();'''
        found = {}
        game._script_candidates(source, 'VersusApp-12345678.js', found, {})
        values = {item.source for item in found.values()}
        self.assertTrue({'standard range', 'downward departure', 'upward departure',
                         'Standard range on this conviction is {0} to {1} months.'} <= values)
        self.assertLessEqual(sum(item.key.startswith('renderer/VersusApp/sentencing') for item in found.values()), 4)

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_outcome_and_record_keep_numbers_and_parentheses(self):
        def item(source, placeholders=()):
            return game._Candidate(source, 'test', source, placeholders, 2, 1)
        entries = [(item('standard range'), '标准范围'),
                   (item('Standard range on this conviction is {0} to {1} months.', ('{0}', '{1}')), '本次定罪的标准范围为 {0} 至 {1} 个月。')]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'package.json').write_text('{"type":"module"}')
            (root / 'vendor.js').write_text('export const j={jsx:(t,p)=>({props:p}),jsxs:(t,p)=>({props:p})};')
            (root / 'facade.js').write_bytes(game._localization('./vendor.js', entries))
            (root / 'test.mjs').write_text('''import assert from 'node:assert/strict'; import {j,localize} from './facade.js';
assert.equal(localize('standard range'),'标准范围');
assert.equal(localize('Standard range on this conviction is 12 to 20 months.'),'本次定罪的标准范围为 12 至 20 个月。');
assert.equal(localize('Standard range on this conviction is bad to 20 months.'),'Standard range on this conviction is bad to 20 months.');
const p=j.jsxs('span',{children:['(','standard range',')']}).props.children;
assert.equal(Array.isArray(p)?p.join(''):p,'(标准范围)');
''', encoding='utf8')
            subprocess.run(['node', str(root / 'test.mjs')], check=True)
