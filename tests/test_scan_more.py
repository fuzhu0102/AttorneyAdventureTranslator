import unittest
import shutil
import subprocess
import tempfile
from pathlib import Path
import game


class AdditionalScanTests(unittest.TestCase):
    def test_describe_return_values_and_existing_ids(self):
        data = (b'const evidence=[{title:"Breath",describe:(e,t)=>{const n=t;'
                b'return `Samples: ${n} and ${e}.`; }},'
                b'{title:"Report",describe:()=>"Officer report."},'
                b'{title:"Old evidence",description:"Existing text."}];')
        found = {}
        game._script_candidates(data, 'release/build/assets/index-abcdef01.js', found, {})
        by_source = {c.source: c for c in found.values()}
        self.assertIn('Samples: {0} and {1}.', by_source)
        self.assertIn('Officer report.', by_source)
        self.assertEqual(by_source['Existing text.'].entry()['id'],
                         game._sha(game._json_bytes(['renderer/Main game/game data/description',
                                                      'Existing text.', ()]))[:32])

    def test_tutorial_dom_callout_executes_translation(self):
        if not shutil.which("node"):
            self.skipTest("Node.js is required")
        hint = "Referrals arrive on the Prosecuting Attorney's Office panel each day."
        candidate = game._Candidate(hint, 'ctx', 'key', (), 2, 1)
        source = b'const ref={current:{}};const text=globalThis.hint;ref.current.textContent=text;globalThis.result=[ref.current.textContent,text];'
        transformed = game._tutorial_dom_text(source, 'assets/InteractiveTutorial-abcdef01.js')
        self.assertEqual(game._tutorial_dom_text(source, 'assets/Other-abcdef01.js'), source)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'package.json').write_text('{"type":"module"}', encoding='utf-8')
            (root / 'vendor.js').write_text('export const j={};', encoding='utf-8')
            (root / game._FACADE_NAME).write_bytes(game._localization('./vendor.js', [(candidate, '每天出现移送材料。')]))
            (root / 'tutorial.js').write_bytes(transformed)
            (root / 'check.mjs').write_text("""import assert from 'node:assert/strict';
globalThis.hint = "Referrals arrive on the Prosecuting Attorney's Office panel each day.";
await import('./tutorial.js');
assert.equal(result[0], '每天出现移送材料。');
assert.equal(result[1], hint);
""", encoding='utf-8')
            subprocess.run(['node', str(root / 'check.mjs')], check=True)

    def test_actual_renderer_rejects_long_unrelated_sentence(self):
        if not shutil.which("node"):
            self.skipTest("Node.js is required")
        generic = game._Candidate('{0} for {1}', 'context', 'key', ('{0}', '{1}'), 2, 1)
        breath = game._Candidate('Evidential breath test printout: two samples, {0} and {1}, after a 15-minute observation period.', 'ctx', 'key', ('{0}', '{1}'), 2, 1)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'package.json').write_text('{"type":"module"}', encoding='utf-8')
            (root / 'vendor.js').write_text('export const j={jsx(type,props){return {props}},jsxs(type,props){return {props}}};', encoding='utf-8')
            (root / 'facade.js').write_bytes(game._localization('./vendor.js', [(generic, '{0} 针对 {1}'), (breath, '呼气检测：{0} 和 {1}')]))
            (root / 'check.mjs').write_text("""
import assert from 'node:assert/strict';
import {j} from './facade.js';
const render = text => j.jsx('p', {children:text}).props.children;
const report = 'The arresting officer’s report: weaving across the fog line for 3 blocks, odor of intoxicants, slurred speech, and field sobriety tests. The report does not say whether the shoulder was level.';
assert.equal(render(report), report);
assert.equal(render('Evidential breath test printout: two samples, 0.110 and 0.105, after a 15-minute observation period.'), '呼气检测：0.110 和 0.105');
assert.equal(render('A for B'), 'A 针对 B');
""", encoding='utf-8')
            subprocess.run(['node', str(root / 'check.mjs')], check=True)


if __name__ == '__main__':
    unittest.main()
