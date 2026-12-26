import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, report_display

class ReportDisplayTests(unittest.TestCase):
    def test_collect_verified_checklists_and_document_lines(self):
        source=b'''function form(input){const caseNumber=input.caseNumber,defendant=input.defendant;return ["COURT FORM LINE WITH ENOUGH WORDS TO QUALIFY AS A COMPLETE PARAGRAPH.","THE DEFENDANT KNOWS THE RIGHTS PROVIDED BY LAW AND ACKNOWLEDGES THIS PARAGRAPH.","THE COURT HAS EXPLAINED THE REQUIREMENTS AND CONSEQUENCES OF THIS PLEA.","   (a) This line is part of the legal form."].join("\\n");}
const item={stepNumber:1,title:"Task",category:"INVESTIGATION",checklistTemplate:["Request records","Interview witness"]};
const hidden={checklistTemplate:["Do not collect me"]};'''
        root=game._parse(source,'fixture').root_node;found={}
        for screen in ('Main game','CaseWorkspaceView'):
            report_display.collect(screen,root,source,game._walk,game._name,game._literal,game._record,found)
        entries=list(found.values());self.assertTrue(any(x.source=='   (a) This line is part of the legal form.' and x.context=='Career • document line' for x in entries))
        self.assertTrue(any(x.source=='Request records' and x.context=='Career • checklist' for x in entries))
        self.assertFalse(any(x.source=='Do not collect me' for x in entries))
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_scoped_reuse_and_names(self):
        rules=[('investigation\0crime scene','现场调查'),('Federal Student Loans: {0}/mo','助学贷款每月{0}'),
          ('{0} witness interviews to book on {1}.','{1} 尚有{0}次访谈。'),('with {0} booked for {1} at {2}.','已预约{0}，{1} {2}。'),
          ('After the weekend, {0} is {1}, so it goes to the next court day.','周末后{0}是{1}，因此顺延。'),('Martin Luther King Jr. Day','马丁·路德·金纪念日'),
          ("{0}'s first appearance is {1}.",'{0}首次出庭时间为{1}。'),('tomorrow at {0}','明天{0}'),('They are in holding until it is heard.','此前暂时羁押。'),('Open the case to attend first.','请先打开案件。')]
        exact=[('Area clear','区域已清查'),('Deadline imminent—reprioritize immediately.','期限临近。'),('Brady audit clean','审查完成'),('No undisclosed exculpatory or impeachment material.','没有遗漏。'),('Lock Witness Interviews','锁定证人访谈'),('Scheduled: ','已排期： '),('Prepare the Change of Plea','准备答辩变更'),('Mon','周一'),('Notes:','备注：'),('Begin the day and the court sits without you: another deputy covers the calendar and the judge notes the State’s absence.','缺席将被记录。'),('4. I HAVE BEEN INFORMED','本人已获告知')]
        script='const localization={reportRules:'+json.dumps(rules,ensure_ascii=False)+',reportDocumentRules:[["2. The defendant {0} entered a plea.","2. 被告 {0} 已答辩。"],["   (a) Existing indent.","   （甲）缩进行。"]]}; const exact=new Map('+json.dumps(exact,ensure_ascii=False)+');const timelineRules=new Map();function appearanceNotes(v){return v==="Known hearing result."?"已知庭审结果。":v;}function localize(v){return v==="Existing text"?"旧有译文":v;}function template(v){return v.replace(/^([0-9]+) witnesses still to book\\.$/,"待访谈$1人。");}'+report_display.RENDERER+'''
const assert=require('assert'); const show=(v,t='p',p={})=>reportDisplay(v,t,p);
assert.equal(show('Begin the day and the court sits without you: another deputy covers the calendar and the judge notes the State’s absence. Open the case to attend first.'),'缺席将被记录。 请先打开案件。');
assert.equal(show('CR-2026-072 - Deadline imminent—reprioritize immediately.'),'CR-2026-072 - 期限临近。');
assert.equal(show('crime scene — Area clear','button',{'aria-label':'crime scene — Area clear'}),'现场调查 — 区域已清查');
assert.equal(show('Brady audit clean: No undisclosed exculpatory or impeachment material.'),'审查完成: 没有遗漏。');
assert.equal(show('Scheduled: Lock Witness Interviews'),'已排期： 锁定证人访谈');
assert.equal(show('Prepare the Change of Plea — Ana Santos'),'准备答辩变更 — Ana Santos');
assert.equal(show('Federal Student Loans: $1,874/mo'),'助学贷款每月$1,874');
assert.equal(show('3 witness interviews to book on CR-2026-072.'),'CR-2026-072 尚有3次访谈。');
assert.equal(show("Ana Santos's first appearance is tomorrow at 09:00. They are in holding until it is heard."),'Ana Santos首次出庭时间为明天09:00。 此前暂时羁押。');
assert.equal(show('with Ana Santos booked for Tue, Jan 20 at 10:00 AM. After the weekend, Monday is Martin Luther King Jr. Day, so it goes to the next court day. 2 witnesses still to book. (CR-2026-072)'),'已预约Ana Santos，Tue, Jan 20 10:00 AM。 周末后周一是马丁·路德·金纪念日，因此顺延。 待访谈2人。 (CR-2026-072)');
const doc=`4. I HAVE BEEN INFORMED\n   2. The defendant Ana Santos entered a plea.\n   (a) Existing indent.\nExisting text\nPrivate unknown line.`;
const docProps={className:'whitespace-pre-wrap'};
assert.equal(show(doc,'pre',docProps),`本人已获告知\n   2. 被告 Ana Santos 已答辩。\n   （甲）缩进行。\n旧有译文\nPrivate unknown line.`);
assert.equal(show(doc,'pre',{className:'whitespace-pre-wrap','data-testid':'discovery-document-content'}),undefined);
assert.equal(show(doc,'pre',{className:'whitespace-pre-wrap',onClick:()=>{}}),undefined);
assert.equal(show(' Notes: Known hearing result.'),' 备注： 已知庭审结果。');
assert.equal(show(' Notes: Unknown user note.'),undefined);
assert.equal(show('Private Name — Area clear','p'),undefined);
assert.equal(show('CR-2026-072 - Unknown sentence.'),undefined);
assert.equal(show('Federal Student Loans: $1,874/mo','textarea'),undefined);
'''
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.cjs';p.write_text(script,encoding='utf8');subprocess.run(['node',str(p)],check=True)
