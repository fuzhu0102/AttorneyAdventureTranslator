import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest
import game
import quoted_display


class CandidateTests(unittest.TestCase):
    def test_dollar_identifiers_are_still_matched(self):
        data = (br'$foo=(a,b)=>!a||!check(b)?a:a.replace(/x/g,"y").replace(/\bCrR (?=\d)/g,"CrRLJ ");'
                b'$foo("Under CrR 6.3 the panel has been drawn. CrR 6.4(b) applies.",z.file.court);'
                b'$foo("CrR 6.4(b): examination is for discovering a basis.",z.file.court);'
                b'$labels={authorityLean:"Authority",punitiveness:"Punishment",empathyTarget:"Empathy",'
                b'analyticalStyle:"Evidence",socialDesirability:"Guarded",leadership:"Leadership",bias:"Disposition"};'
                b'$mapper=q=>{return $labels[q]??q};x.map($mapper).join(" \xc2\xb7 ")')
        result = {}
        quoted_display.collect('VersusApp', data, game._record, result)
        sources = {key[0] for key in result}
        self.assertEqual(len(sources), 11)
        self.assertIn('Under CrRLJ 6.3 the panel has been drawn. CrRLJ 6.4(b) applies.', sources)
        self.assertIn('Disposition', sources)

    def test_court_variants_and_closed_juror_labels(self):
        data = (br'foo=(a,b)=>!a||!check(b)?a:a.replace(/x/g,"y").replace(/\bCrR (?=\d)/g,"CrRLJ ");'
                b'foo("Under CrR 6.3 the panel has been drawn. CrR 6.4(b) applies.",z.file.court);'
                b'foo("CrR 6.4(b): examination is for discovering a basis.",z.file.court);'
                b'labels={authorityLean:"Authority",punitiveness:"Punishment",empathyTarget:"Empathy",'
                b'analyticalStyle:"Evidence",socialDesirability:"Guarded",leadership:"Leadership",bias:"Disposition"};'
                b'mapper=q=>{return labels[q]??q};x.map(mapper).join(" \xc2\xb7 ")')
        result = {}
        quoted_display.collect('VersusApp', data, game._record, result)
        sources = {key[0] for key in result}
        self.assertEqual(len(sources), 11)
        self.assertIn('Under CrRLJ 6.3 the panel has been drawn. CrRLJ 6.4(b) applies.', sources)
        self.assertIn('CrRLJ 6.4(b): examination is for discovering a basis.', sources)
        self.assertIn('Evidence', sources)
        self.assertFalse(any('flag' in source for source in sources))
        other = {}
        quoted_display.collect('Other', data, game._record, other)
        self.assertFalse(other)


@unittest.skipUnless(shutil.which('node'), 'Node.js required')
class QuotedDisplayTests(unittest.TestCase):
    def test_only_complete_safe_display_quotes(self):
        candidate = game._Candidate('Known Evidence', 'test', 'test', (), 2, 1)
        outer = game._Candidate('The State offers “{0}”.', 'test', 'outer', ('{0}',), 2, 1)
        trait = game._Candidate('How they weigh evidence', 'test', 'trait', (), 2, 1)
        trait2 = game._Candidate('Would lead the room', 'test', 'trait2', (), 2, 1)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'package.json').write_text('{"type":"module"}')
            (root / 'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root / 'facade.js').write_bytes(game._localization('./vendor.js', [(candidate, '已知证物'), (outer, '检方提交“{0}”。'), (trait, '证据观点'), (trait2, '带领陪审团')]))
            (root / 'test.mjs').write_text('''import assert from 'node:assert/strict';
import {j,localize} from './facade.js';
const render = (children, props={}) => j.jsx('p',{...props,children}).props.children;
assert.equal(render('The State offers “Known Evidence”.'), '检方提交“已知证物”。');
assert.equal(render('前文 “Known Evidence” 后文'), '前文 “已知证物” 后文');
assert.equal(render('"Known Evidence"'), '"已知证物"');
assert.equal(render('「Known Evidence」'), '「已知证物」');
assert.equal(localize('How they weigh evidence · Would lead the room'), '证据观点 · 带领陪审团');
for (const text of ['“Known Evidence', '“Known Evidence” ”', '“Known “Evidence””', '“Known Evidence” \\\\x', '“unknown”']) assert.equal(render(text), text);
assert.equal(j.jsx('input',{value:'“Known Evidence”'}).props.value, '“Known Evidence”');
assert.equal(render('“Known Evidence”', {contentEditable:true}), '“Known Evidence”');
assert.equal(render('“Known Evidence”', {onClick:()=>{}}), '“Known Evidence”');
const node = {type:'b',props:{children:'x'}};
const mixed = render(['“Known Evidence”', node]);
assert.equal(mixed[0], '“已知证物”'); assert.equal(mixed[1], node);
''', encoding='utf8')
            subprocess.run(['node', str(root / 'test.mjs')], check=True)
