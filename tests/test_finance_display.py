import json
from pathlib import Path
import shutil
import subprocess
import unittest
import finance_display as finance
import game


class FinanceDisplayTests(unittest.TestCase):
    def collect(self, source):
        data=source.encode();root=game._parse(data,'test').root_node;dest={};names=set()
        finance.collect('Main game',root,data,game._walk,game._name,game._literal,game._scope,game._record,dest,names)
        return {c.source for c in dest.values()},names

    def test_month_and_referral_statistics_are_scoped(self):
        import scoped_meaning
        raw=b'''const stm=x=>x.financial.monthlyStatements;const header="Monthly Statements";e.jsx("span",{className:"font-semibold text-slate-200",children:t.periodLabel});e.jsx("p",{className:"text-slate-400",children:"Charged"}),e.jsx("p",{className:"text-lg font-semibold text-emerald-300",children:n.casesCharged});e.jsx("p",{className:"text-slate-400",children:"Declined"}),e.jsx("p",{className:"text-lg font-semibold text-amber-300",children:n.casesDeclined});'''
        dest={};finance.collect_stat('PracticeDashboard',raw,game._record,dest)
        rows={x.key:x for x in dest.values()};self.assertEqual(set(rows),{finance.CHARGED_KEY,finance.DECLINED_KEY})
        patched=finance.patch(raw,'assets/PracticeDashboard-abcdef.js')
        for part in (b'__aatFinanceMonth(t.periodLabel)',b'data-aat-cases-charged',b'data-aat-cases-declined'):self.assertIn(part,patched)
        self.assertEqual(finance.patch(raw,'assets/Other-abcdef.js'),raw)
        changed=raw.replace(b'n.casesCharged',b'n.casesPending')
        self.assertNotIn(b'data-aat-cases-charged',finance.patch(changed,'assets/PracticeDashboard-abcdef.js'))
        rules=scoped_meaning.rules([(rows[finance.CHARGED_KEY],'已起诉'),(rows[finance.DECLINED_KEY],'不予起诉')])
        self.assertEqual(dict(rules),{finance.CHARGED_KEY:'已起诉',finance.DECLINED_KEY:'不予起诉'})

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_month_format_is_limited_to_complete_date_and_chinese(self):
        script='const localization={targetLocale:"zh-CN"};\n'+finance.RENDERER+'''
const assert=require('node:assert/strict');
assert.equal(financeMonth('January 2026'),'2026年1月');
assert.equal(financeMonth('May 2026'),'2026年5月');
assert.equal(financeMonth('May'),'May');
assert.equal(financeMonth('May 2026 memo'),'May 2026 memo');
localization.targetLocale='en-US';assert.equal(financeMonth('January 2026'),'January 2026');
'''
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_scoped_referral_statistics_do_not_override_other_charged_text(self):
        import scoped_meaning
        old=game._Candidate('Charged','other','renderer/CaseWorkspaceView/div/children',(),2,1)
        charged=game._Candidate('Charged','count',finance.CHARGED_KEY,(),2,1)
        declined=game._Candidate('Declined','count',finance.DECLINED_KEY,(),2,1)
        payload=game._localization('data:text/javascript,export%20const%20j%3D%7B%7D%3B',[(old,'被指控'),(charged,'已起诉'),(declined,'不予起诉')],target='zh-CN').decode()
        import base64
        url='data:text/javascript;base64,'+base64.b64encode(payload.encode()).decode()
        script='import {localize} from '+json.dumps(url)+'; console.log(localize("Charged")); console.log(localize("Declined"));'
        result=subprocess.run(['node','--input-type=module'],input=script,text=True,encoding='utf8',capture_output=True,check=True)
        self.assertEqual(result.stdout.splitlines(),['被指控','Declined'])
        self.assertEqual(dict(scoped_meaning.rules([(charged,'已起诉'),(declined,'不予起诉')])),{finance.CHARGED_KEY:'已起诉',finance.DECLINED_KEY:'不予起诉'})
        rules=dict(scoped_meaning.rules([(charged,'已起诉'),(declined,'不予起诉')]))
        script='const localization='+json.dumps({'scopedMeanings':list(rules.items())},ensure_ascii=False)+';\n'+scoped_meaning.RENDERER+'''
const assert=require('node:assert/strict');
assert.equal(scopedMeaning('p',{'data-aat-cases-charged':true,children:'Charged'}),'已起诉');
assert.equal(scopedMeaning('p',{'data-aat-cases-declined':true,children:'Declined'}),'不予起诉');
assert.equal(scopedMeaning('p',{children:'Charged'}),undefined);
assert.equal(scopedMeaning('p',{children:'Declined'}),undefined);
'''
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)

    def test_bound_debit_sources_only(self):
        source='''const writer=(e,t,n,i,a,s=false)=>{const r=number(i);r!==0&&push(e.incomeHistory,{id:k(),source:t,description:n,amountUSD:r,receivedDate:a,taxable:s})},debit=(e,t,n,i,a)=>writer(e,t,n,-Math.abs(number(i)),a);
        const report=`Paid from checking: ${entry.description}, $${amount}.`;
        const bill={id:k(),category:"HOUSING",description:"Rent - 1BR apartment",amountUSD:5,dueDay:1,recurring:true,autopay:true,essential:true};
        function pay(d){debit(state,"BILL_PAYMENT",`${d.description} (autopay)`,d.amountUSD,now); debit(state,"BILL_PAYMENT",`${d.creditor} payment`,d.amountUSD,now);}
        function elsewhere(debit){debit(state,"BILL_PAYMENT",`Internal ${x} hidden`,10,now)}
        const loan={id:k(),type:"STUDENT_LOAN",creditor:"Federal Student Loans",principalUSD:p,minimumMonthlyPayment:m,currentBalanceUSD:p};
        const custom={type:"STUDENT_LOAN",creditor:player.name,principalUSD:p,minimumMonthlyPayment:m,currentBalanceUSD:p};
        const unrelated={type:"STUDENT_LOAN",creditor:"Private secret"};
        const other={type:"OTHER",creditor:"Unknown person",principalUSD:p,minimumMonthlyPayment:m,currentBalanceUSD:p};'''
        found,names=self.collect(source)
        self.assertEqual(found,{'{0} (autopay)','{0} payment','Federal Student Loans'})
        self.assertEqual(names,{'Rent - 1BR apartment'})
        self.assertEqual(self.collect(source.replace('incomeHistory','otherHistory')),(set(),set()))

    def test_loan_candidate_keeps_existing_report_identity(self):
        data = b'const writer=(e,t,n,i,a,s=false)=>{push(e.incomeHistory,{id:k(),source:t,description:n,amountUSD:i,receivedDate:a})},debit=(e,t,n,i,a)=>writer(e,t,n,-Math.abs(number(i)),a);const report=`Paid from checking: ${x}, $${y}.`;const loan={type:"STUDENT_LOAN",creditor:"Federal Student Loans",principalUSD:p,minimumMonthlyPayment:m,currentBalanceUSD:p};'
        dest={}; names=set(); root=game._parse(data,'test').root_node
        finance.collect('Main game',root,data,game._walk,game._name,game._literal,game._scope,game._record,dest,names)
        item=next(x for x in dest.values() if x.source == 'Federal Student Loans')
        old=game._Candidate(item.source,'Career • report display','renderer/career/report display',(),2,1)
        self.assertEqual(item.entry()['id'],old.entry()['id'])
        self.assertNotIn(item.source,names)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_only_finance_line_translates_known_inner_parts(self):
        payload={'financeNames':{'Rent - 1BR apartment':'房租'},'financeTemplates':{'{0} (autopay)':'{0}（自动扣款）','{0} payment':'{0}付款','{0}: instalment ({1} left)':'{0}分期（剩余{1}期）'},'financeOuter':'已支付：{0}，${1}。'}
        script='const localization='+json.dumps(payload,ensure_ascii=False)+';\n'+finance.RENDERER+'''
function template(s) { const m=/^Paid from checking: (.+), \\$([\\d,]+(?:\\.\\d{1,2})?)\\.$/.exec(s); return m ? `已支付：${m[1]}，$${m[2]}。` : s; }
const assert=require('node:assert/strict');
assert.equal(financeDisplay('Paid from checking: Rent - 1BR apartment (autopay), $1,234.56.'),'已支付：房租（自动扣款），$1,234.56。');
assert.equal(financeDisplay('Paid from checking: Jane Doe payment, $45.'),'已支付：Jane Doe付款，$45。');
assert.equal(financeDisplay('Paid from checking: Jane Doe: instalment (3 left), $50.'),'已支付：Jane Doe分期（剩余3期），$50。');
assert.equal(financeDisplay('Paid from checking: Jane Doe: instalment (abc left), $50.'),undefined);
assert.equal(financeDisplay('Rent - 1BR apartment (autopay)'),undefined);
assert.equal(financeDisplay('Paid from checking: Unknown, $45.'),undefined);
assert.equal(financeDisplay('Paid from checking: Jane Doe payment, $-45.'),undefined);
'''
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_real_facade_keeps_unknown_recipient_and_scope(self):
        from tempfile import TemporaryDirectory
        def item(source,key,tokens=()):return game._Candidate(source,'test',key,tokens,2,1)
        translations=[(item(finance.OUTER,'old/key',('{0}','{1}')),'从支票账户支付：{0}，${1}。'),
                      (item('{0} payment',finance.KEY,('{0}',)),'向{0}付款'),
                      (item('Rent - 1BR apartment','old/name'),'房租'),
                      (item('Federal Student Loans','renderer/career/report display'),'联邦学生贷款')]
        with TemporaryDirectory() as folder:
            root=Path(folder);(root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',translations,dynamic_sources={'finance_names':{'Rent - 1BR apartment'},'finance_templates':{'{0} payment','Federal Student Loans'}}))
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';import {localize} from './facade.js';
assert.equal(localize('Paid from checking: Jane Doe payment, $1,234.50.'),'从支票账户支付：向Jane Doe付款，$1,234.50。');
assert.equal(localize('Jane Doe payment'),'Jane Doe payment');
assert.equal(localize('Paid from checking: Federal Student Loans payment, $1,874.'),'从支票账户支付：向联邦学生贷款付款，$1,874。');
assert.equal(localize('Paid from checking: Rent - 1BR apartment, $5.'),'从支票账户支付：房租，$5。');''',encoding='utf8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)


if __name__=='__main__':unittest.main()

class FinanceListsTests(unittest.TestCase):
    def test_source_domain_excludes_shadowed_writer(self):
        data=b'''const writer=(e,t,n,i,a,s=false)=>{push(e.incomeHistory,{id:k(),source:t,description:n,amountUSD:i,receivedDate:a})},debit=(e,t,n,i,a)=>writer(e,t,n,-Math.abs(number(i)),a);const report=`Paid from checking: ${x}, $${y}.`;debit(state,"BILL_PAYMENT",name,1,date);function unrelated(writer){writer(state,"BOGUS",name,1,date)}'''
        dest={}; domains={}
        finance.collect('Main game',game._parse(data,'test').root_node,data,game._walk,game._name,game._literal,game._scope,game._record,dest,set(),domains)
        self.assertEqual(domains.get('finance_source'),{'BILL_PAYMENT'})

    def test_codes_require_finance_key(self):
        own=game._Candidate('DISCRETIONARY','finance',finance.CATEGORY_KEY,(),2,1)
        unrelated=game._Candidate('DISCRETIONARY','other','renderer/Other',(),2,1)
        self.assertEqual(finance.code_rules([(own,'可自由支配'),(unrelated,'无关')],{'DISCRETIONARY'},finance.CATEGORY_KEY),{'DISCRETIONARY':'可自由支配'})
        self.assertEqual(finance.code_rules([(unrelated,'无关')],{'DISCRETIONARY'},finance.CATEGORY_KEY),{})

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_facade_keeps_category_scoped_and_localizes_salary(self):
        from tempfile import TemporaryDirectory
        def item(source,key):return game._Candidate(source,'test',key,(),2,1)
        rows=[(item('DISCRETIONARY',finance.CATEGORY_KEY),'可自由支配'),
              (item('Intern paycheck','renderer/Main game/game data/description'),'实习薪资')]
        with TemporaryDirectory() as temp:
            root=Path(temp);(root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',rows,dynamic_sources={'finance_category':{'DISCRETIONARY'}}))
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';import {financeField,localize,j} from './facade.js';
assert.equal(financeField('DISCRETIONARY','category'),'可自由支配');
assert.equal(localize('DISCRETIONARY'),'DISCRETIONARY');
assert.equal(localize('Discretionary'),'Discretionary');
assert.equal(j.jsx('div',{children:financeField('Intern paycheck','description')}).children,'实习薪资');
''',encoding='utf8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)

    def test_scoped_patch_and_fallbacks(self):
        data=b'''const t=j(s=>s.financial.incomeHistory); t.slice().reverse().slice(0,30).map(s=>e.jsx("div",{children:[e.jsx("div",{children:s.description}),e.jsx("div",{children:[de(s.receivedDate)," - ",s.source]})]}));const s=j(a=>a.financial.monthlyExpenses);s.map(a=>e.jsx("div",{children:[e.jsx("div",{children:a.name}),e.jsx("div",{children:[a.frequency," - ",a.category]})]}));o.unpaidBills.map(u=>e.jsx("div",{children:u.name}));const outside=foo.source;'''
        out=finance.patch(data,'release/build/assets/PracticeDashboard-12345678.js')
        self.assertEqual(out.count(b'__aatFinanceField('),5)
        self.assertIn(b'const outside=foo.source',out)
        self.assertEqual(finance.patch(data,'release/build/assets/Other-12345678.js'),data)
        self.assertEqual(finance.patch(data.replace(b'financial.incomeHistory',b'financial.otherHistory'),'release/build/assets/PracticeDashboard-12345678.js').count(b'__aatFinanceField('),3)
        malformed=data.replace(b'children:a.name}',b'children:a.nameExtra}').replace(b'a.category]',b'othera.category]')
        changed=finance.patch(malformed,'release/build/assets/PracticeDashboard-12345678.js')
        self.assertIn(b'children:a.nameExtra}',changed)
        self.assertIn(b'othera.category]',changed)
        self.assertEqual(changed.count(b'__aatFinanceField('),3)
        game._parse(out,'fixture')

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_fields_use_scoped_existing_translations(self):
        payload={'financeNames':{'Electric, water, internet':'水电网','Federal Student Loans':'联邦助学贷款'},'financeTemplates':{'{0} (autopay)':'{0}（自动支付）','{0} payment':'{0}付款'},'financeCategories':{'UTILITIES':'公用事业'},'financeSources':{'BILL_PAYMENT':'账单支付'}}
        script='const localization='+json.dumps(payload,ensure_ascii=True)+';\n'+finance.RENDERER+'''
const assert=require('node:assert/strict');
assert.equal(financeField('Electric, water, internet (autopay)','description'),'水电网（自动支付）');
assert.equal(financeField('Federal Student Loans payment','description'),'联邦助学贷款付款');
assert.equal(financeField('Jane Doe payment','description'),'Jane Doe付款');
assert.equal(financeField('Jane Custom','description'),'Jane Custom');
assert.equal(financeField('UTILITIES','category'),'公用事业');
assert.equal(financeField('BILL_PAYMENT','source'),'账单支付');
assert.equal(financeField('UNKNOWN','source'),'UNKNOWN');
assert.equal(financeField('constructor','source'),'constructor');
assert.equal(financeField('__proto__','category'),'__proto__');
assert.equal(financeField(123,'description'),123);
'''
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)


