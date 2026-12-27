import json,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import game,appeal_display as a

class AppealDisplayTests(unittest.TestCase):
 def test_collect_requires_complete_records(self):
  d=b'''const values=[{id:"x",category:"brady_violation",standardOfReview:"de_novo",preserved:true},{id:"y",category:"speedy_trial",standardOfReview:"plain_error",meritStrength:4},{id:"z",category:"office_food",standardOfReview:"plain_error"},{id:"q",category:person.name,standardOfReview:"de_novo",preserved:false}];'''
  dom={};a.collect(game._parse(d,'fixture').root_node,d,game._walk,game._name,game._literal,dom)
  self.assertEqual(dom['appeal_category'],{'brady violation','speedy trial'})
  self.assertEqual(dom['appeal_standard'],{'de novo','plain error'})
 def test_patch_rejects_other_sites(self):
  d='const a={children:[x.category.replace(/_/g," ")," · reviewed under ",x.standardOfReview.replace(/_/g," ")]};const b=x.category;'.encode()
  out=a.patch(d,'CaseWorkspaceView-abcdefgh.js');self.assertEqual(out.count(b'__aatAppealField('),2);self.assertIn(b'const b=x.category',out);game._parse(out,'fixture')
  self.assertEqual(a.patch(d,'Other-abcdefgh.js'),d)
  self.assertEqual(a.patch(d.replace(b'x.standardOfReview',b'y.standardOfReview'),'CaseWorkspaceView-abcdefgh.js'),d.replace(b'x.standardOfReview',b'y.standardOfReview'))
 @unittest.skipUnless(shutil.which('node'),'Node required')
 def test_full_facade_with_mixed_slots_and_fallback(self):
  def item(s,k):return game._Candidate(s,'test',k,(),2,1)
  rows=[(item('brady violation',a.CATEGORY_KEY),'违反布雷迪规则'),(item('de novo',a.STANDARD_KEYS['de novo']),'独立审查'),(item('sufficiency',a.STANDARD_KEYS['sufficiency']),'证据充分性'),(item('brady violation','other'),'错误')]
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder);(p/'package.json').write_text('{"type":"module"}');(p/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
   (p/'facade.js').write_bytes(game._localization('./vendor.js',rows,dynamic_sources={'appeal_category':{'brady violation'},'appeal_standard':{'de novo','sufficiency'}}))
   (p/'check.js').write_text('''import assert from 'node:assert/strict';import {appealField,j,localize} from './facade.js';
+const out=j.jsxs('span',{children:[appealField('brady_violation','category'),' · reviewed under ',appealField('de_novo','standard')]}).children.join('');
+assert.ok(out.includes('违反布雷迪规则'),out);assert.ok(out.includes('独立审查'),out);
+assert.equal(appealField('sufficiency','standard'),'证据充分性');
+assert.equal(appealField('unknown_case','category'),'unknown case');
+assert.equal(localize('brady violation'),'错误');
+'''.replace('\n+','\n'),encoding='utf8')
   subprocess.run(['node',str(p/'check.js')],check=True)
