import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import game
import glossary_patch
import trial_composites as tc


class TrialCompositesTests(unittest.TestCase):
    def test_collect_only_merger_tables_and_preserve_existing(self):
        source = b'''const A=[{id:"a",term:"Bail",definition:"Definition A",category:"Procedure"}],
B=[{term:"Bail",definition:"Longer definition",category:"Procedure"}],
C=[{term:"Not visible",definition:"No",category:"Other"}];
const merge=()=>{const e=new Map;for(const t of A)e.set(t.term,t);for(const t of B){const i=e.get(t.term);if(i){e.set(t.term,{...i,definition:t.definition.length>i.definition.length?t.definition:i.definition});continue}}};'''
        out=[]
        tc.collect('Main game',game._parse(source,'index').root_node,source,game._walk,game._name,game._literal,
                   lambda dest, value, context, key, slots, priority, **kw: out.append((value,key,kw)), {})
        self.assertEqual({x[0] for x in out},{'Bail','Definition A','Longer definition','Procedure'})
        self.assertTrue(all(x[1]==tc.KEY and x[2]['preserve_existing'] for x in out))
        other=[]
        tc.collect('Other',game._parse(source,'index').root_node,source,game._walk,game._name,game._literal,lambda *x,**k:other.append(x),{})
        self.assertFalse(other)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_component_replay_preserves_click_and_translates_before_truncation(self):
        source=b'''const jsx=(type,props)=>({type,props});const m={jsx};
const Kv=(e,t)=>{if(!e)return t;const n=e.trim();return n.length>220?`${n.slice(0,217)}...`:n};
export const Component=({text:e,interactive:t=!0})=>{const a=globalThis.terms,r=/\\b(Bail)\\b/gi,o=e?e.split(r):[];return !e||a.length===0?m.jsx('fragment',{children:e}):m.jsx("span",{className:"relative",children:o.map((c,d)=>{const u=c.toLowerCase(),l=a.find(h=>h.term.toLowerCase()===u);return l?t?m.jsx("span",{onClick:()=>globalThis.clicked=l.term,"data-tutorial-id":"glossary-term",title:Kv(l.definition,l.term),children:c}):m.jsx("span",{title:Kv(l.definition,l.term),children:c}):m.jsx("span",{children:c})})})};'''
        patched=tc.patch(source,'index-test.js',game._parse,game._walk,'facade.js')
        self.assertNotEqual(patched,source)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'package.json').write_text('{"type":"module"}')
            translations={'Ask for Bail now.':'现在申请保释金。','Bail':'保释金','D'*230:'完整定义'}
            facade='const table=new Map('+json.dumps(list(translations.items()),ensure_ascii=False)+');export function searchLocalize(x){return table.get(x)??x;}\n'+tc.RENDERER+'\nexport {trialGlossaryParts,trialGlossaryFind,trialPeopleDescription};'
            (root/'facade.js').write_text(facade,encoding='utf8')
            (root/'component.js').write_bytes(patched)
            (root/'test.mjs').write_text('''import assert from 'node:assert/strict';import {Component} from './component.js';
globalThis.terms=[{term:'Bail',definition:'D'.repeat(230)}];
let tree=Component({text:'Ask for Bail now.'});assert.equal(tree.props.children.map(x=>x.props.children).join(''),'现在申请保释金。');
let term=tree.props.children.find(x=>x.props.onClick);assert.equal(term.props.title,'完整定义');term.props.onClick();assert.equal(globalThis.clicked,'Bail');
tree=Component({text:'Unknown Bail sentence.'});assert.equal(tree.props.children.map(x=>x.props.children).join(''),'Unknown Bail sentence.');
''',encoding='utf8')
            subprocess.run(['node',str(root/'test.mjs')],check=True)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_combined_glossary_patch_translates_multi_term_sentence(self):
        source=b'''const jsx=(type,props)=>({type,props});const m={jsx};
const Kv=(e,t)=>{if(!e)return t;const n=e.trim();return n.length>220?`${n.slice(0,217)}...`:n};
export const Component=({text:e,interactive:t=!0})=>{const a=globalThis.terms,r=/\\b(Bail|Probation)\\b/gi,o=e?e.split(r):[];return !e||a.length===0?m.jsx('fragment',{children:e}):m.jsx("span",{className:"relative",children:o.map((c,d)=>{const u=c.toLowerCase(),l=a.find(h=>h.term.toLowerCase()===u);return l?t?m.jsx("span",{onClick:()=>globalThis.clicked=l.term,"data-tutorial-id":"glossary-term",title:Kv(l.definition,l.term),children:c},d):m.jsx("span",{title:Kv(l.definition,l.term),children:c},d):m.jsx("span",{children:c},d)})})};'''
        name='release/build/assets/index-abcdefgh.js'
        glossary=glossary_patch.patch(source,name,game._FACADE_NAME)
        self.assertNotEqual(glossary,source)
        combined=tc.patch(glossary,name,game._parse,game._walk,game._FACADE_NAME)
        self.assertIn(b'__attorneyGlossaryPart(e,c,o,a)',combined)
        self.assertIn(b'=__attorneyTrialGlossaryParts(',combined)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'package.json').write_text('{"type":"module"}',encoding='utf8')
            table=[
                ['The court denied Bail and Probation.','法院驳回了保释金和缓刑。'],
                ['Bail','保释金'],['Probation','缓刑'],
                ['Bail definition','保释金解释'],['Probation definition','缓刑解释'],
            ]
            (root/game._FACADE_NAME).write_text(
                'const table=new Map('+json.dumps(table,ensure_ascii=False)+');\n'
                'export function searchLocalize(x){return table.get(x)??x;}\n'
                'const localization={trialPeopleRules:[]};\n'
                +tc.RENDERER+'\nexport {trialGlossaryParts,trialGlossaryFind,trialPeopleDescription};\n'
                +glossary_patch.javascript('zh-CN'),encoding='utf8')
            (root/'component.js').write_bytes(combined)
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';
import {Component} from './component.js';
globalThis.terms=[
  {term:'Bail',definition:'Bail definition'},
  {term:'Probation',definition:'Probation definition'},
];
const tree=Component({text:'The court denied Bail and Probation.'});
assert.equal(tree.props.children.map(x=>x.props.children).join(''),'法院驳回了保释金和缓刑。');
const terms=tree.props.children.filter(x=>x.props.onClick);
assert.equal(terms.length,2);
assert.equal(terms[0].props.title,'保释金解释');
assert.equal(terms[1].props.title,'缓刑解释');
terms[0].props.onClick();assert.equal(globalThis.clicked,'Bail');
terms[1].props.onClick();assert.equal(globalThis.clicked,'Probation');
''',encoding='utf8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)

    def test_patch_falls_back_when_generated_script_fails_parse(self):
        source=b'''const jsx=(type,props)=>({type,props});const m={jsx};
        const Kv=(e,t)=>{if(!e)return t;const n=e.trim();return n.length>220?`${n.slice(0,217)}...`:n};
        export const Component=({text:e,interactive:t=!0})=>{const a=globalThis.terms,r=/\\b(Bail)\\b/gi,o=e?e.split(r):[];return !e||a.length===0?m.jsx('fragment',{children:e}):m.jsx("span",{className:"relative",children:o.map((c,d)=>{const u=c.toLowerCase(),l=a.find(h=>h.term.toLowerCase()===u);return l?t?m.jsx("span",{onClick:()=>globalThis.clicked=l.term,"data-tutorial-id":"glossary-term",title:Kv(l.definition,l.term),children:c},d):m.jsx("span",{title:Kv(l.definition,l.term),children:c},d):m.jsx("span",{children:c},d)})})};'''
        def rejecting_parse(data, path):
            if b'__attorneyTrialGlossary' in data:
                raise ValueError('syntax error')
            return game._parse(data, path)
        self.assertEqual(tc.patch(source,'index-test.js',rejecting_parse,game._walk,'facade.js'),source)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_glossary_regex_is_cached_per_terms_array(self):
        script='''const localization={};
