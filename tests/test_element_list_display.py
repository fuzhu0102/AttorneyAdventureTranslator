import shutil, subprocess, tempfile, unittest
from pathlib import Path
import game

@unittest.skipUnless(shutil.which('node'), 'Node required')
class ElementListDisplayTests(unittest.TestCase):
    def test_scoped_original_list_beats_generic_template(self):
        def item(source, key, slots=()):
            return game._Candidate(source, 'test', key, slots, 2, 2)
        records=[(item('goes to {0}', 'old', ('{0}',)), '{0}有关联'),
                 (item('Goes to: {0}', 'old', ('{0}',)), '去向：{0}'),
                 (item('A scheme to defraud', 'label'), '欺诈计划'),
                 (item('Material misrepresentation', 'label'), '重大不实陈述'),
                 (item('Unrelated', 'other'), '不应使用')]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',records, dynamic_sources={'label':{'A scheme to defraud','Material misrepresentation'}}))
            (root/'test.mjs').write_text(r'''import assert from 'node:assert/strict';
import {j} from './facade.js';
const cls='text-xs uppercase tracking-widest text-[var(--color-text-muted)]';
const display=(tag,prefix,value,classes=cls) => j.jsxs(tag,{className:classes,children:[prefix,value]}).props.children; const displayText=(...args)=>{const x=display(...args);return Array.isArray(x)?x.join(''):x};
assert.equal(displayText('span','goes to ','A SCHEME TO DEFRAUD'),'欺诈计划有关联');
assert.equal(displayText('span','goes to ','A scheme to defraud · MATERIAL MISREPRESENTATION · Unrelated'),'欺诈计划 · 重大不实陈述 · Unrelated有关联');
assert.equal(displayText('div','Goes to: ','Material misrepresentation',cls+' mt-1'),'去向：重大不实陈述');
assert.equal(displayText('span','goes to ','Unknown value'),'Unknown value有关联');
assert.equal(displayText('span','goes to ','A SCHEME TO DEFRAUD','other').includes('欺诈计划'),false);
''',encoding='utf8')
            subprocess.run(['node',str(root/'test.mjs')],check=True)
