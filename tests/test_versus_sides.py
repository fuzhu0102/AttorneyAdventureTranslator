import json,shutil,subprocess,unittest,tempfile
from pathlib import Path
import game
import versus_sides

class VersusSidesTests(unittest.TestCase):
 def fixture(self):
  return b'''const K={defense:"Defense",prosecution:"The State"};const a={className:"text-lg font-black tracking-widest uppercase",style:{color:se(t)},children:K[t]};const b={className:"text-xs uppercase tracking-widest",style:{color:se(s)},children:K[s]};const untouched={children:K[t]};'''
 def test_structure_and_fallback(self):
  d=self.fixture();p=versus_sides.patch(d,'VersusApp-abcdefgh.js');self.assertIn(b'__aatVersusSide(t,K[t])',p);self.assertIn(b'__aatVersusSide(s,K[s])',p);self.assertIn(b'untouched={children:K[t]}',p)
  self.assertEqual(versus_sides.patch(d,'Other-abcdefgh.js'),d)
  changed=d.replace(b'prosecution:"The State"',b'prosecution:"Prosecutor"');self.assertEqual(versus_sides.patch(changed,'VersusApp-abcdefgh.js'),changed)
  duplicate=d+d;self.assertEqual(versus_sides.patch(duplicate,'VersusApp-abcdefgh.js'),duplicate)
 def test_examiner_pair_and_single_are_scoped(self):
  d=self.fixture()+b'const a={className:"text-xs uppercase tracking-widest text-[var(--color-text-muted)] mb-1",children:[K[x.examiner]," to ",M.name]};const b={className:"text-xs uppercase tracking-widest text-[var(--color-text-muted)] mb-1",children:K[x.examiner]};const other={children:K[x.examiner]};'
  p=versus_sides.patch(d,'VersusApp-abcdefgh.js')
  self.assertIn(b'"data-aat-versus-examiner":true,className:',p)
  self.assertIn(b'children:[__aatVersusSide(x.examiner,K[x.examiner])," to ",M.name]',p)
  self.assertIn(b'children:__aatVersusSide(x.examiner,K[x.examiner])',p)
  self.assertIn(b'other={children:K[x.examiner]}',p)
 def test_additional_roles_and_no_transcript_mutation(self):
  d=self.fixture()+b'const a={className:"text-5xl font-black mb-4 tracking-widest",style:{color:se(t)},children:K[t].toUpperCase()};const b={children:["I am ",K[t]," counsel"]};const c={children:["Peremptory (",K[j],")"]};const d={subtitle:`${K[m.side]} has opened.`};const e={subtitle:`${K[l.side]} has closed.`};const m={className:"text-xs uppercase tracking-widest text-[var(--color-text-muted)] mb-1",children:[K[a]," moves"]};const record={note:`${K[l]} excepted to Instruction ${w}`};'
  patched=versus_sides.patch(d,'VersusApp-abcdefgh.js')
  self.assertIn(b'__aatVersusSide(t,K[t].toUpperCase())',patched)
  self.assertIn(b'"I am ",__aatVersusSide(t,K[t])," counsel"',patched)
  self.assertIn(b'"Peremptory (",__aatVersusSide(j,K[j]),")"',patched)
  self.assertIn(b'${__aatVersusSide(m.side,K[m.side])} has opened.',patched)
  self.assertIn(b'${__aatVersusSide(l.side,K[l.side])} has closed.',patched)
  self.assertIn(b'children:[__aatVersusSide(a,K[a])," moves"]',patched)
  self.assertIn(b'${K[l]} excepted to Instruction',patched)
 @unittest.skipUnless(shutil.which('node'),'Node unavailable')
 def test_combined_templates_retain_word_order(self):
  rows=[(game._Candidate('I am {0} counsel','test','test/iam',('{0}',),2,3),'我是{0}的律师'),(game._Candidate('Peremptory ({0})','test','test/peremptory',('{0}',),2,3),'无因回避（{0}）'),(game._Candidate('{0} has opened.','test','test/open',('{0}',),2,3),'{0}已开始。')]
  entries=[{'source':'DEFENSE','key':versus_sides.KEY,'translation':'辩方','locked':False},{'source':'the State','key':versus_sides.KEY,'translation':'控方','locked':False}]
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder);(p/'package.json').write_text('{"type":"module"}');(p/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
   (p/'facade.js').write_bytes(game._localization('./vendor.js',rows,target='zh-CN',entries=entries))
   js="""import {j,versusSide} from './facade.js';
let role=versusSide('prosecution','The State');let a=j.jsxs('div',{children:['I am ',role,' counsel']}).children;let b=j.jsxs('div',{children:['Peremptory (',role,')']}).children;let c=j.jsx('div',{children:role+' has opened.'}).children;console.log(JSON.stringify([a,b,c]));"""
   (p/'test.js').write_text(js,encoding='utf8');out=json.loads(subprocess.run(['node',str(p/'test.js')],capture_output=True,text=True,encoding='utf8',check=True).stdout)
   self.assertEqual(''.join(out[0]),'我是控方的律师');self.assertEqual(''.join(out[1]),'无因回避（控方）');self.assertEqual(out[2],'控方已开始。')
 def test_aliases_locked_conflicts_and_locale(self):
  es=[{'source':'DEFENSE','key':versus_sides.KEY,'translation':'辩方','locked':False},{'source':'the State','key':versus_sides.KEY,'translation':'控方','locked':False},{'source':'The State','key':'x','translation':'州政府','locked':False}]
  self.assertEqual(versus_sides.aliases(es,'zh-CN'),[('defense','辩方'),('prosecution','控方')]);self.assertEqual(versus_sides.aliases(es,'ja'),[])
  es[2]['locked']=True;self.assertEqual(versus_sides.aliases(es,'zh-CN'),[('defense','辩方')])
  es.append({'source':'DEFENSE','key':versus_sides.KEY,'translation':'被告','locked':False});self.assertEqual(versus_sides.aliases(es,'zh-CN'),[])
  self.assertEqual(versus_sides.aliases([{'source':'DEFENSE','key':versus_sides.KEY,'translation':'辩方'}],'zh-CN'),[])
  es_tw=[{'source':'DEFENSE','key':versus_sides.KEY,'translation':'辯方','locked':False},{'source':'the State','key':versus_sides.KEY,'translation':'檢方','locked':False}]
  self.assertEqual(versus_sides.aliases(es_tw,'zh-TW'),[('defense','辯方'),('prosecution','檢方')])
  self.assertEqual(versus_sides.aliases(es_tw,'zh-Hant'),[('defense','辯方'),('prosecution','檢方')])
  self.assertEqual(versus_sides.aliases(es_tw,'ja'),[]);self.assertEqual(versus_sides.aliases(es_tw,'fr-FR'),[])
  self.assertEqual(versus_sides.aliases(es_tw,'zh-Hans'),[('defense','辯方'),('prosecution','檢方')])
 def test_speaker_scope_and_ambiguity(self):
  d=b'const zi={COURT:"var(--color-warning)",DEFENSE:"var(--color-primary)",STATE:"var(--color-danger)",WITNESS:"var(--color-text-secondary)",CLERK:"var(--color-text-muted)"};const x={className:"font-bold",style:{color:zi[a.speaker]},children:[a.speaker,": "]};const other={children:[a.speaker,": "]};'
  p=versus_sides.patch(d,'VersusApp-abcdefgh.js');self.assertIn(b'children:[__aatVersusSpeaker(a.speaker),": "]',p);self.assertIn(b'other={children:[a.speaker,": "]}',p)
  es=[{'source':source,'key':'x','translation':value,'locked':False} for source,value in [('Court','法庭'),('DEFENSE','辩方'),('PROSECUTION','控方'),('WITNESS','证人'),('Clerk','书记员')]]
  self.assertEqual(dict(versus_sides.speaker_aliases(es,'zh-CN')),{'COURT':'法庭','DEFENSE':'辩方','STATE':'控方','WITNESS':'证人','CLERK':'书记员'})
  es.append(dict(es[3],translation='证人'));self.assertIn(('WITNESS','证人'),versus_sides.speaker_aliases(es,'zh-CN'))
  es[-1]['translation']='目击者';self.assertNotIn('WITNESS',dict(versus_sides.speaker_aliases(es,'zh-CN')))
  es[2]['locked']=True;self.assertNotIn('STATE',dict(versus_sides.speaker_aliases(es,'zh-CN')))
  self.assertEqual(versus_sides.speaker_aliases(es,'en'),[])
  tw=[{'source':source,'key':'x','translation':value,'locked':False} for source,value in [('Court','法庭'),('DEFENSE','辯方'),('PROSECUTION','檢方'),('WITNESS','證人'),('Clerk','書記員')]]
  for locale in ('zh-TW','zh-HK','zh-Hant','zh-MO'):
   self.assertEqual(dict(versus_sides.speaker_aliases(tw,locale)),{'COURT':'法庭','DEFENSE':'辯方','STATE':'檢方','WITNESS':'證人','CLERK':'書記員'})
  for locale in ('ja','fr-FR','en'):
   self.assertEqual(versus_sides.speaker_aliases(tw,locale),[])
 @unittest.skipUnless(shutil.which('node'),'Node unavailable')
 def test_examiner_localizes_parts_and_removes_marker(self):
  js='const localization={};const localize=x=>({" to ":" 向 ","Ms. Alvarado":"阿尔瓦拉多女士"}[x]??x);'+versus_sides.RENDERER+'''
const props={'data-aat-versus-examiner':true,children:['控方',' to ','Ms. Alvarado']};
console.log(JSON.stringify([versusExaminerProps('div',props),versusExaminerProps('div',{children:props.children}),versusExaminerProps('span',props)]));'''
  result=json.loads(subprocess.run(['node','-e',js],capture_output=True,text=True,encoding='utf8',check=True).stdout)
  self.assertEqual(result[0]['children'],['控方',' 向 ','阿尔瓦拉多女士'])
  self.assertNotIn('data-aat-versus-examiner',result[0]);self.assertIsNone(result[1]);self.assertEqual(result[2]['children'],['控方',' to ','Ms. Alvarado'])
 @unittest.skipUnless(shutil.which('node'),'Node unavailable')
 def test_runtime_unknown_and_missing_fallback(self):
  js='const localization={versusSides:[["defense","辩方"]],versusSpeakers:[["STATE","控方"]]};'+versus_sides.RENDERER+'\nconsole.log(JSON.stringify([versusSide("defense","Defense"),versusSide("prosecution","The State"),versusSide("other","Custom"),versusSpeaker("STATE"),versusSpeaker("OTHER")]));'
  r=subprocess.run(['node','-e',js],capture_output=True,text=True,encoding='utf8',check=True)
  self.assertEqual(json.loads(r.stdout),['辩方','The State','Custom','控方','OTHER'])
if __name__=='__main__':unittest.main()
