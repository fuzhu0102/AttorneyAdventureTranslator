import shutil,subprocess,tempfile,unittest
from pathlib import Path
import game,timeline_event_titles as t

class TimelineTitleTests(unittest.TestCase):
    def test_proven_table_and_exclusions(self):
        text=b'''const ee={court_appearance_logged:"HEARING",offer_generated:"PLEA_OFFER",calendar_event_scheduled:"HEARING",planner_prepare_case:"DISCOVERY",planner_blocked:"OTHER"},H=new Set(["calendar_event_scheduled","offer_generated"]);return S.filter(T=>T.caseId===t).forEach(T=>{if(!T?.type||H.has(T.type))return;const M=G=>{const U=(G.startsWith("planner_")?G.slice(8):G).replace(/_/g," ").replace(/\\b\\w/g,J=>J.toUpperCase());return G.startsWith("planner_")?`Planner: ${U}`:U};P({type:ee[T.type]??"OTHER",title:M(T.type)})});'''
        p,e=t.collect('CaseWorkspaceView',text)
        self.assertEqual(p,{'Prepare Case','Blocked'})
        self.assertEqual(e,{'Court Appearance Logged'})
        self.assertEqual(t.collect('CaseWorkspaceView',text.replace(b'H.has(T.type)',b'H.has(T.other)')),(set(),set()))
        self.assertEqual(t.collect('Other',text),(set(),set()))

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_reuse_is_limited_to_timeline_title(self):
        def c(src,key,tokens=()):return game._Candidate(src,'test',key,tokens,2,1)
        tr=[(c('Planner: {0}','renderer/timeline display',('{0}',)),'计划：{0}'),(c('prepare case','old/action'),'准备案件'),(c('Approval Denied',t.KEY),'审批拒绝')]
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js',tr,dynamic_sources={'timeline_planner_titles':{'Prepare Case'},'timeline_event_titles':{'Approval Denied'}}))
            (p/'t.mjs').write_text('''import assert from 'node:assert/strict';import {j,localize} from './f.js';
assert.equal(j.jsx('span',{className:'timeline-entry-title',children:'Planner: Prepare Case'}).children,'计划：准备案件');
assert.equal(j.jsx('span',{className:'timeline-entry-title',children:'Approval Denied'}).children,'审批拒绝');
assert.equal(localize('Approval Denied'),'Approval Denied');''',encoding='utf8')
            subprocess.run(['node',str(p/'t.mjs')],check=True)

if __name__=='__main__':unittest.main()
