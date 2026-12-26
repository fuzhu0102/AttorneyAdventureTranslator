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

    def test_bound_debit_sources_only(self):
        source='''const writer=(e,t,n,i,a,s=false)=>{const r=number(i);r!==0&&push(e.incomeHistory,{id:k(),source:t,description:n,amountUSD:r,receivedDate:a,taxable:s})},debit=(e,t,n,i,a)=>writer(e,t,n,-Math.abs(number(i)),a);
        const report=`Paid from checking: ${entry.description}, $${amount}.`;
        const bill={id:k(),category:"HOUSING",description:"Rent - 1BR apartment",amountUSD:5,dueDay:1,recurring:true,autopay:true,essential:true};
        function pay(d){debit(state,"BILL_PAYMENT",`${d.description} (autopay)`,d.amountUSD,now); debit(state,"BILL_PAYMENT",`${d.creditor} payment`,d.amountUSD,now);}
        function elsewhere(debit){debit(state,"BILL_PAYMENT",`Internal ${x} hidden`,10,now)}
        const unrelated={description:"Private secret"};'''
        found,names=self.collect(source)
        self.assertEqual(found,{'{0} (autopay)','{0} payment'})
        self.assertEqual(names,{'Rent - 1BR apartment'})
        self.assertEqual(self.collect(source.replace('incomeHistory','otherHistory')),(set(),set()))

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
                      (item('Rent - 1BR apartment','old/name'),'房租')]
        with TemporaryDirectory() as folder:
            root=Path(folder);(root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',translations,dynamic_sources={'finance_names':{'Rent - 1BR apartment'},'finance_templates':{'{0} payment'}}))
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';import {localize} from './facade.js';
assert.equal(localize('Paid from checking: Jane Doe payment, $1,234.50.'),'从支票账户支付：向Jane Doe付款，$1,234.50。');
assert.equal(localize('Jane Doe payment'),'Jane Doe payment');
assert.equal(localize('Paid from checking: Rent - 1BR apartment, $5.'),'从支票账户支付：房租，$5。');''',encoding='utf8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)


if __name__=='__main__':unittest.main()