class FinanceDebtTests(unittest.TestCase):
    def test_scoped_debt_patch_and_expense_fallback(self):
        data = b'const s=j(a=>a.financial.monthlyExpenses);s.map(a=>e.jsx("div",{children:[e.jsx("div",{children:a.name}),e.jsx("div",{children:[a.frequency," - ",a.category]})]}));e.jsx("span",{title:o.debts.map(u=>`${u.creditor}: ${Z(u.minimumMonthlyPayment)}/mo`).join("; "),children:"Debt Payments"});'
        out = finance.patch(data, 'release/build/assets/PracticeDashboard-12345678.js')
        self.assertIn(b'children:__aatFinanceField(a,"expense")', out)
        self.assertIn(b'map(u=>__aatFinanceField(`${u.creditor}: ${Z(u.minimumMonthlyPayment)}/mo`,"debt") )', out)
        game._parse(out, 'fixture')
        altered = data.replace(b'u.minimumMonthlyPayment)', b'u.minimumMonthlyPaymentExtra)')
        self.assertNotIn(b'"debt"', finance.patch(altered, 'release/build/assets/PracticeDashboard-12345678.js'))

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_debt_and_expense_existing_translations_only(self):
        payload = {'financeNames': {'Federal Student Loans': '联邦助学贷款', 'Electric, water, internet': '水电网'}, 'financeTemplates': {'{0}/mo': '{0}/月', 'Federal Student Loans: {0}/mo': '联邦助学贷款：每月 {0}'}}
        script = 'const localization='+json.dumps(payload, ensure_ascii=True)+';\n'+finance.RENDERER+"""
const assert=require('node:assert/strict');
assert.equal(financeField('Federal Student Loans: $1,874/mo','debt'),'联邦助学贷款：每月 $1,874');
assert.equal(financeField('Jane; Doe: $45/mo','debt'),'Jane; Doe: $45/月');
assert.equal(financeField({description:'Electric, water, internet'},'expense'),'水电网');
assert.equal(financeField({name:'My custom',description:'Electric, water, internet'},'expense'),'My custom');
assert.equal(financeField({description:'My custom'},'expense'),'My custom');
"""
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)


class FinanceExpenseMetadataTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_missing_fields_and_other_values(self):
        script='const localization={financeCategories:{HOUSING:"住房"}};'+finance.RENDERER+"""
const assert=require('node:assert/strict');
assert.deepEqual(financeField({frequency:'monthly',category:'HOUSING'},'expenseMeta'),['monthly',' - ','住房']);
assert.equal(financeField({category:'HOUSING'},'expenseMeta'),'住房');
assert.equal(financeField({frequency:'monthly'},'expenseMeta'),'monthly');
assert.equal(financeField({},'expenseMeta'),'');
assert.equal(financeField({category:'UNKNOWN'},'expenseMeta'),'UNKNOWN');
"""
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)
    def test_only_expense_component_is_patched(self):
        data=b'const s=j(a=>a.financial.monthlyExpenses);s.map(a=>e.jsx("div",{children:[e.jsx("div",{children:a.name}),e.jsx("div",{children:[a.frequency," - ",a.category]})]}));e.jsx("div",{children:[b.frequency," - ",b.category]});'
        out=finance.patch(data,'release/build/assets/PracticeDashboard-12345678.js')
        self.assertIn(b'children:__aatFinanceField(a,"expenseMeta")',out)
        self.assertIn(b'children:[b.frequency," - ",b.category]',out)
        game._parse(out,'fixture')


