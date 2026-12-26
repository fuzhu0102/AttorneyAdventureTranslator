import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, report_display, field_usage

class ReportDisplayTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_partial_prefix_must_be_reversible_and_belong_to_a_longer_report(self):
        js = 'const localization = {};\n' + report_display.RENDERER + r'''
const assert = require('node:assert/strict');
const rules = new Map([['Meeting with {0} scheduled for {1}', 'x']]);
const template = [['Meeting ', ''], ['会面 ', 0, '']];
const index = reportPrefixIndex([template], rules);
assert.equal(reportSource('会面 with A scheduled for 10',index),'Meeting with A scheduled for 10');
assert.equal(reportSource('会面 about X',index),'会面 about X');
assert.equal(reportSource('Note: 会面 with A',index),'Note: 会面 with A');
assert.deepEqual(reportPrefixIndex([template,[['Conference ',''], ['会面 ',0,'']]], rules),[]);
assert.deepEqual(reportPrefixIndex([[['Meeting ',''], ['',0,' 会面']]], rules),[]);
'''
        subprocess.run(['node','-'], input=js, encoding='utf8', check=True)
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
    def test_first_appearance_parts_share_scoped_usage(self):
        sources=["{0}'s first appearance is {1}.", 'They are in holding until it is heard.',
                 'If you do not go, the court proceeds without you.', 'today', 'tomorrow at {0}']
        for source in sources:
            role=field_usage.describe({'key':report_display.KEY,'source':source,'context':'Career • first appearance notice'})
            self.assertIn('one named defendant',role)
            self.assertIn('this hearing',role)
        role=field_usage.describe({'key':report_display.KEY,'source':'Ordinary report','context':'Career • report display'})
        self.assertNotIn('one named defendant',role)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_document_caption_spacing_is_scoped(self):
        script = r'''const localization={targetLocale:'zh-CN',reportDocumentRules:[['STATE OF {0} v. {1}','{0}州诉{1}'],['OTHER LINE {0} TEXT','普通{0}正文']]};
const exact=new Map(),timelineRules=new Map(); const localize=v=>v;
''' + report_display.RENDERER + r'''
const assert=require('assert');const show=v=>reportDisplay(v,'pre',{className:'whitespace-pre-wrap'});
assert.equal(show('STATE OF Blorshington v. Cameron Lexington'),'Blorshington 州诉 Cameron Lexington');
assert.equal(show('STATE OF Blorshington v. 王明'),'Blorshington 州诉王明');
assert.equal(show('OTHER LINE ABC TEXT'),'普通ABC正文');
assert.equal(show('STATE OF Blorshington v. A-123'),'Blorshington 州诉 A-123');
localization.targetLocale='en-US';
assert.equal(show('STATE OF Blorshington v. Cameron Lexington'),'Blorshington州诉Cameron Lexington');
'''
        subprocess.run(['node','-e',script],check=True)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_scoped_reuse_and_names(self):
        rules=[('investigation\0crime scene','现场调查'),('Federal Student Loans: {0}/mo','助学贷款每月{0}'),
          ('{0} witness interviews to book on {1}.','{1} 尚有{0}次访谈。'),('with {0} booked for {1} at {2}.','已预约{0}，{1} {2}。'),('Interview with {0} booked for {1} at {2}.','面谈：{0}，{1} {2}。'),
          ('After the weekend, {0} is {1}, so it goes to the next court day.','周末后{0}是{1}，因此顺延。'),('Martin Luther King Jr. Day','马丁·路德·金纪念日'),
          ("{0}'s first appearance is {1}.",'{0}首次出庭时间为{1}。'),('tomorrow at {0}','明天{0}'),('today','今天'),('tomorrow','明天'),('set for {0}','{0}'),('set for {0} at {1}','{0} {1}'),('They are in holding until it is heard.','此前暂时羁押。'),('If you do not go, the court proceeds without you.','若不出席，法庭将在你缺席时继续。'),('Open the case to attend first.','请先打开案件。')]
        exact=[('Area clear','区域已清查'),('Deadline imminent—reprioritize immediately.','期限临近。'),('Brady audit clean','审查完成'),('No undisclosed exculpatory or impeachment material.','没有遗漏。'),('Lock Witness Interviews','锁定证人访谈'),('Scheduled: ','已排期： '),('Prepare the Change of Plea','准备答辩变更'),('Mon','周一'),('Notes:','备注：'),('Interview','面谈'),('Begin the day and the court sits without you: another deputy covers the calendar and the judge notes the State’s absence.','缺席将被记录。'),('4. I HAVE BEEN INFORMED','本人已获告知')]
        script='const localization={targetLocale:"zh-CN",reportRules:'+json.dumps(rules,ensure_ascii=False)+',reportDocumentRules:[["2. The defendant {0} entered a plea.","2. 被告 {0} 已答辩。"],["   (a) Existing indent.","   （甲）缩进行。"]]}; const exact=new Map('+json.dumps(exact,ensure_ascii=False)+');const timelineRules=new Map();function appearanceNotes(v){return v==="Known hearing result."?"已知庭审结果。":v;}function localize(v){return v==="Existing text"?"旧有译文":v;}function template(v){return v.replace(/^([0-9]+) witnesses still to book\\.$/,"待访谈$1人。");}'+report_display.RENDERER+'''
const assert=require('assert'); const show=(v,t='p',p={})=>reportDisplay(v,t,p);
assert.equal(show('Begin the day and the court sits without you: another deputy covers the calendar and the judge notes the State’s absence. Open the case to attend first.'),'缺席将被记录。 请先打开案件。');
assert.equal(show('CR-2026-072 - Deadline imminent—reprioritize immediately.'),'CR-2026-072 - 期限临近。');
assert.equal(show('crime scene — Area clear','button',{'aria-label':'crime scene — Area clear'}),'现场调查 — 区域已清查');
assert.equal(show('Brady audit clean: No undisclosed exculpatory or impeachment material.'),'审查完成: 没有遗漏。');
assert.equal(show('Scheduled: Lock Witness Interviews'),'已排期： 锁定证人访谈');
assert.equal(show('Prepare the Change of Plea — Ana Santos'),'准备答辩变更 — Ana Santos');
assert.equal(show('Federal Student Loans: $1,874/mo'),'助学贷款每月$1,874');
assert.equal(show('3 witness interviews to book on CR-2026-072.'),'CR-2026-072 尚有3次访谈。');
assert.equal(show("Ana Santos's first appearance is today. They are in holding until it is heard."),'Ana Santos首次出庭时间为今天。此前暂时羁押。');
assert.equal(show("Ana Santos's first appearance is tomorrow. If you do not go, the court proceeds without you."),'Ana Santos首次出庭时间为明天。若不出席，法庭将在你缺席时继续。');
assert.equal(show("Ana Santos's first appearance is set for Monday, January 5 at 09:00. They are in holding until it is heard."),'Ana Santos首次出庭时间为1月5日星期一 09:00。此前暂时羁押。');
assert.equal(show("Ana Santos's first appearance is set for Monday, January 5. They are in holding until it is heard."),'Ana Santos首次出庭时间为1月5日星期一。此前暂时羁押。');
assert.equal(appearanceDate('Tuesday, February 29'),'2月29日星期二');
assert.equal(appearanceDate('Monday, February 30'),undefined);
assert.equal(appearanceDate('2026-02-29'),undefined);
localization.targetLocale='fr-FR';
assert.equal(appearanceDate('Monday, January 5'),'lundi 5 janvier');
localization.targetLocale='zh-CN';
assert.equal(show("Ana Santos's first appearance is tomorrow at 09:00. They are in holding until it is heard."),'Ana Santos首次出庭时间为明天09:00。此前暂时羁押。');
assert.equal(show('with Ana Santos booked for Tue, Jan 20 at 10:00 AM. After the weekend, Monday is Martin Luther King Jr. Day, so it goes to the next court day. 2 witnesses still to book. (CR-2026-072)'),'已预约Ana Santos，1月20日星期二 10:00。 周末后周一是马丁·路德·金纪念日，因此顺延。 待访谈2人。 (CR-2026-072)');
assert.equal(show('Interview with Agent Larson booked for Fri, Feb 6 at 10:00 AM. 2 witnesses still to book. (CR-2026-170)'),'面谈：Agent Larson，2月6日星期五 10:00。 待访谈2人。 (CR-2026-170)');
assert.equal(show('面谈 with Agent Larson booked for Fri, Feb 6 at 10:00 AM. 2 witnesses still to book. (CR-2026-170)'),'面谈：Agent Larson，2月6日星期五 10:00。 待访谈2人。 (CR-2026-170)');
assert.equal(show('Unrelated Interview with Agent Larson booked for Fri, Feb 6 at 10:00 AM.'),undefined);
assert.equal(appearanceDate('Fri, Feb 6'),'2月6日星期五');
assert.equal(reportBookingTime('12','00','AM'),'0:00');
assert.equal(reportBookingTime('12','00','PM'),'12:00');
assert.equal(reportBookingTime('13','00','AM'),'13:00 AM');
assert.equal(show('Interview with Agent Larson booked for Fri, Feb 6 at 13:00 AM.'),undefined);
localization.targetLocale=undefined;
assert.equal(appearanceDate('Fri, Feb 6'),'Fri, Feb 6');
assert.equal(reportBookingTime('10','00','AM'),'10:00 AM');
localization.targetLocale='zh-CN';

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


class ReleaseFindingTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_rule_codes_and_scope(self):
        source='The court finds the State has not overcome the presumption of release under {0} 3.2.'
        payload={'reportRules':[[source,'法院认定控方未推翻 {0} 3.2 下的释放推定。']]}
        js='const localization='+json.dumps(payload,ensure_ascii=True)+';const exact=new Map();'+report_display.RENDERER+"""
const assert=require('node:assert/strict');
for(const code of ['CrRLJ','CrR']) assert.equal(reportDisplay('The court finds the State has not overcome the presumption of release under '+code+' 3.2.','li',{}),'法院认定控方未推翻 '+code+' 3.2 下的释放推定。');
assert.equal(reportDisplay('The court finds the State has not overcome the presumption of release under CrRLJ 3X2.','li',{}),undefined);
assert.equal(reportDisplay('The court finds the State has not overcome the presumption of release under Unknown 3.2.','li',{}),undefined);
assert.equal(reportDisplay('The court finds the State has not overcome the presumption of release under CrR 3.2.','input',{}),undefined);
localization.reportRules=[];assert.equal(reportDisplay('The court finds the State has not overcome the presumption of release under CrR 3.2.','li',{}),undefined);
"""
        # reportRules is initialized once; clear its map for the missing-translation case.
        js=js.replace('localization.reportRules=[];assert.equal','reportRules.clear();assert.equal')
        subprocess.run(['node','-'],input=js,text=True,encoding='utf8',check=True)


class PleaPolicyTests(unittest.TestCase):
    def test_collect_only_active_policy_and_trigger_templates(self):
        data=b'''const rules={alpha:{minMonths:6,rationale:"Active reason."},beta:{minMonths:0,rationale:"Unreachable reason."}};const make=()=>({noPleaCharges:[...list],policyMinimums:{...rules}});const decide=(x)=>{const out=[];x.noPleaCharges;x.policyMinimums;x.minMonths;x.rationale;out.push(`Office no-plea list: "${x.c}" cannot be dropped without the sign-off of the elected Prosecuting Attorney, ${x.person}.`);out.push(`Policy floor: ${x.months}mo minimum on "${x.c}" (${x.reason}).`);return {scope:x.scope,triggers:out}};const secret={minMonths:5,rationale:"Hidden reason."};'''
        root=game._parse(data,'fixture').root_node
        rows=report_display._plea_policy_outputs(root,data,game._walk,game._name,game._literal)
        self.assertEqual(len(rows),3)
        self.assertIn(('Active reason.',(),'reason'),rows)
        self.assertFalse(any('Unreachable' in x[0] or 'Hidden' in x[0] for x in rows))
        self.assertEqual(report_display._plea_policy_outputs(game._parse(data.replace(b'x.noPleaCharges',b'x.other'),'fixture').root_node,data.replace(b'x.noPleaCharges',b'x.other'),game._walk,game._name,game._literal),[])
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_trigger_render_and_unknowns(self):
        a='Office no-plea list: "{0}" cannot be dropped without the sign-off of the elected Prosecuting Attorney, {1}.'
        b='Policy floor: {0}mo minimum on "{1}" ({2}).'
        payload={'reportRules':[[a,'清单：{0}须经{1}批准。'],[b,'底线：{1}至少{0}个月（{2}）。'],['Active reason.','政策理由。']]}
        js='const localization='+json.dumps(payload,ensure_ascii=True)+';const exact=new Map([["assault 2","二级袭击"]]);'+report_display.RENDERER+"""
const assert=require('node:assert/strict');
assert.equal(reportDisplay('Office no-plea list: "assault 2" cannot be dropped without the sign-off of the elected Prosecuting Attorney, Jane Doe.','div',{}),'清单：二级袭击须经Jane Doe批准。');
assert.equal(reportDisplay('Policy floor: 12mo minimum on "assault 2" (Active reason.).','div',{}),'底线：二级袭击至少12个月（政策理由。）。');
assert.equal(reportDisplay('Policy floor: 12mo minimum on "assault 2" (Unknown.).','div',{}),undefined);
assert.equal(reportDisplay('Policy floor: 12mo minimum on "assault 2" (Active reason.).','input',{}),undefined);
"""
        subprocess.run(['node','-'],input=js,text=True,encoding='utf8',check=True)
