import shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, career_local_sources

FIXTURE=b'''const Hearing=()=>{const title=`Arraignment for ${person}`;const object={appearanceType:"arraignment",appearanceDate:date,notes:lines,title:title};};
const Bail=()=>{const item={title:`Motion for Bond Reduction: ${person}`};call({appearanceType:"bail_review",appearanceDate:date,notes:lines,title:item.title});};
const option={id:"waive",text:"Waive",result:`Defense counsel takes the copy, waives a formal reading and enters a plea of not guilty to each count. The court accepts both (${rule} 4.1(f), 4.2(a)). The plea is the defendant's to make; the State only has to have the charge filed and served.`};
const other=()=>{const title="Hidden title";call({title,notes:lines});};
function cover(){const state=offers.length?"Offer pending":accepted?"Offer accepted":prior?"No open offer":"None yet";return {court:x,caseNumber:x,caption:x,charges:x,custody:x,prosecutor:x,offer:state,summary:x,milestones:x,needs:x};}
function unrelated(){const state="Hidden state";return {offer:state};}'''

class CareerLocalSourcesTests(unittest.TestCase):
    def collect(self,screen):
        rows={};career_local_sources.collect(screen,game._parse(FIXTURE,'fixture').root_node,FIXTURE,game._walk,game._name,game._literal,game._scope,game._record,rows);return list(rows.values())
    def test_verified_objects_and_shadowing(self):
        titles={x.source for x in self.collect('ArraignmentOverlay') if x.key.endswith('recorded appearance title')}
        self.assertEqual(titles,{'Arraignment for {0}','Motion for Bond Reduction: {0}'})
        offers={x.source for x in self.collect('CaseWorkspaceView')}
        self.assertEqual(offers,{'Offer pending','Offer accepted','No open offer','None yet'})

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_logged_multiline_known_lines_and_opaque_values(self):
        all_candidates=self.collect('ArraignmentOverlay')
        title=next(x for x in all_candidates if x.source.startswith('Arraignment'))
        outcome=next(x for x in all_candidates if x.source.startswith('Defense counsel takes the copy'))
        logged=game._Candidate('Logged {0} for {1}. Notes: {2}','test','renderer/Main game/event message',('{0}','{1}','{2}'),2,1)
        text=lambda s:game._Candidate(s,'test','existing',(),2,1)
        records=[(outcome,'法院接受不认罪答辩（{0} 4.1(f), 4.2(a)）。'),(title,'传讯：{0}'),(logged,'记录 {0} 案号 {1}。备注：{2}'),(text('Plea entered.'),'已记录答辩。'),(text('Bail granted.'),'已批准保释。'),(text('Ana Santos'),'不要替换姓名')]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',records,career_local_candidates=[title,outcome]))
            (root/'test.mjs').write_text('''import assert from 'node:assert/strict';import {j,localize} from './facade.js';
const source='Logged Arraignment for Ana Santos for CR-2026-001. Notes: Plea entered.\\nPrivate note: Ana Santos\\r\\nBail granted.';
const expected='记录 传讯：Ana Santos 案号 CR-2026-001。备注：已记录答辩。\\nPrivate note: Ana Santos\\r\\n已批准保释。';
assert.equal(localize(source),expected);
const resultText="Defense counsel takes the copy, waives a formal reading and enters a plea of not guilty to each count. The court accepts both (CrRLJ 4.1(f), 4.2(a)). The plea is the defendant's to make; the State only has to have the charge filed and served.";
assert.equal(localize('Logged Arraignment for Ana Santos for CR-2026-001. Notes: '+resultText),'记录 传讯：Ana Santos 案号 CR-2026-001。备注：法院接受不认罪答辩（CrRLJ 4.1(f), 4.2(a)）。');
assert.equal(j.jsx('p',{children:source}).props.children,expected);
assert.equal(localize('Logged Arraignment for Ana Santos for CR-2026-001. Notes: Private note for a friend.'),'记录 传讯：Ana Santos 案号 CR-2026-001。备注：Private note for a friend.');
''',encoding='utf8');subprocess.run(['node',str(root/'test.mjs')],check=True)