class FinanceStatementDateTests(unittest.TestCase):
    def test_statement_date_site_requires_component_and_both_uses(self):
        data=b'const Ni=({statement:t,expanded:s,onToggle:n})=>{const a=1,l=de(t.timestamp,{month:"short",day:"numeric",year:"numeric"});return e.jsx("div",{title:`Unpaid when this statement was taken ${l}`,children:["Balances as of ",l]})};const unrelated=de(t.timestamp,{month:"short",day:"numeric",year:"numeric"});'
        path='release/build/assets/PracticeDashboard-12345678.js'
        out=finance.patch(data,path)
        self.assertEqual(out.count(b'"statementDate"'),1)
        self.assertIn(b'unrelated=de(t.timestamp,',out)
        game._parse(out,'fixture')
        self.assertEqual(finance.patch(data.replace(b'Balances as of ',b'Other '),path),data.replace(b'Balances as of ',b'Other '))
        self.assertEqual(finance.patch(data,'release/build/assets/Other-12345678.js'),data)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_reuse_date_formatter_and_fallback(self):
        import live_extra
        script='const localization={targetLocale:"zh-CN"};'+live_extra.DATE_RENDERER+finance.RENDERER+"""
const assert=require('node:assert/strict');
assert.equal(financeField('Jan 31, 2026','statementDate'),'2026年1月31日');
assert.equal(financeField('February 29, 2024','statementDate'),'2024年2月29日');
assert.equal(financeField('Feb 29, 2025','statementDate'),'Feb 29, 2025');
assert.equal(financeField('2026年1月31日','statementDate'),'2026年1月31日');
assert.equal(financeField('31 janvier 2026','statementDate'),'31 janvier 2026');
assert.equal(financeField('', 'statementDate'),'');
assert.equal(financeField(null,'statementDate'),null);
localization.targetLocale='fr-FR';assert.equal(financeField('Jan 31, 2026','statementDate'),'Jan 31, 2026');
"""
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)


