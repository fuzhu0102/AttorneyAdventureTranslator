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

class CalendarPlannerTests(unittest.TestCase):
    def test_static_label_domain_rejects_conditions_and_names(self):
        data=b'''entries.push({id:"a",title:ready?"Research Day":"Court Day",detail:"x",action:"research",consequence:"work"});plan({entry:{taskType:"volunteer",plannedHours:1,label:"Clinic Help"}});const other={id:"person",title:"Mary Name"};'''
        labels=calendar.planner_labels('Main game',game._parse(data,'x').root_node,data,game._walk,game._name,game._literal)
        self.assertEqual(labels,{'Research Day','Court Day','Clinic Help'})

    def test_patch_targets_real_month_slots(self):
        data='''const x={className:`practice-calendar__deadline x`,title:`${Ee(T.type)} — ${T.caseNumber}`,"aria-label":`${Ee(T.type)}, ${T.caseNumber}`};const y={children:[Ee(S.type),S.caseNumber?` — ${S.caseNumber}`:""]};const unrelated=T.caseNumber;'''.encode()
        out=calendar.patch(data,'PracticeDashboard-abcdefgh.js')
        self.assertEqual(out.count(b'__aatCalendarType('),3);self.assertEqual(out.count(b'__aatCalendarTask('),3)
        self.assertIn(b'const unrelated=T.caseNumber',out);game._parse(out,'fixture')
        self.assertEqual(calendar.patch(data,'Other-abcdefgh.js'),data)

    def test_weekly_range_and_identifier_boundaries(self):
        data=b'''const weekly=compact?e.jsx("div",{role:"list","aria-label":"Weekly schedule overview","data-testid":"week-calendar-list",children:a.deadlines.map(b=>e.jsxs("span",{children:[e.jsx("span",{children:Ee(b.type)}),e.jsx("span",{children:b.caseNumber})]}))}):e.jsx("div",{role:"list","aria-label":"Weekly schedule overview",children:z.deadlines.map(y=>e.jsxs("div",{children:[e.jsx("div",{title:Ee(y.type),children:Ee(y.type)}),e.jsx("div",{title:y.caseNumber,children:y.caseNumber})]}))});'''
        path='PracticeDashboard-abcdefgh.js'
        out=calendar.patch(data,path)
        self.assertEqual(out.count(b'__aatCalendarType('),3)
        self.assertEqual(out.count(b'__aatCalendarTask('),3)
        game._parse(out,'fixture')
        for replacement in (b'b.caseNumberExtra', b'b.caseNumber?.value', b'b.caseNumber[0]'):
            changed=data.replace(b'children:b.caseNumber}',b'children:'+replacement+b'}')
            self.assertEqual(calendar.patch(changed,path),changed)
        duplicate=data+data.replace(b'const weekly=',b'const another=')
        self.assertEqual(calendar.patch(duplicate,path),duplicate)
        self.assertFalse(calendar._disjoint([(2,8,b'a'),(7,9,b'b')]))
        self.assertTrue(calendar._disjoint([(2,8,b'a'),(8,9,b'b')]))

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_real_facade_independent_fields_and_privacy(self):
        def item(s,k='test'):return game._Candidate(s,'test',k,(),2,1)
        records=[(item('research'),'研究'),(item('Kick Off With Research'),'开始研究'),(item('Clinic Help'),'诊所志愿'),(item('Mary Name'),'某人')]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'package.json').write_text('{"type":"module"}');(root/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',records,dynamic_sources={'planner_action':{'research'},'calendar_planner_labels':{'Kick Off With Research','Clinic Help'}}))
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';import {j,calendarTaskType as typ,calendarTaskLabel as lab} from './facade.js';
const r={id:'plan-1',type:'research',caseNumber:'Kick Off With Research'};
const a=typ(r.type,r),b=lab(r.caseNumber,r);
const grid=j.jsx('li',{title:`${a} — ${b}`,'aria-label':`${a}, ${b}`});
assert.equal(grid.title,'研究 — 开始研究');assert.equal(grid['aria-label'],'研究, 开始研究');
const detail=j.jsxs('li',{children:[a,` — ${b}`]});assert.equal(detail.children.join(''),'研究 — 开始研究');
assert.equal(lab('Clinic Help',r),'诊所志愿');assert.equal(lab('Mary Name',r),'Mary Name');
assert.equal(lab('CR-2026-123',r),'CR-2026-123');assert.equal(lab('Unknown Custom',r),'Unknown Custom');
assert.equal(lab('Clinic Help',{id:'hearing-1'}),'Clinic Help');assert.equal(typ('research',{id:'hearing-1'}),'research');
''',encoding='utf8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)
