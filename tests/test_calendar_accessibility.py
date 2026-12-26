import shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, calendar_accessibility as calendar

class CalendarTests(unittest.TestCase):
    def test_collection_requires_dashboard_structure(self):
        found={}
        calendar.collect('PracticeDashboard', b'practice-calendar__day Weekly schedule overview on the calendar nothing scheduled', game._record, found)
        self.assertEqual(len(found),8)
        self.assertTrue(all(x.key == calendar.KEY for x in found.values()))
        missing={}
        calendar.collect('Other', b'practice-calendar__day Weekly schedule overview on the calendar nothing scheduled', game._record, missing)
        self.assertFalse(missing)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_calendar_render_and_scope(self):
        found={}
        calendar.collect('PracticeDashboard', b'practice-calendar__day Weekly schedule overview on the calendar nothing scheduled', game._record, found)
        records=[(x, '日历 '+x.source) for x in found.values()]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js', records, observations=list(found.values())))
            (root/'test.mjs').write_text(r'''import assert from 'node:assert/strict';
import {j} from './facade.js';
const month = s => j.jsx('div',{role:'gridcell',className:'practice-calendar__day','aria-label':s}).props['aria-label'];
const week = s => j.jsx('div',{role:'listitem',className:'flex flex-col','aria-label':s}).props['aria-label'];
for(const s of ['Day 1, nothing scheduled','Day 31, today, 3 on the calendar']) assert.equal(month(s),'日历 '+s);
for(const s of ['Monday 1, nothing scheduled','Sunday 31, today, 8 on the calendar']) assert.equal(week(s),'日历 '+s);
assert.equal(month('Day 32, today, 8 on the calendar'),'Day 32, today, 8 on the calendar');
assert.equal(week('Tuesday 3, 0 on the calendar'),'Tuesday 3, 0 on the calendar');
assert.equal(week('Custom 3, nothing scheduled'),'Custom 3, nothing scheduled');
assert.equal(j.jsx('p',{'aria-label':'Day 1, nothing scheduled'}).props['aria-label'],'Day 1, nothing scheduled');
''',encoding='utf8')
            subprocess.run(['node',str(root/'test.mjs')],check=True)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_seven_weekdays_reuse_only_calendar_abbreviations(self):
        found={}
        calendar.collect('PracticeDashboard', b'practice-calendar__day Weekly schedule overview on the calendar nothing scheduled', game._record, found)
        records=[(x, '日历 '+x.source) for x in found.values()]
        for en, zh in zip(('Sun','Mon','Tue','Wed','Thu','Fri','Sat'), ('日','一','二','三','四','五','六')):
            records.append((game._Candidate(en,'test','weekday',(),2,1), '周'+zh))
        records.append((game._Candidate('Monday','test','weekday',(),2,1),'星期一'))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js', records))
            (root/'test.mjs').write_text(r'''import assert from 'node:assert/strict';import {j,localize} from './facade.js';
const week=s=>j.jsx('div',{role:'listitem',className:'flex flex-col','aria-label':s}).props['aria-label'];
const month=s=>j.jsx('div',{role:'gridcell',className:'practice-calendar__day','aria-label':s}).props['aria-label'];
for(const today of ['',', today']) for(const status of [', nothing scheduled',', 3 on the calendar']) {const src='Day 12'+today+status;assert.equal(month(src),'日历 '+src);}
const days=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
const labels=['周日','星期一','周二','周三','周四','周五','周六'];
for(let i=0;i<7;i++) for(const today of ['',', today']) for(const status of [', nothing scheduled',', 3 on the calendar']) {
 const src=days[i]+' 12'+today+status;
 assert.equal(week(src),'日历 '+labels[i]+' 12'+today+status);
}
assert.equal(localize('Tuesday'),'Tuesday');
''',encoding='utf8')
            subprocess.run(['node',str(root/'test.mjs')],check=True)
