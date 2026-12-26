import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest
import game
import jury_elements


@unittest.skipUnless(shutil.which('node'), 'Node.js required')
class JuryElementsTests(unittest.TestCase):
    def test_display_reuses_complete_statements_and_rejects_ambiguous(self):
        def item(source, key):
            return game._Candidate(source, 'test', key, (), 2, 1)
        records = [(item('That the defendant possessed a controlled substance.', 'a'), '被告持有受控物质。'),
                   (item('That the substance was in fact a controlled substance.', 'b'), '该物质确属受控物质。'),
                   (item('That the defendant possessed it with intent to deliver.', 'c'), '被告意图交付该物质。')]
        self.assertFalse(jury_elements.aliases([records[0], (records[0][0], '其他译文。')]))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js', records))
            (root/'test.mjs').write_text('''import assert from 'node:assert/strict';
import {j} from './facade.js';
const intro='To convict, each of the following must be proved beyond a reasonable doubt: ';
const list='(1) that the defendant possessed a controlled substance; (2) that the substance was in fact a controlled substance; (3) that the defendant possessed it with intent to deliver. If any element has not been proved, you must return a verdict of not guilty on this count.';
const title={type:'span',props:{children:'Count'}};
const out=j.jsxs('li',{children:[title,' ',intro+list]}).props.children;
assert.equal(out[0],title); assert.ok(out[2].includes('(1) 被告持有受控物质; (2) 该物质确属受控物质; (3) 被告意图交付该物质.'));
for (const tag of ['p','span','div']) {
 const props=tag==='div'?{className:'text-slate-300',children:intro+list}:{children:intro+list};
 const rendered=j.jsx(tag,props).props.children;
 assert.ok(rendered.includes('(1) 被告持有受控物质; (2) 该物质确属受控物质; (3) 被告意图交付该物质.'));
}
assert.equal(j.jsx('textarea',{children:intro+list}).props.children,intro+list);
assert.equal(j.jsx('div',{role:'textbox',children:intro+list}).props.children,intro+list);
const truncated=intro+list.replace(' If any element has not been proved, you must return a verdict of not guilty on this count.','');
assert.equal(j.jsx('div',{children:truncated}).props.children,truncated);
const unknown=intro+'(1) that the defendant possessed an unknown item.';
assert.equal(j.jsxs('li',{children:[title,' ',unknown]}).props.children[2],unknown);
''', encoding='utf8')
            subprocess.run(['node',str(root/'test.mjs')],check=True)
