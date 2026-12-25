import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest

import game
import versus_enums


SCRIPT = '''import {j as e} from "./vendor.js";
const H='span';
const cases=[{caseId:'case',charges:[],severity:'felony',defendant:'N',court:'C',arraignment:{},trial:{}},
{caseId:'case2',charges:[],severity:'emergency',defendant:'N',court:'C',arraignment:{},trial:{}}];
const items=[{id:'e',title:'T',description:'D',source:'police',quality:8,disclosedByProsecution:true}];
const witnesses=[{id:'w',name:'N',role:'lay',statements:[]}];
const A=cases[0],r=witnesses[0],t=items[0];
export const out=[e.jsx(H,{variant:A.severity==='felony'?'danger':'warning',size:'sm',children:A.severity}),
e.jsx(H,{variant:r.role==='expert'?'info':r.role==='officer'?'danger':'secondary',size:'sm',children:r.role}),
e.jsxs('span',{children:[t.source," · probative ",t.quality]})];
export const original=[A.severity,r.role,t.source];
'''.encode()


@unittest.skipUnless(shutil.which('node'), 'Node.js required')
class VersusEnumTests(unittest.TestCase):
    def test_structural_collection_preserves_existing_and_skips_logic_values(self):
        found = {}
        game._record(found, 'felony', 'prior', 'prior-key', (), 2)
        old = found[('felony', ())].entry()['id']
        root = game._parse(SCRIPT, 'fixture').root_node
        versus_enums.collect('VersusApp', root, SCRIPT, game._walk, game._name, game._literal, game._record, found)
        for value in ('felony', 'emergency', 'police', 'lay'):
            self.assertIn((value, ()), found)
        self.assertNotIn(('danger', ()), found)
        self.assertNotIn(('officer', ()), found)
        self.assertEqual(found[('felony', ())].entry()['id'], old)

    def test_only_display_values_are_changed(self):
        def entry(source, key):
            return game._Candidate(source, 'test', key, (), 2, 1)
        records = [(entry('felony', 'renderer/VersusApp/visible enum/severity'), '重罪'),
                   (entry('lay', 'renderer/VersusApp/visible enum/role'), '普通证人'),
                   (entry('Police', 'old'), '警方'),
                   (entry('Medical', 'old'), '医疗'),
                   (entry('Goes to:', 'old'), '去向：'),
                   (entry('Wrongful taking', 'old'), '非法取走'),
                   (entry('Intent to deprive', 'old'), '剥夺意图')]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'package.json').write_text('{"type":"module"}')
            (root / 'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root / 'attorney-adventure-localization.js').write_bytes(game._localization('./vendor.js', records))
            result = versus_enums.patch(SCRIPT, 'VersusApp-12345678.js')
            (root / 'case.js').write_bytes(result)
            (root / 'check.mjs').write_text('''import assert from 'node:assert/strict';
import {out,original} from './case.js'; import {localize,versusEnum,j} from './attorney-adventure-localization.js';
assert.deepEqual(original,['felony','lay','police']);
assert.deepEqual(out.map(x=>x.props.children),['重罪','普通证人',['警方',' · probative ',8]]);
assert.equal(out[0].props.variant,'danger');
assert.equal(localize('police'),'police');
assert.equal(versusEnum('role','police'),'police');
assert.equal(versusEnum('source','medical'),'医疗');
assert.equal(localize('medical'),'medical');
assert.equal(versusEnum('severity','new_kind'),'new_kind');
const children=j.jsxs('span',{children:['Goes to: ','Wrongful taking · Intent to deprive']}).props.children;
assert.equal(Array.isArray(children)?children.join(''):children,'去向： 非法取走 · 剥夺意图');
''', encoding='utf8')
            subprocess.run(['node', str(root / 'check.mjs')], check=True)

    def test_unknown_script_unchanged(self):
        self.assertEqual(versus_enums.patch(b'const x=1;', 'VersusApp-12345678.js'), b'const x=1;')

    def test_unique_case_variant_is_reused_and_ambiguous_is_not(self):
        found = {}
        game._record(found, 'Police', 'prior', 'prior-key', (), 2)
        game._record(found, 'police', 'source', 'renderer/VersusApp/visible enum/source', (), 2)
        old = found[('Police', ())].entry()['id']
        versus_enums.finalize(found)
        self.assertNotIn(('police', ()), found)
        self.assertEqual(found[('Police', ())].entry()['id'], old)
        fresh = {}
        game._record(fresh, 'police', 'source', 'renderer/VersusApp/visible enum/source', (), 2)
        versus_enums.finalize(fresh)
        self.assertIn(('police', ()), fresh)
