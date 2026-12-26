import shutil, subprocess, tempfile, unittest
from pathlib import Path
import game,event_texts

SCRIPT=b'''const note=notes?` Notes: ${notes}`:"";
const event={id:1,type:"court",message:`Logged ${title} for ${caseNumber}.${note}`};
const x={title:"Notice",type:"info",message:`Advice recorded${a?" (stress eased)":""}${b?" (reputation boosted)":""}.`};
const internal={type:"route",message:`hidden ${secret}`,other:1};'''

class EventTextTests(unittest.TestCase):
    def test_optional_expansion_and_flow(self):
        found={}; event_texts.collect('Main game',game._parse(SCRIPT,'test').root_node,SCRIPT,game._walk,game._name,game._literal,game._decode_segment,game._scope,game._record,found)
        sources={x.source for x in found.values()}
        self.assertIn('Logged {0} for {1}.',sources)
        self.assertIn('Logged {0} for {1}. Notes: {2}',sources)
        self.assertEqual(sum(x.startswith('Advice recorded') for x in sources),4)
        self.assertNotIn('hidden {0}',sources)

    @unittest.skipUnless(shutil.which('node'),'Node.js required')
    def test_case_wrappers_and_last_for(self):
        def item(source,key='renderer/Main game/event message'):
            slots=tuple(game._PLACEHOLDER.findall(source))
            return game._Candidate(source,'test',key,slots,2,1)
        logged=item('Logged {0} for {1}. Notes: {2}')
        outcome=item('Trial prep advanced to {0}%.','renderer/Main game/planner outcome')
        date=item('Trial in {0} days.','renderer/other')
        call=item('Reached {0} (defense counsel) about a resolution','renderer/CaseWorkspaceView/game data/description')
        duration=item('{0} ({1}h)','renderer/Main game/communication duration')
        suffix=item('The State noticed trial readiness: leverage +{0}.','renderer/Main game/planner suffix')
        summary=item('There are {0} in custody. The jail releases them uncharged.{1}','renderer/Main game/referral summary')
        tail=item('{0} more referrals are waiting.','renderer/Main game/referral summary')
        entries=[(summary,'在押 {0} 人，将无指控释放。{1}'),(tail,'另有 {0} 份转介待处理。'),(logged,'记录 {0} 案号 {1}。备注：{2}'),(outcome,'庭审准备至 {0}%。'),(date,'距庭审 {0} 天。'),(call,'已联系 {0} 商议和解'),(duration,'{0}（{1}小时）'),(suffix,'州方已注意，优势 +{0}。')]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',entries,event_candidates=[logged,outcome,suffix]))
            (root/'test.mjs').write_text('''import assert from 'node:assert/strict';import {localize} from './facade.js';
assert.equal(localize('Logged Arraignment for Ana Santos for CR-2026-123. Notes: completed.'),'记录 Arraignment for Ana Santos 案号 CR-2026-123。备注：completed.');
assert.equal(localize('Trial prep advanced to 7%. (CR-2026-123)'),'庭审准备至 7%。 (CR-2026-123)');
assert.equal(localize('CR-2026-123: Trial in 4 days.'),'CR-2026-123: 距庭审 4 天。');
assert.equal(localize('CR-2026-123: A for B'),'CR-2026-123: A for B');
assert.equal(localize('Reached Ana Santos (defense counsel) about a resolution (0.25h)'),'已联系 Ana Santos 商议和解（0.25小时）');
assert.equal(localize('Reached Ana Santos (defense counsel) about a resolution (0.25h) (CR-2026-123)'),'已联系 Ana Santos 商议和解（0.25小时） (CR-2026-123)');
assert.equal(localize('Private data (0.25h)'),'Private data (0.25h)');
assert.equal(localize('There are 2 in custody. The jail releases them uncharged. 8 more referrals are waiting.'),'在押 2 人，将无指控释放。 另有 8 份转介待处理。');
assert.equal(localize('Trial prep advanced to 7%. The State noticed trial readiness: leverage +2. (CR-2026-123)'),'庭审准备至 7%。 州方已注意，优势 +2。 (CR-2026-123)');
''',encoding='utf8');subprocess.run(['node',str(root/'test.mjs')],check=True)