const table=new Map([['Ask for Bail now.','现在申请保释金。'],['Bail','保释金']]);
function searchLocalize(x){return table.get(x)??x;}
let patternCount=0;const RealRegExp=RegExp;globalThis.RegExp=function(...args){patternCount++;return new RealRegExp(...args);};RegExp.prototype=RealRegExp.prototype;
''' + tc.RENDERER + '''
const assert=require('node:assert/strict');
const terms=[{term:'Bail',definition:'D'}];
const original=/\\b(Bail)\\b/gi;
const first=trialGlossaryParts('Ask for Bail now.',terms,original);
const second=trialGlossaryParts('Ask for Bail now.',terms,original);
assert.deepEqual(first,['现在申请','保释金','。']);assert.deepEqual(second,first);
assert.equal(patternCount,1);
assert.equal(trialGlossaryFind(terms,'bail'),terms[0]);
assert.equal(trialGlossaryFind(terms,'保释金'),terms[0]);
assert.equal(trialGlossaryFind(terms,'unknown'),undefined);
trialGlossaryParts('Ask for Bail now.',[{term:'Bail',definition:'D'}],original);
assert.equal(patternCount,2);
'''
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_person_background_with_known_and_unknown_charge(self):
        script = '''const localization={trialPeopleRules:[['Charged with {0}.','被控{0}。'],['Held in the county jail.','关押于县看守所。'],['Not in custody.','未被羁押。']]};
const careerDisplayProps=(tag,props)=>({children:props.children==='Driving Under the Influence'?'酒后驾驶':props.children});\n'''+tc.RENDERER+'''
const assert=require('assert');assert.equal(trialPeopleDescription('Charged with Driving Under the Influence. Held in the county jail.'),'被控酒后驾驶。 关押于县看守所。');
assert.equal(trialPeopleDescription('Charged with Unknown. Not in custody.'),'被控Unknown。 未被羁押。');
assert.equal(trialPeopleDescription('Unrelated description.'),'Unrelated description.');'''
        subprocess.run(['node','-'],input=script,check=True,text=True,encoding='utf8')


if __name__=='__main__': unittest.main()
