import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, scoped_meaning

class ScopedMeaningTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_facade_separates_license_and_sentence(self):
        sentence = self.candidate("renderer/VersusApp/span/children", None)
        license_status = self.candidate(scoped_meaning.KEY, None)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "runtime.mjs").write_text("export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};")
            values = [(sentence, "SENTENCE"), (license_status, "LICENSE")]
            for source, domain, default, alternate in [
                ('Trust', 'trust account', 'CONFIDENCE', 'ACCOUNT'),
                ('Probation', 'bar probation', 'SUPERVISION', 'DISCIPLINE')
            ]:
                values.append((game._Candidate(source, "test", "general", (), 2, 1), default))
                key = "renderer/PracticeDashboard/" + domain
                values.append((game._Candidate(source, "test", key, (), 2, 1), alternate))
            (root / "facade.mjs").write_bytes(game._localization("./runtime.mjs", values))
            (root / "test.mjs").write_text("""
import assert from 'node:assert/strict';
import {j} from './facade.mjs';
const props = {children: 'Suspended', className: 'text-sm font-semibold text-red-500'};
assert.equal(j.jsx('span', props).children, 'SENTENCE');
assert.equal(j.jsx('p', props).children, 'LICENSE');
assert.equal(j.jsx('p', {...props, contentEditable: true}).children, 'Suspended');
assert.equal(j.jsx('span', {children:'Trust'}).children,'CONFIDENCE');
const icon = {type:'svg'};
const tab = j.jsxs(()=>{}, {'data-testid':'financial-tab-trust',children:[icon,'Trust']});
assert.equal(tab.children[0],icon);
assert.equal(tab.children[1],'ACCOUNT');
const status = j.jsx('span',{'data-aat-bar-probation':true,children:'Probation'});
assert.equal(status.children,'DISCIPLINE');
assert.ok(!('data-aat-bar-probation' in status));
assert.equal(j.jsx('span',{children:'Probation'}).children,'SUPERVISION');
""")
            subprocess.run(["node", str(root / "test.mjs")], check=True)

    def candidate(self,key,group):return game._Candidate('Suspended','test',key,(),2,1,group=group,position=(1,2))
    def test_split_preserves_original_and_uses_real_site(self):
        a=self.candidate('renderer/VersusApp/span/children',('release/build/assets/VersusApp-test.js','ui',1))
        b=self.candidate('renderer/PracticeDashboard/game data/label',('release/build/assets/PracticeDashboard-test.js','object',2))
        entry=a.entry();out=scoped_meaning.split([entry],{entry['id']:a},{a.group:[a],b.group:[b]})
        self.assertEqual(len(out),1);self.assertEqual(out[0].key,scoped_meaning.KEY)
        self.assertEqual(out[0].group,b.group);self.assertNotEqual(out[0].entry()['id'],entry['id'])
        self.assertEqual(scoped_meaning.split([entry],{entry['id']:a},{a.group:[a]}),[])
        self.assertEqual(scoped_meaning.split([entry],{entry['id']:a},{a.group:[a],b.group:[b,b]}),[])
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_target_only(self):
        script='const localization={scopedMeanings:'+json.dumps([['Suspended','执业资格暂停']],ensure_ascii=False)+'};'+scoped_meaning.RENDERER+'''
const assert=require('assert');
assert.equal(scopedMeaning('p',{className:'text-sm font-semibold text-red-500',children:'Suspended'}),'执业资格暂停');
assert.equal(scopedMeaning('span',{className:'text-sm font-semibold text-red-500',children:'Suspended'}),undefined);
assert.equal(scopedMeaning('p',{className:'text-sm font-semibold text-red-500',children:'Other'}),undefined);
assert.equal(scopedMeaning('p',{className:'text-sm font-semibold text-red-600',children:'Suspended'}),undefined);
'''
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'run.cjs';p.write_text(script,encoding='utf8');subprocess.run(['node',str(p)],check=True)
