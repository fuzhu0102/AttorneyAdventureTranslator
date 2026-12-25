import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import game
import plural_suffix

class PluralSuffixTests(unittest.TestCase):
    def test_only_empty_s_branch_is_recognized(self):
        data=b'const a=`Found ${n} lead${n===1?"":"s"}.`;const b=`${n} name${condition?"x":"y"}.`;'
        result=plural_suffix.collect(game._parse(data,'test').root_node,data,game._walk,game._literal)
        self.assertEqual(result['Found {0} lead{1}.'],(1,))
        self.assertEqual(result['{0} name{1}.'],())

    def test_conflicting_same_template_is_not_rewritten(self):
        data=b'const a=`${n} item${n===1?"":"s"}.`;const b=`${n} item${value}.`;'
        result=plural_suffix.collect(game._parse(data,'test').root_node,data,game._walk,game._literal)
        self.assertIsNone(result['{0} item{1}.'])

    @unittest.skipUnless(shutil.which('node'),'Node.js required')
    def test_chinese_reuses_existing_translation_and_preserves_other_languages(self):
        item=game._Candidate('Discovered {0} lead{1}.','ctx','key',('{0}','{1}'),2,1)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'package.json').write_text('{"type":"module"}',encoding='utf8')
            (root/'vendor.js').write_text('export const j={jsx(type,props){return {props}},jsxs(type,props){return {props}}};',encoding='utf8')
            for lang in ('zh-CN','fr'):
                (root/(lang+'.js')).write_bytes(game._localization('./vendor.js',[(item,'发现{0}条线索{1}。')],target=lang,plural_suffixes={item.source:(1,)}))
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';
import {j as zh} from './zh-CN.js';import {j as fr} from './fr.js';
const render=(j,x)=>j.jsx('p',{children:x}).props.children;
assert.equal(render(zh,'Discovered 1 lead.'),'发现1条线索。');
assert.equal(render(zh,'Discovered 2 leads.'),'发现2条线索。');
assert.equal(render(fr,'Discovered 2 leads.'),'发现2条线索s。');
assert.equal(render(zh,'Discovered 2 leadABC.'),'Discovered 2 leadABC.');
''',encoding='utf8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)

if __name__=='__main__':unittest.main()
