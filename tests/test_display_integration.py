import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import engine, game, portal_display, relationship_display, scoped_meaning


class DisplayIntegrationTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_generated_facade_scopes_controls_and_relationships(self):
        pairs=[('Open','renderer/Test/children','GENERIC OPEN'),('Decline','renderer/Test/children','GENERIC DECLINE'),
               ('Open',scoped_meaning.OPEN_ACTION_KEY,'OPEN ACTION'),('Decline',scoped_meaning.INTAKE_KEY,'INTAKE'),
               ('Decline',scoped_meaning.CALL_KEY,'CALL'),('Open',scoped_meaning.OPEN_TRAIT_KEY,'TRAIT'),
               ('Strength: ',relationship_display.KEY,'REL SCORE: '),('Source: ',relationship_display.KEY,'REL SOURCE: '),
               ('Case record',relationship_display.KEY,'RECORD'),('trial',portal_display.STATUS_KEY,'PORTAL TRIAL'),
               ('charging',portal_display.TYPE_KEY,'PORTAL CHARGE'),
               (portal_display.HEADER,portal_display.KEY,'{0} accuses {1}; incident {2}; agency {3}:'),
               (portal_display.COUNT,portal_display.KEY,'Charge {0}: {1}.'),
               (portal_display.CLOSE_NO_STATUTE,portal_display.KEY,'Peace of {0}.'),
               (portal_display.STATE,portal_display.AGENCY_KEY,'STATE')]
        translated=[(game._Candidate(src,'test',key,(),2,1),value) for src,key,value in pairs]
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js',translated,target='zh-CN'))
            (p/'t.mjs').write_text('''import assert from 'node:assert/strict';import {j,portalEnum,portalContent} from './f.js';
const C=()=>null;
assert.equal(j.jsx(C,{'data-testid':'case-need-action-1','data-opens-case-tab':'x',children:'Open'}).children,'OPEN ACTION');
assert.equal(j.jsx(C,{'data-testid':'intake-decline-assignment-btn',children:'Decline'}).children,'INTAKE');
for(const [prop,source,expected] of [['data-aat-call-decline','Decline','CALL'],['data-aat-juror-openness','Open','TRAIT']]){const result=j.jsx('span',{[prop]:true,children:source});assert.equal(result.children,expected);assert.ok(!(prop in result));}
assert.equal(j.jsx('button',{children:'Open'}).children,'GENERIC OPEN');assert.equal(j.jsx('button',{children:'Decline'}).children,'GENERIC DECLINE');
const score=j.jsxs('span',{'data-aat-relationship':true,className:'relationship-meta-item',children:['Strength: ',50,'/100']});assert.deepEqual(score.children,['REL SCORE: ',50,'/100']);assert.ok(!('data-aat-relationship' in score));
assert.deepEqual(j.jsxs('span',{'data-aat-relationship':true,className:'relationship-meta-item',children:['Source: ','Case record']}).children,['REL SOURCE: ','RECORD']);
assert.notDeepEqual(j.jsxs('span',{className:'evidence-meta',children:['Strength: ',50,'/100']}).children,['REL SCORE: ',50,'/100']);
assert.equal(portalEnum('status','trial'),'PORTAL TRIAL');assert.equal(portalEnum('type','charging'),'PORTAL CHARGE');assert.equal(portalEnum('status','unknown'),'unknown');
const doc='State of Blorshington charges Alex, arising from incident X referred by the Police:\\nCount 1: Theft.\\nAgainst the peace and dignity of the State of Blorshington.';
assert.match(portalContent(doc),/^STATE accuses Alex/);assert.equal(portalContent('Unrecognized document'),'Unrecognized document');
assert.equal(j.jsx('span',{children:'trial'}).children,'trial');
''',encoding='utf8')
            subprocess.run(['node',str(p/'t.mjs')],check=True)

    def test_builtin_requests_have_scoped_legal_terms(self):
        for source,term in [('Arraignment begins today.','arraignment'),('Impeach the witness with evidence.','impeach')]:
            e={'id':'a','source':source,'key':'renderer/TrialView/span/children'}
            text=engine._llm_text([e],{},'zh-CN','context')
            row=json.loads(text.rsplit('待处理条目：',1)[1])[0]
            self.assertIn('term_senses',row);self.assertIn(term,str(row['term_senses']).lower())
            suppressed=engine._llm_text([e],{'glossary':term+' = X'},'zh-CN','context')
            self.assertNotIn('term_senses',json.loads(suppressed.rsplit('待处理条目：',1)[1])[0])
        political={'id':'p','source':'Impeach the president in Congress.','key':'renderer/TrialView/span/children'}
        self.assertNotIn('term_senses',json.loads(engine._llm_text([political],{},'zh-CN','context').rsplit('待处理条目：',1)[1])[0])

if __name__=='__main__':unittest.main()
