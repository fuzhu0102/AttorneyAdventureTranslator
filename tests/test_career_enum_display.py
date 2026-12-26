import subprocess
import tempfile
import unittest
from pathlib import Path
import career_enum_display
import game


class CareerEnumDisplayTests(unittest.TestCase):
    def test_patches_only_proven_controls(self):
        data = b'''const x={name:c.name,"data-testid":`witness-interview-status-${c.id}`,children:[c.role?`${String(c.role).replace(/_/g," ")}. `:"",k]};'''
        patched = career_enum_display.patch(data, 'CaseWorkspaceView-abcdefgh.js')
        self.assertIn(b'__aatWitnessRole(c.role),k', patched)
        self.assertIn(b'name:c.name', patched)
        self.assertEqual(career_enum_display.patch(data, 'Other-abcdefgh.js'), data)
        chain = b'''const x={children:["CHAIN: ",h?.toUpperCase()]};'''
        self.assertIn(b'__aatCareerChain(h)', career_enum_display.patch(chain, 'ExhibitArtView-abcdefgh.js'))

    def test_public_interest_only_verified_site(self):
        data=b'const x={children:[charge," | ",n.publicInterest??"low"," public interest"]};const y={children:n.publicInterest};'
        out=career_enum_display.patch(data,'ExhibitArtView-abcdefgh.js')
        self.assertIn(b'__aatInterest(n.publicInterest??"low","interest")',out)
        self.assertIn(b'children:n.publicInterest',out)
        self.assertEqual(career_enum_display.patch(data,'Other-abcdefgh.js'),data)
        self.assertEqual(career_enum_display.patch(data.replace(b' public interest',b' something else'),'ExhibitArtView-abcdefgh.js'),data.replace(b' public interest',b' something else'))

    def test_public_interest_through_jsx(self):
        translations=[(game._Candidate(x,'test','renderer/Main game/visible status',(),2,1),v) for x,v in [('HIGH','高'),('MEDIUM','中'),('LOW','低')]]
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'package.json').write_text('{"type":"module"}')
            (p/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'facade.js').write_bytes(game._localization('./vendor.js',translations))
            (p/'check.js').write_text('''import assert from 'node:assert/strict';import {careerChain,j} from './facade.js';
for (const [input,expected] of [['high','高'],['medium','中'],['low','低']]) {
 const out=j.jsxs('div',{children:['Charge',' | ',careerChain(input,'interest'),' public interest']}).children.join('');
 assert.ok(out.includes(expected),out);
}
assert.equal(careerChain('unknown','interest'),'unknown');
assert.equal(careerChain('HIGH','interest'),'HIGH');
''',encoding='utf8')
            subprocess.run(['node',str(p/'check.js')],check=True)

    def test_witness_prep_role_scoped_to_card(self):
        data = 'const x={"data-testid":`witness-card-${l.id}`,children:[{children:l.name},{children:[l.role??"Witness"," · ",status]}]}; const y={children:l.role};'.encode()
        patched = career_enum_display.patch(data, 'CaseWorkspaceView-abcdefgh.js')
        self.assertIn(b'__aatPrepRole(l.role??"Witness")', patched)
        self.assertIn(b'children:l.name', patched)
        self.assertIn(b'const y={children:l.role}', patched)
        self.assertEqual(career_enum_display.patch(data, 'Other-abcdefgh.js'), data)

    def test_collects_only_case_witness_roles(self):
        data = b'''const records=[{id:'x',name:'N',role:"Head Chef, Luigi's Fine Dining",statements:[]},{id:'u',name:'N',role:'button'},{id:'v',name:'N',role:'arresting_officer',deposition:{}}];'''
        root = game._parse(data, 'fixture.js').root_node
        domains = {}
        career_enum_display.collect_roles('Main game', root, data, game._walk, game._name, game._literal, domains)
        self.assertEqual(domains['prep_witness_role'], {"Head Chef, Luigi's Fine Dining", 'arresting_officer'})
        self.assertNotIn('prep_witness_site', domains)

    def test_unique_role_and_chain_with_ambiguous_fallback(self):
        translations = [(game._Candidate('Witness','test','test',(),2,1),'证人'),
                        (game._Candidate('broken','test','test',(),2,1),'损坏'),
                        (game._Candidate('questionable','test','test',(),2,1),'存疑'),
                        (game._Candidate('QUESTIONABLE','test','test',(),2,1),'有疑点')]
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder); (p/'package.json').write_text('{"type":"module"}',encoding='utf8')
            (p/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};',encoding='utf8')
            (p/'facade.js').write_bytes(game._localization('./vendor.js',translations,dynamic_sources={'prep_witness_role':{'Witness'}}))
            (p/'check.js').write_text('''import {careerPrepRole as prep,careerWitnessRole as role,careerChain as chain} from './facade.js';
              if (prep('witness')!=='证人' || prep('unknown_role')!=='unknown_role' || prep('Cameron Lexington')!=='Cameron Lexington' || prep(null)!==null || role('witness')!=='证人。 ' || role('unknown_role')!=='unknown role. ' || chain('broken')!=='损坏' || chain('questionable')!=='有疑点' || chain('intact')!=='INTACT') process.exit(1);''',encoding='utf8')
            subprocess.run(['node',str(p/'check.js')],check=True)


if __name__ == '__main__': unittest.main()


class AdvocacyRiskTests(unittest.TestCase):
    def test_only_verified_badge(self):
        data=b'const v=e.jsxs(B,{variant:Ds(u.risk),size:"sm",className:"whitespace-nowrap",children:["Advocacy risk: ",u.risk]});const other=u.risk;'
        path='ArraignmentOverlay-abcdefgh.js'
        out=career_enum_display.patch(data,path)
        self.assertIn(b'children:["Advocacy risk: ",__aatAdvocacyRisk(u.risk,"interest")]',out)
        self.assertIn(b'const other=u.risk',out)
        self.assertEqual(career_enum_display.patch(data,'Other-abcdefgh.js'),data)
        self.assertEqual(career_enum_display.patch(data+data,path),data+data)
        game._parse(out,'test.js')
    def test_risk_values_and_unknown_fallback(self):
        js="const exact=new Map([['LOW','低'],['MEDIUM','中'],['HIGH','高']]);const localization={};"+career_enum_display.RENDERER+"""
const assert=require('node:assert/strict');
assert.equal(careerChain('low','interest'),'低');
assert.equal(careerChain('medium','interest'),'中');
assert.equal(careerChain('high','interest'),'高');
assert.equal(careerChain('unknown','interest'),'unknown');
assert.equal(careerChain('MEDIUM','interest'),'MEDIUM');
"""
        subprocess.run(['node','-'],input=js,text=True,encoding='utf8',check=True)
