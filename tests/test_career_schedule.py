import unittest, shutil, subprocess, tempfile
from pathlib import Path
import career_schedule as cs

class ScheduleTests(unittest.TestCase):
    def test_collect_requires_verified_sites(self):
        calls=[]
        def record(dest, source, context, key, slots, priority, **kwargs): calls.append((source,key,slots))
        cs.collect('PracticeDashboard','Court at ${ .scheduledTime .displayTitle|| .clientName? for ${  — ${'.encode(),record,{})
        self.assertEqual([x[0] for x in calls],list(cs.TEMPLATES[:2]))
        cs.collect('PracticeDashboard',b'Court at ${',record,{})
        self.assertEqual(len(calls),2)
        cs.collect('Main game',b'.scheduledTime|| .displayTitle|| .clientName|| Free: ${ Booked: ${',record,{})
        self.assertEqual([x[0] for x in calls],[cs.TEMPLATES[0],cs.TEMPLATES[1],cs.TEMPLATES[4]])
        self.assertTrue(all(x[1]==cs.KEY for x in calls))

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_runtime_preserves_names_times_and_unrelated_text(self):
        rules=[['Court at {0} — {1} for {2}.','{2}：{0} {1}。'],['Court at {0} — {1}.','{0} {1}。'],['Free: {0}.','空闲：{0}。']]
        import json
        script='const localization={hearingScheduleRules:'+json.dumps(rules,ensure_ascii=False)+'};const exact=new Map([["Change Of Plea","变更答辩"]]);'+cs.RENDERER+'''
const assert=require('assert');
assert.equal(hearingSchedule('Court at 9:00 AM — change of plea for Cameron Lexington.'),'Cameron Lexington：9:00 AM 变更答辩。');
assert.equal(hearingSchedule('09:00 Change of Plea (Cameron Lexington) Free: 8:00 AM - 9:00 AM; 10:00 AM - 5:00 PM.'),'09:00 变更答辩 (Cameron Lexington) 空闲：8:00 AM - 9:00 AM; 10:00 AM - 5:00 PM。');
assert.equal(hearingSchedule('29:00 Change of Plea (Cameron)'),undefined);
assert.equal(hearingSchedule('Court at 9:99 AM — change of plea for Cameron.'),undefined);
assert.equal(hearingSchedule('Tea for Cameron'),undefined);
assert.equal(hearingSchedule('09:00 Secret Hearing (Cameron)'),undefined);
'''
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'run.cjs';p.write_text(script,encoding='utf-8');subprocess.run(['node',str(p)],check=True)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_integrated_without_placeholder_translations(self):
        import game
        item=lambda source,key:game._Candidate(source,'test',key,tuple(game._PLACEHOLDER.findall(source)),2,1)
        entries=[(item('Change Of Plea','existing'),'变更答辩'),
                 (item('Court at {0} — {1} for {2}.',cs.KEY),'{2}：{0} {1}。'),
                 (item('Free: {0}.','prior-key'),'空闲：{0}。')]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',entries))
            (root/'run.mjs').write_text('''import assert from 'node:assert/strict';import {localize} from './facade.js';
assert.equal(localize('09:00 Change of Plea (Cameron Lexington) Free: 8:00 AM - 9:00 AM.'),'09:00 变更答辩 (Cameron Lexington) 空闲：8:00 AM - 9:00 AM。');
assert.equal(localize('Court at 9:00 AM — change of plea for Cameron Lexington.'),'Cameron Lexington：9:00 AM 变更答辩。');
assert.equal(localize('29:00 Change of Plea (Cameron)'), '29:00 Change of Plea (Cameron)');
''',encoding='utf8');subprocess.run(['node',str(root/'run.mjs')],check=True)
if __name__=='__main__':unittest.main()
