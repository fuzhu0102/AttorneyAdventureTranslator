import json, subprocess, tempfile, unittest
from pathlib import Path
import game

class InlineSlotTests(unittest.TestCase):
    def test_static_and_conditional_extraction_rejects_controls(self):
        source=b'''import {j as e} from "./react-vendor-abcdef01.js";
e.jsxs("p",{children:["Today is ",e.jsx("strong",{children:date})," in court."]});
e.jsxs("p",{children:["There is ",e.jsx("em",{children:n}),flag?" case waiting.":" cases waiting."]});
e.jsxs("button",{children:["Send ",e.jsx("strong",{children:x})," now."]});
e.jsxs("p",{children:["Visit ",e.jsx("a",{href:url,children:x})," now."]});
e.jsxs("p",{children:["Name ",dynamic,e.jsx("strong",{children:x})," today."]});'''
        tree=game._parse(source,'test.js');aliases,_=game._jsx_imports(tree.root_node,source)
        static,deferred=game._inline_skeletons(tree.root_node,source,aliases)
        self.assertEqual(static,{('p','Today is {0} in court.')})
        self.assertEqual(deferred,{('p','There is {0} case waiting.'),('p','There is {0} cases waiting.')})

    def test_reordering_reuses_original_elements_without_capture(self):
        c=game._Candidate('Today is {0} in court.','x','key',('{0}',),2,1,variable_types=('inline',))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'package.json').write_text('{"type":"module"}');(p/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (p/'f.js').write_bytes(game._localization('./vendor.js',[(c,'法庭上的{0}是今天。')],inline_skeletons={('p',c.source)}))
            (p/'t.mjs').write_text('''import assert from "node:assert/strict";import {j} from "./f.js";
const el=j.jsx("strong",{children:"Private Name"});const raw=["Today is ",el," in court."];let x=j.jsxs("p",{children:raw}).props.children;assert.deepEqual(x,["法庭上的",el,"是今天。"]);assert.equal(x[1],el);
assert.deepEqual(j.jsxs("button",{children:raw}).props.children,raw);assert.deepEqual(j.jsxs("p",{hidden:true,children:raw}).props.children,raw);
''',encoding='utf8');subprocess.run(['node',str(p/'t.mjs')],check=True)

    def test_static_collection_does_not_change_previous_id(self):
        source=b'import {j as e} from "./react-vendor.js";e.jsx("button",{children:"Existing button"});'
        dest={};game._script_candidates(source,'CaseWorkspaceView-12345678.js',dest,{})
        self.assertEqual(next(iter(dest.values())).entry()['id'],'284fc65333b81529bbdd8023b557af17')

    def test_deferred_slot_capture_contains_only_static_skeleton(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'package.json').write_text('{"type":"module"}');(p/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            source='The next hearing is {0} for filing.'
            (p/'f.js').write_bytes(game._localization('./vendor.js',[],observations=[],inline_skeletons={('p',source)}))
            (p/'t.mjs').write_text('''import assert from "node:assert/strict";const seen=[];globalThis.attorneyTranslationCapture={record:x=>seen.push(x)};let flush;globalThis.addEventListener=(x,f)=>{if(x==="pagehide")flush=f};const {j}=await import("./f.js");const el=j.jsx("strong",{children:"Sensitive Person"});j.jsxs("p",{children:["The next hearing is ",el," for filing."]});flush();assert.equal(seen.length,1);assert.equal(seen[0].kind,"slot");assert.equal(seen[0].text,"The next hearing is {0} for filing.");assert.ok(!JSON.stringify(seen).includes("Sensitive Person"));''',encoding='utf8');subprocess.run(['node',str(p/'t.mjs')],check=True)
    def test_untranslated_inline_falls_back_without_fragment_capture(self):
        def candidate(source): return game._Candidate(source,'test','key/'+source,(),3,1)
        original='Are you sure you want to begin the day? You have logged {0} planner actions and used {1} of {2} hours today.'
        pairs=[(candidate('Are you sure you want to begin the day? You have logged'),'确定开始？已记录'),(candidate(' planner actions and used '),' 项并使用 '),(candidate(' of '),' / '),(candidate(' hours today.'),' 小时。')]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'package.json').write_text('{"type":"module"}');(p/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (p/'f.js').write_bytes(game._localization('./vendor.js',pairs,observations=[],inline_skeletons={('p',original)}))
            (p/'t.mjs').write_text('''import assert from "node:assert/strict";const seen=[];globalThis.attorneyTranslationCapture={record:x=>seen.push(x)};let flush;globalThis.addEventListener=(e,f)=>{if(e==="pagehide")flush=f};const {j}=await import("./f.js");const a=j.jsx("strong",{children:0}),b=j.jsx("strong",{children:0}),c=j.jsx("strong",{children:11});const out=j.jsxs("p",{children:["Are you sure you want to begin the day? You have logged"," ",a," planner actions and used ",b," of ",c," hours today."]}).props.children;const flat=x=>Array.isArray(x)?x.map(flat).join(""):typeof x==="object"?flat(x.props.children):String(x);assert.equal(flat(out),"确定开始？已记录 0 项并使用 0 / 11 小时。");j.jsx("p",{children:"Another untranslated sentence."});flush();assert.equal(seen.filter(x=>x.kind==="slot").length,1);assert.equal(seen.find(x=>x.kind==="slot").text,"Are you sure you want to begin the day? You have logged {0} planner actions and used {1} of {2} hours today.");assert.ok(seen.some(x=>x.text==="Another untranslated sentence."));assert.ok(!seen.some(x=>x.text.includes("planner actions and used" ) && x.kind!=="slot"));''',encoding='utf8');subprocess.run(['node',str(p/'t.mjs')],check=True)
