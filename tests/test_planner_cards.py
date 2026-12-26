import json,shutil,subprocess,tempfile,unittest
from pathlib import Path
import game,planner_display

class PlannerCardsTests(unittest.TestCase):
 def fixture(self):
  return b'''const table={prepare_case:1,prepare_depositions:1,negotiate:1,investigate:1,research:1,client_meeting:1,arrange_interpreter:1,file_continuance:1};const unused={plannerAction:{replace() {}}};const maker=()=>{let r=[];r.push({id:"a",title:"A",detail:"D",action:"prepare_case",consequence:"x"});r.push({id:"b",title:"B",detail:"D",action:"review_referrals",consequence:"x"});return [1].map(x=>{r.push({id:"c",title:"C",detail:"D",action:"attend_court",consequence:"x"});return r})};const other=()=>{let z=[];z.push({id:"d",title:"D",detail:"D",action:"not_planner",consequence:"x"})};const shown=x=>x.plannerAction.replace(/_/g," ");'''
 def test_domain_scoped(self):
  data=self.fixture();root=game._parse(data,'fixture.js').root_node;actions=planner_display.actions('Main game',data,root)
  self.assertIn('review referrals',actions);self.assertIn('attend court',actions);self.assertNotIn('not planner',actions);self.assertEqual(planner_display.actions('Other',data,root),set())
 def test_minute_patch_is_unique_and_scoped(self):
  data=b'e.jsx("span",{className:"available-options__tag available-options__tag--hours",children:[Math.round(r(h.action)*60),"m"]});'
  name='PracticeDashboard-abcdefgh.js';patched=planner_display.patch(data,name)
  self.assertIn(b'__aatPlannerMinutes(Math.round(r(h.action)*60))',patched)
  self.assertEqual(planner_display.patch(data,'Other.js'),data);self.assertEqual(planner_display.patch(data+data,name),data+data)
  dest={};planner_display.collect('PracticeDashboard',data,game._record,dest);self.assertIn((planner_display.MINUTES_SOURCE,('{0}',)),dest)
 def test_minute_rules_reuse_unique_existing_key(self):
  old=game._Candidate('{0} min','existing','renderer/CaseWorkspaceView/td/children',('{0}',),2,1)
  other=game._Candidate('{0} min','other',planner_display.MINUTES_KEY,('{0}',),2,1)
  self.assertEqual(planner_display.minute_rules([(old,'{0}分钟')]),[('{0} min','{0}分钟')])
  self.assertEqual(planner_display.minute_rules([(old,'{0}分钟'),(other,'{0}分')]),[])
 @unittest.skipUnless(shutil.which('node'),'Node unavailable')
 def test_patched_jsx_runtime(self):
  data=b'e.jsx("span",{className:"available-options__tag available-options__tag--hours",children:[Math.round(r(h.action)*60),"m"]})'
  patched=planner_display.patch(data,'PracticeDashboard-abcdefgh.js').decode().split('\n',1)[1]
  runtime='const localization={plannerMinutes:[["{0} min","{0}分钟"]]};'+planner_display.RENDERER+'\nconst __aatPlannerMinutes=plannerMinutes;const e={jsx:(t,p)=>p};const h={action:"review_referrals"};const r=()=>2;console.log(JSON.stringify('+patched+'));'
  output=json.loads(subprocess.run(['node','-e',runtime],capture_output=True,text=True,encoding='utf8',check=True).stdout)
  self.assertEqual(output['children'],'120分钟')
 @unittest.skipUnless(shutil.which('node'),'Node unavailable')
 def test_render_minutes_and_whole_action(self):
  js='const localization={plannerMinutes:[["{0} min","{0}分钟"]],plannerActions:[["review referrals","审查转介"]]};'+planner_display.RENDERER+'''\nconsole.log(JSON.stringify([plannerMinutes(60),plannerMinutes(120),plannerDisplay("Review Referrals"),plannerDisplay("Unknown Action"),plannerMinutes("60")]));'''
  result=json.loads(subprocess.run(['node','-e',js],capture_output=True,text=True,encoding='utf8',check=True).stdout)
  self.assertEqual(result,['60分钟','120分钟','审查转介',None,'60m'])
 @unittest.skipUnless(shutil.which('node'),'Node unavailable')
 def test_no_translation_fallback(self):
  js='const localization={};'+planner_display.RENDERER+'\nconsole.log(plannerMinutes(60));'
  self.assertEqual(subprocess.run(['node','-e',js],capture_output=True,text=True,check=True).stdout.strip(),'60m')
class PlannerWitnessTests(unittest.TestCase):
 def test_patch_only_confirmed_detail_and_unique(self):
  data=b'e.jsx("p",{className:"available-options__detail",children:h.detail});'
  patched=planner_display.patch(data,'PracticeDashboard-abcdefgh.js')
  self.assertIn(b'children:__aatPlannerWitnessDetail(h)',patched)
  self.assertEqual(planner_display.patch(data+data,'PracticeDashboard-abcdefgh.js'),data+data)
  self.assertEqual(planner_display.patch(data.replace(b'h.detail}',b'h.detailExtra}'),'PracticeDashboard-abcdefgh.js'),data.replace(b'h.detail}',b'h.detailExtra}'))
  game._parse(patched,'fixture')
 @unittest.skipUnless(shutil.which('node'),'Node unavailable')
 def test_nested_and_unknown_fallback(self):
  js="const localization={};"+planner_display.RENDERER+"""
function template(s){return s.replace('2 still to book.','2 尚待安排。')}
function localize(s){return s.replace('1 of 3 witness interviews booked on CASE-1 — ','已预约 CASE-1：').replace(' Each planned action books one more, so this stays on the list until they are all booked.',' 尾句。')}
const sentence='1 of 3 witness interviews booked on CASE-1 — 2 still to book. Each planned action books one more, so this stays on the list until they are all booked.';
console.log(JSON.stringify([plannerWitnessDetail({action:'schedule_witness_interviews',detail:sentence}),plannerWitnessDetail({action:'other',detail:sentence}),plannerWitnessDetail({action:'schedule_witness_interviews',detail:'2 still to book.'})]));
"""
  result=json.loads(subprocess.run(['node','-e',js],capture_output=True,text=True,encoding='utf8',check=True).stdout)
  self.assertEqual(result[0],'已预约 CASE-1：2 尚待安排. 尾句。')
  self.assertIn('2 still to book',result[1]);self.assertEqual(result[2],'2 still to book.')
if __name__=='__main__':unittest.main()
