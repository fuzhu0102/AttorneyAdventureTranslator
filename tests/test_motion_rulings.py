import shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, motion_rulings

class MotionRulingTests(unittest.TestCase):
    def test_scan_expands_conditional_without_business_identifiers(self):
        data = b'''function judge(t,s){const x="Counsel does not resist.";const y=`Granted. ${t.ground.label} lies here: ${f(t.ground.argument)} ${k}${s.concedes?"":" I am not persuaded by it."} ${p}`;return {excludedEvidenceIds:[],barredTags:[],filingCredibility:0,type:"MOTION_FOR_CONTINUANCE"}}const g={id:"prep",label:"Additional time needed to prepare",argument:"Counsel needs time.",liesAgainst:()=>true};'''
        root = game._parser().parse(data).root_node
        found = dict(motion_rulings.candidates('VersusApp',root,data,game._walk,game._name,game._literal,game._decode_segment))
        self.assertIn('Granted. {0} lies here: {1} {2} I am not persuaded by it. {3}', found)
        self.assertIn('Counsel needs time.', found)
        self.assertNotIn('counsel needs time.', found)
        self.assertNotIn('prep', found)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_nested_display_preserves_original_value(self):
        def c(source,tokens=()): return game._Candidate(source,'test','key/'+source,tokens,2,3)
        pairs=[(c('Granted. {0} lies here: {1} {2} {3}',tuple('{%d}'%i for i in range(4))),'批准。{0}：{1} {2} {3}'),(c('Additional time needed to prepare'),'需要额外准备时间'),(c('Counsel needs time.'),'律师需要时间。'),(c('Counsel does not resist.'),'对方不反对。'),(c('The trial date is continued.'),'审判延期。'),(c('Denied. There is something in {0}, and on a fuller record I might take it. {1} On what is in front of me, that is the better of the two positions. {2}', ('{0}','{1}','{2}')),'驳回。{0}：{1} 最终：{2}'),(c('The trial date stands.'),'审判日期不变。')]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'package.json').write_text('{"type":"module"}'); (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({props:p}),jsxs:(t,p)=>({props:p})};'); (root/'facade.js').write_bytes(game._localization('./vendor.js',pairs,target='zh-CN'))
            (root/'run.mjs').write_text('''import assert from 'node:assert/strict'; import {j} from './facade.js'; const original='Granted. Additional time needed to prepare lies here: counsel needs time. Counsel does not resist. The trial date is continued.'; assert.equal(j.jsx('p',{children:original}).props.children,'批准。需要额外准备时间：律师需要时间。 对方不反对。 审判延期。'); assert.ok(original.startsWith('Granted.')); const denied='Denied. There is something in additional time needed to prepare, and on a fuller record I might take it. Counsel does not resist. On what is in front of me, that is the better of the two positions. The trial date stands.'; assert.equal(j.jsx('p',{children:denied}).props.children,'驳回。需要额外准备时间：对方不反对。 最终：审判日期不变。');''',encoding='utf8')
            subprocess.run(['node',str(root/'run.mjs')],check=True)
    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_ri_argument_aliases_are_scoped_and_unambiguous(self):
        def c(source,tokens=()): return game._Candidate(source,'test','key/'+source,tokens,2,3)
        template='Denied. {0} does not reach {1}: counsel contends {2}, and nothing in {3} answers that description. {4}The ground fails on its own terms. {5} I do not reach that.'
        pairs=[(c(template,tuple('{%d}'%i for i in range(6))),'{0}|{1}|{2}|{3}|{4}|{5}。'),
               (c('Ambiguous.'),'甲。'),(c('Ambiguous;'),'乙；'),
               (c('Exact value.'),'候选。'),(c('exact value'),'精确')]
        pairs.extend((c(f'Argument {i}.'),f'论证{i}。') for i in range(14))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'package.json').write_text('{"type":"module"}'); (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({props:p}),jsxs:(t,p)=>({props:p})};'); (root/'facade.js').write_bytes(game._localization('./vendor.js',pairs,target='zh-CN'))
            (root/'run.mjs').write_text("""import assert from 'node:assert/strict'; import {j,localize} from './facade.js';
const render = v => j.jsx('p',{children:`Denied. A does not reach B: counsel contends ${v}, and nothing in C answers that description. The ground fails on its own terms. D I do not reach that.`}).props.children;
for(let i=0;i<14;i++) assert.ok(render(`argument ${i}`).includes(`|论证${i}|`));
assert.ok(render('ambiguous').includes('|ambiguous|'));
assert.ok(render('exact value').includes('|精确|'));
assert.equal(localize('argument 0'),'argument 0');
""",encoding='utf8'); subprocess.run(['node',str(root/'run.mjs')],check=True)

if __name__ == '__main__': unittest.main()
