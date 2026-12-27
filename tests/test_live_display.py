import shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, live_extra

class LiveDisplayTests(unittest.TestCase):
    def test_visible_status_and_tutorial_are_collected(self):
        samples = {
            'CaseWorkspaceView-12345678.js': b'const statuses=["overview","timeline","competency","negotiation","done","current","upcoming"];const x={status:flag?"None yet":`in ${n} days`};',
            'TutorialManager-12345678.js': b'const x={requires:{because:"an arraignment is on the calendar for today"}};',
            'index-12345678.js': b'const x=`${a} in game, saved ${b}`;',
        }
        found={}
        for name,data in samples.items(): game._script_candidates(data,name,found,{})
        sources={v.source for v in found.values()}
        for expected in ('overview','timeline','competency','negotiation','done','current','None yet','in {0} days','an arraignment is on the calendar for today','{0} in game, saved {1}'):
            self.assertIn(expected,sources)

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_runtime_preserves_values_and_localizes_display(self):
        def candidate(source, tokens=()): return game._Candidate(source,'test','key/'+source,tokens,3,3)
        pairs=[(candidate('overview'),'概览'),(candidate('timeline'),'时间线'),(candidate('competency'),'受审能力'),(candidate('negotiation'),'协商'),(candidate('done'),'已完成'),(candidate('current'),'当前'),(candidate('None yet'),'暂无'),(candidate('in {0} days',('{0}',)),'{0}天后'),(candidate('{0} in custody',('{0}',)),'{0}人被羁押'),(candidate('{0} in game, saved {1}',('{0}','{1}')),'游戏内{0}，保存于{1}'),(candidate('an arraignment is on the calendar for today'),'今天已安排提审')]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'package.json').write_text('{"type":"module"}'); (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({props:p}),jsxs:(t,p)=>({props:p})};'); (root/'facade.js').write_bytes(game._localization('./vendor.js',pairs))
            (root/'check.mjs').write_text('''import assert from "node:assert/strict"; import {j} from "./facade.js";
for (const [x,y] of [["overview","概览"],["timeline","时间线"],["competency","受审能力"],["negotiation","协商"],["done","已完成"],["current","当前"],["None yet","暂无"],["in 5 days","5天后"],["1 in custody","1人被羁押"],["Jan 2 in game, saved Dec 3","游戏内Jan 2，保存于Dec 3"],["an arraignment is on the calendar for today","今天已安排提审"]]) assert.equal(j.jsx("span",{children:x}).props.children,y);
''',encoding='utf8');subprocess.run(['node',str(root/'check.mjs')],check=True)

    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_date_and_court_labels_follow_zh_variant_and_skip_other_locales(self):
        script='const localization={targetLocale:"zh-CN"};'+live_extra.DATE_RENDERER+r'''
const assert=require('node:assert/strict');
assert.equal(__aatDate('Completed 2026 02 03'),'已完成：2026年2月3日');
assert.equal(__aatDate('Tue, February 3, 2026'),'2026年2月3日（星期二）');
assert.equal(__aatCourtToday('Court today: 09:00 ARRAIGNMENT (Cameron) Free: 8:00 AM - 9:00 AM.'),'今日开庭：09:00 传讯 (Cameron) 空闲：8:00 AM - 9:00 AM.');
localization.targetLocale='zh-TW';
assert.equal(__aatDate('Completed 2026 02 03'),'已完成：2026年2月3日');
assert.equal(__aatCourtToday('Court today: 09:00 ARRAIGNMENT (Cameron) Free: 8:00 AM - 9:00 AM.'),'今日開庭：09:00 傳訊 (Cameron) 空閒：8:00 AM - 9:00 AM.');
assert.equal(__aatCourtToday('09:00 First Appearance (Cameron) Free: 8:00 AM - 9:00 AM.'),'09:00 首次出庭 (Cameron) 空閒：8:00 AM - 9:00 AM.');
for (const locale of ['zh-Hant','zh-HK']) {
  localization.targetLocale=locale;
  assert.equal(__aatCourtToday('Court today: 09:00 Arraignment (Cameron) Free: 8:00 AM - 9:00 AM.'),'今日開庭：09:00 傳訊 (Cameron) 空閒：8:00 AM - 9:00 AM.');
}
for (const locale of ['ja','fr-FR','en-US']) {
  localization.targetLocale=locale;
  assert.equal(__aatDate('Completed 2026 02 03'),'Completed 2026 02 03');
  assert.equal(__aatCourtToday('Court today: 09:00 ARRAIGNMENT (Cameron) Free: 8:00 AM - 9:00 AM.'),'Court today: 09:00 ARRAIGNMENT (Cameron) Free: 8:00 AM - 9:00 AM.');
}
'''
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)

    def test_end_day_uses_real_candidate_modes_with_old_fragment(self):
        def candidate(source,tokens,modes): return game._Candidate(source,'test','key/'+source,tokens,3,modes)
        old=candidate(' hour{0} of today’s schedule {1} still unallocated.',('{0}','{1}'),2)
        full=candidate('{0} hours of today’s schedule are still unallocated.',('{0}',),1)
        pairs=[(old,' {0} 小时的今日日程安排{1}仍未分配。'),(full,'今天的日程还有{0}小时未分配。')]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'package.json').write_text('{"type":"module"}');(root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};');(root/'facade.js').write_bytes(game._localization('./vendor.js',pairs,target='zh-CN'))
            (root/'t.mjs').write_text('''import assert from "node:assert/strict";import {j} from "./facade.js";const n=j.jsx("strong",{children:"11"});let a=j.jsxs("p",{children:[n," hour","s"," of today’s schedule ","are"," still unallocated."]}).props.children;assert.deepEqual(a,["今天的日程还有",n,"小时未分配。"]);''',encoding='utf8');subprocess.run(['node',str(root/'t.mjs')],check=True)