class UnpaidBillDisplayTests(unittest.TestCase):
    def test_only_unpaid_list_and_collected_template(self):
        data=b'''o.unpaidBills.map(u=>e.jsxs("div",{children:[e.jsx("div",{children:u.name}),e.jsxs("div",{children:["Due ",de(u.dueDate)]}),e.jsx("span",{children:Z(u.amountUSD)}),e.jsx(E,{onClick:()=>pay(u.id),children:"Pay"}),e.jsx(E,{onClick:()=>skip(u.id),children:"Skip"})]})); e.jsx("div",{children:v.name});'''
        out=finance.patch(data,'release/build/assets/PracticeDashboard-12345678.js')
        self.assertIn(b'children:__aatFinanceField(u,"expense")',out)
        self.assertIn(b'children:__aatFinanceField(u,"billDue",de(u.dueDate))',out)
        for token in (b'Z(u.amountUSD)',b'pay(u.id)',b'skip(u.id)',b'children:v.name'): self.assertIn(token,out)
        self.assertFalse(game._parse(out,'fixture').root_node.has_error)
        dest={};finance.collect('PracticeDashboard',game._parse(data,'x').root_node,data,game._walk,game._name,game._literal,game._scope,game._record,dest,set(),{})
        self.assertTrue(any(x.source==finance.BILL_DUE and x.key==finance.BILL_DUE_KEY for x in dest.values()))
        self.assertEqual(finance.patch(data,'Other-12345678.js'),data)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_due_day_uses_real_template_localization(self):
        from tempfile import TemporaryDirectory
        c=game._Candidate(finance.BILL_DUE,'test',finance.BILL_DUE_KEY,('{0}',),2,1)
        with TemporaryDirectory() as temp:
            root=Path(temp);(root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',[(c,'每月{0}日到期')]))
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';import {financeField} from './facade.js';
assert.equal(financeField({recurring:true,dueDay:1},'billDue',''),'每月1日到期');
assert.equal(financeField({recurring:true,dueDay:0},'billDue',''),null);
''',encoding='utf8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_due_dates_and_names_never_invented(self):
        script='const localization={financeNames:{"Rent - 1BR apartment":"公寓租金"}}; function localize(x){return x.replace(/^Due on day (\\d+) of each month$/, "每月$1日到期");}'+finance.RENDERER+'''
const assert=require('node:assert/strict');
assert.equal(financeField({description:'Rent - 1BR apartment'},'expense'),'公寓租金');
assert.equal(financeField({name:'Custom',description:'Rent - 1BR apartment'},'expense'),'Custom');
assert.equal(financeField({description:'Unknown name'},'expense'),'Unknown name');
assert.equal(financeField({recurring:true,dueDay:1},'billDue', ''),'每月1日到期');
assert.equal(financeField({recurring:false,dueDay:1},'billDue', ''),null);
assert.equal(financeField({recurring:true,dueDay:32},'billDue', ''),null);
assert.equal(financeField({},'billDue','unexpected'),null);
assert.deepEqual(financeField({dueDate:'2026-02-01',recurring:true,dueDay:1},'billDue','Feb 1'),['Due ','Feb 1']);
''';subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)
