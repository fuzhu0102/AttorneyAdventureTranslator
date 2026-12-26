import json, shutil, subprocess, unittest
import game, trial_votes

SITE=b'''import{j as e}from "./react-vendor-12345678.js";e.jsxs("div",{children:[e.jsxs("span",{className:"ml-1 font-mono text-emerald-300",children:[u.expectedNotGuiltyVotes.toFixed(1)," NG"]}),e.jsx("span",{children:"vs"}),e.jsxs("span",{className:"font-mono text-rose-300",children:[u.expectedGuiltyVotes.toFixed(1)," G"]})]});'''
class TrialVotesTests(unittest.TestCase):
 def test_collect_and_patch_only_verified_pair(self):
  dest={}; game._script_candidates(SITE,'release/build/assets/TrialView-12345678.js',dest,{})
  self.assertIn(('{0} G',('{0}',)),dest)
  self.assertEqual(dest[('{0} G',('{0}',))].key,trial_votes.KEY)
  patched=trial_votes.patch(SITE,'release/build/assets/TrialView-12345678.js')
  self.assertIn(b'__aatTrialVote(u.expectedGuiltyVotes.toFixed(1),"G")',patched)
  self.assertEqual(trial_votes.patch(SITE.replace(b'expectedGuiltyVotes',b'other'),'release/build/assets/TrialView-12345678.js'),SITE.replace(b'expectedGuiltyVotes',b'other'))
  self.assertEqual(trial_votes.patch(SITE,'release/build/assets/Other-12345678.js'),SITE)
 @unittest.skipUnless(shutil.which('node'),'Node required')
 def test_rules_and_untranslated_fallback(self):
  def item(source,key):return game._Candidate(source,'test',key,('{0}',),2,3)
  translated=[(item('{0} NG','renderer/TrialView/span/children'),'{0} NG'),(item('{0} G',trial_votes.KEY),'{0} 有罪')]
  js=game._localization('./v.js',translated).decode();js=js[js.index('const localization'):].split('export const j =')[0].replace('export function localize','function localize')
  js+='\nconsole.log(JSON.stringify([trialVote("6.9","G"),trialVote("5.1","NG"),trialVote("Jane","G"),localize("G")]));'
  p=subprocess.run(['node','-'],input=js,text=True,encoding='utf8',capture_output=True,check=True)
  self.assertEqual(json.loads(p.stdout),['6.9 有罪','5.1 NG','Jane G','G'])

class InternalPropsTests(unittest.TestCase):
 def test_css_and_icons_not_person_name(self):
  data=b'''import{j as e}from "./react-vendor-12345678.js";e.jsx("span",{style:{width:3,height:3,display:"inline-block",verticalAlign:"middle"}});e.jsx(Icon,{name:"alert-triangle",size:"sm"});e.jsx(Icon,{name:"arrow-up-circle",size:"sm",className:"x"});e.jsx(Icon,{name:"alert-triangle",className:"x"});e.jsx(Icon,{name:ok?"check-circle":"x-circle",className:"x"});e.jsx(Other,{name:flag?"alert-triangle":"info",size:"lg"});const p={id:"w1",name:"Mary Jane",role:"Witness"};const q={id:"w2",name:"Anne-Marie",size:"sm"};'''
  dest={};game._script_candidates(data,'release/build/assets/CaseWorkspaceView-12345678.js',dest,{})
  found={x.source for x in dest.values()}
  self.assertNotIn('inline-block',found);self.assertNotIn('alert-triangle',found);self.assertNotIn('arrow-up-circle',found);self.assertNotIn('x-circle',found)
  self.assertIn('Mary Jane',found);self.assertIn('Anne-Marie',found)
