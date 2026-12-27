import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import game
import glossary_patch
import trial_composites as tc

class GlossaryTests(unittest.TestCase):
    def test_patch_only_leaf_values_in_glossary_component(self):
        source=b'''import{j as m}from"./react-vendor-abcdefgh.js";
const A=({text:e,interactive:t=!0})=>{const a=[...x].sort(f),r=/word/g,o=e?e.split(r):[];return m.jsx("span",{children:o.map((c,d)=>{const u=c.toLowerCase(),l=a.find(h=>h.term.toLowerCase()===u);return l?t?m.jsx("span",{onClick:()=>handle(l.term),"data-tutorial-id":"glossary-term",title:l.definition,children:c},d):m.jsx("span",{title:l.definition,children:c},d):m.jsx("span",{children:c},d)})})};'''
        result=glossary_patch.patch(source,'release/build/assets/index-abcdefgh.js',game._FACADE_NAME)
        game._parse(result,'result')
        self.assertEqual(result.count(b'__attorneyGlossaryPart('),3)
        self.assertIn(b'onClick:()=>handle(l.term)',result)
        self.assertIn(b'title:l.definition',result)
        self.assertEqual(glossary_patch.patch(source,'Other-abcdefgh.js',game._FACADE_NAME),source)

    @unittest.skipUnless(shutil.which('node'),'Node.js required')
    def test_unique_parent_translation_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'package.json').write_text('{"type":"module"}',encoding='utf8')
            (root/'vendor.js').write_text('export const j={};',encoding='utf8')
            a=game._Candidate('Alpha affidavit succeeds.','ctx','key',(),2,1)
            b=game._Candidate('Affidavit','ctx','key2',(),2,1)
            (root/'facade.js').write_bytes(game._localization('./vendor.js',[(a,'甲宣誓书成立。'),(b,'宣誓书')],target='zh-CN'))
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';
import {localizeGlossaryPart as f} from './facade.js';
const terms=[{term:'Affidavit'}], parts=['Alpha ','affidavit',' succeeds.'];
assert.deepEqual(parts.map(p=>f('Alpha affidavit succeeds.',p,parts,terms)),['甲','宣誓书','成立。']);
const p=['Standard practice. The ','affidavit',' is the record; if it holds, the court makes the finding and moves on to release.'];
assert.equal(p.map(x=>f(p.join(''),x,p,terms)).join(''),'标准做法。宣誓书是案卷依据；如果内容成立，法庭将作出认定并继续处理释放事宜。');
assert.equal(f('Other affidavit text.','affidavit',['Other ','affidavit',' text.'],terms),'affidavit');
''',encoding='utf8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)

    @unittest.skipUnless(shutil.which('node'),'Node.js required')
    def test_combined_with_trial_composites_uses_glossary_parts(self):
        source=b'''const jsx=(type,props)=>({type,props});const m={jsx};
        const Kv=(e,t)=>{if(!e)return t;const n=e.trim();return n.length>220?`${n.slice(0,217)}...`:n};
        export const Component=({text:e,interactive:t=!0})=>{const a=globalThis.terms,r=/\\b(Bail)\\b/gi,o=e?e.split(r):[];return !e||a.length===0?m.jsx('fragment',{children:e}):m.jsx("span",{className:"relative",children:o.map((c,d)=>{const u=c.toLowerCase(),l=a.find(h=>h.term.toLowerCase()===u);return l?t?m.jsx("span",{onClick:()=>globalThis.clicked=l.term,"data-tutorial-id":"glossary-term",title:Kv(l.definition,l.term),children:c},d):m.jsx("span",{title:Kv(l.definition,l.term),children:c},d):m.jsx("span",{children:c},d)})})};'''
        name='release/build/assets/index-abcdefgh.js'
        glossary=glossary_patch.patch(source,name,game._FACADE_NAME)
        self.assertNotEqual(glossary,source)
        combined=tc.patch(glossary,name,game._parse,game._walk,game._FACADE_NAME)
        self.assertIn(b'__attorneyGlossaryPart(e,c,o,a)',combined)
        self.assertIn(b'=__attorneyTrialGlossaryParts(',combined)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'package.json').write_text('{"type":"module"}',encoding='utf8')
            (root/game._FACADE_NAME).write_text('''const table=new Map([['Ask for Bail now.','现在申请保释金。'],['Bail','保释金'],['Full definition','完整定义']]);
export function searchLocalize(x){return table.get(x)??x;}
const localization={trialPeopleRules:[]};
'''+tc.RENDERER+'\nexport {trialGlossaryParts,trialGlossaryFind,trialPeopleDescription};\n'+glossary_patch.javascript('zh-CN'),encoding='utf8')
            (root/'component.js').write_bytes(combined)
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';import {Component} from './component.js';
globalThis.terms=[{term:'Bail',definition:'Full definition'}];
const tree=Component({text:'Ask for Bail now.'});
assert.equal(tree.props.children.map(x=>x.props.children).join(''),'现在申请保释金。');
const term=tree.props.children.find(x=>x.props.onClick);assert.equal(term.props.title,'完整定义');
term.props.onClick();assert.equal(globalThis.clicked,'Bail');
''',encoding='utf8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)

if __name__=='__main__': unittest.main()
