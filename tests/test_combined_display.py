import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest

import game


@unittest.skipUnless(shutil.which('node'), 'Node.js required')
class CombinedDisplayTests(unittest.TestCase):
    def test_partial_lists_and_privacy_with_runtime_collection(self):
        def item(source, expanded=()):
            return game._Candidate(source, 'test', 'renderer/test', expanded, 2, 1)
        known = [item(x) for x in ('scanned', 'pending', 'overdue', 'unbooked', 'John Smith')]
        known.append(item('Meeting · {0}', ('{0}',)))
        translated = [(known[0], '已扫描'), (known[-1], '整个句子 {0}')]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'package.json').write_text('{"type":"module"}')
            (root / 'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root / 'facade.js').write_bytes(game._localization('./vendor.js', translated, observations=known))
            (root / 'test.mjs').write_text('''import assert from 'node:assert/strict';
const rows=[]; let flush;
globalThis.setInterval=(f)=>{flush=f;return 1};
globalThis.attorneyTranslationCapture={record:x=>rows.push(x)};
const {j,localize}=await import('./facade.js');
assert.equal(j.jsx('span',{children:'scanned · pending'}).props.children,'已扫描 · pending');
assert.equal(j.jsx('p',{className:'text-slate-200',children:'scanned, overdue'}).props.children,'已扫描, overdue');
assert.deepEqual(j.jsxs('p',{className:'court-appearance-planner__eyebrow',children:['CR-2026-072',' - ','scanned; unbooked']}).props.children,['CR-2026-072',' - ','已扫描; unbooked']);
assert.equal(localize('Meeting · pending'),'整个句子 pending');
j.jsx('span',{children:'scanned · John Smith'});
j.jsx('span',{children:'scanned · UserPrivateValue'});
j.jsx('input',{placeholder:'scanned · pending'});
flush();
const values=rows.map(x=>x.text);
assert.ok(values.includes('pending')); assert.ok(values.includes('overdue')); assert.ok(values.includes('unbooked'));
assert.ok(!values.includes('John Smith')); assert.ok(!values.includes('UserPrivateValue'));
assert.ok(!values.some(x=>x.includes(' · ') || x.includes(', ') || x.includes('; ')), JSON.stringify(rows));
''', encoding='utf8')
            subprocess.run(['node', str(root / 'test.mjs')], check=True)
