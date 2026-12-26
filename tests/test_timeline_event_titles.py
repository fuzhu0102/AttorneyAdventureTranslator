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

    def test_case_log_writer_only_and_conditional_types(self):
        data = b'''const G=(e,t)=>{e.dayAdvanceLog||(e.dayAdvanceLog=[]),e.dayAdvanceLog.push(t),e.dayAdvanceLog.length>300&&e.dayAdvanceLog.splice(0,e.dayAdvanceLog.length-300)};G(e,{id:E(),date:e.currentDate,type:"charges_filed",message:"x",caseId:c});G(e,{id:E(),date:e.currentDate,type:m?"plea_offer_pending":"plea_offer_extended",message:"x",caseId:c});G(e,{id:E(),date:e.currentDate,type:"communication",message:"x"});G(e,{id:E(),date:e.currentDate,type:"offer_generated",message:"x",caseId:c});other(e,{id:E(),date:e.currentDate,type:"brady_disclosure",message:"x",caseId:c});'''
        self.assertEqual(t.collect('Main game',data),(set(),{'Charges Filed','Plea Offer Pending','Plea Offer Extended'}))
        self.assertEqual(t.collect('Main game',data.replace(b'dayAdvanceLog.push',b'other.push')),(set(),set()))

    def test_examples_bind_to_literal_type_and_hide_dynamic_expressions(self):
        data = b'''const G=(e,t)=>{e.dayAdvanceLog||(e.dayAdvanceLog=[]),e.dayAdvanceLog.push(t),e.dayAdvanceLog.length>300&&e.dayAdvanceLog.splice(0,e.dayAdvanceLog.length-300)};
G(e,{id:E(),date:e.currentDate,type:"trust_change",message:`Client trust changed for ${player.secret} by ${sensitiveValue}.`,caseId:c});
G(e,{id:E(),date:e.currentDate,type:"trust_change",message:`Client trust changed for ${player.secret} by ${sensitiveValue}.`,caseId:c});
G(e,{id:E(),date:e.currentDate,type:flag?"branch_a":"branch_b",message:"This message cannot be assigned safely.",caseId:c});
G(e,{id:E(),date:e.currentDate,type:"empty_sample",message:`${player.secret}`,caseId:c});'''
        examples = {'Prior': ['Existing entry']}
        root = game._parse(data, 'test.js').root_node
        _, titles = t.collect('Main game', data, root, examples)
        self.assertTrue({'Trust Change', 'Branch A', 'Branch B'} <= titles)
        self.assertEqual(examples['Trust Change'], ['Client trust changed for … by ….'])
        self.assertEqual(examples['Prior'], ['Existing entry'])
        self.assertNotIn('Branch A', examples)
        self.assertNotIn('Branch B', examples)
        self.assertNotIn('Empty Sample', examples)
        self.assertNotIn('secret', str(examples))
        self.assertNotIn('sensitiveValue', str(examples))

    def test_title_and_body_must_use_the_same_condition(self):
        data = b'''const G=(e,t)=>{e.dayAdvanceLog||(e.dayAdvanceLog=[]),e.dayAdvanceLog.push(t),e.dayAdvanceLog.length>300&&e.dayAdvanceLog.splice(0,e.dayAdvanceLog.length-300)};
G(e,{id:E(),date:d,type:f?"pending":"extended",message:f?"Internal approval pending.":"Offer sent to defense.",caseId:c});
G(e,{id:E(),date:d,type:f?"rejected":"approved",message:h?"Someone declined it.":"Someone accepted it.",caseId:c});
G(e,{id:E(),date:d,type:"deposition_denied",message:"Court declined to order a deposition. "+privateReport,caseId:c});'''
        examples = {}
        t.collect('Main game', data, examples=examples)
        self.assertEqual(examples, {'Pending': ['Internal approval pending.'],
                                    'Extended': ['Offer sent to defense.'],
                                    'Deposition Denied': ['Court declined to order a deposition.']})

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
