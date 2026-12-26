import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import case_controls as cc


class CaseControlsTests(unittest.TestCase):
    def test_source_gating(self):
        found=[]
        record=lambda dest, source, *args, **kwargs: found.append(source)
        cc.collect('Main game',b'`Case ${ .caseNumber||"#" breadcrumbs: case_workspace',record,{})
        cc.collect('CaseWorkspaceView',b'.docketDate," - ", x.courtroom First Appearance',record,{})
        self.assertEqual(found,[cc.CASE,cc.ROOM])
        cc.collect('Other',b'`Case ${ .caseNumber||"#" breadcrumbs: case_workspace',record,{})
        self.assertEqual(len(found),2)
        cc.collect('Main game', b'courtroom:`First Appearance Courtroom ${1+Math.floor(a()*4)}`', record, {})
        self.assertEqual(found[-1], cc.FIRST_ROOM)
        cc.collect('Main game', b'courtroom:`First Appearance Courtroom ${1+Math.floor(a()*5)}`', record, {})
        self.assertEqual(len(found),3)

    def test_selector_collects_civil_roles_only_with_verified_source(self):
        data=b'ks={defendant:"Defendant",plaintiff:"Plaintiff",appellant:"Appellant"};defendantRole:wt(x)'
        found={}
        import game
        cc.collect('ArraignmentOverlay', data, game._record, found)
        self.assertEqual({x.source for x in found.values()}, {'Plaintiff','Appellant'})
        other={}
        cc.collect('ArraignmentOverlay', data.replace(b'appellant:"Appellant"',b'appellant:"Other"'), game._record, other)
        self.assertFalse(other)

    def test_trial_countdown_requires_exact_producer_and_site(self):
        import game
        producer = b'Oi=t=>t<0?`${Math.abs(t)}d overdue`:t===0?"today":t===1?"tomorrow":`in ${t}d`'
        site = b'e.jsx("span",{className:`font-mono text-xs font-bold w-20 text-right ${Ui(r.daysOut)}`,children:Oi(r.daysOut)})'
        data=producer+site; name='release/build/assets/PracticeDashboard-Abcd.js'; found={}
        cc.collect('PracticeDashboard',data,game._record,found)
        self.assertEqual({x.source for x in found.values()},{'in {0}d','{0}d overdue'})
        self.assertIn(b'data-aat-trial-countdown',cc.patch(data,name))
        self.assertNotIn(b'data-aat-trial-countdown',cc.patch(producer+site+site,name))
        self.assertNotIn(b'data-aat-trial-countdown',cc.patch(data.replace(b'd overdue',b'd late'),name))

    def test_case_list_role_patch_unique_and_scoped(self):
        site = 'e.jsxs("span",{children:[c.defendantName,c.defendantRole?` (${c.defendantRole})`:""," • ",c.caseNumber]})'.encode('utf8')
        name = 'release/build/assets/PracticeDashboard-Abcd.js'
        self.assertIn(b'data-aat-case-list-role', cc.patch(site, name))
        self.assertEqual(cc.patch(site + site, name), site + site)
        self.assertEqual(cc.patch(site, 'Other.js'), site)

    def test_first_appearance_patch_is_unique_and_scoped(self):
        site = b'title:"First appearance recorded",description:m.firstAppearance?.courtroom?m.firstAppearance.courtroom:"Initial hearing logged."'
        name = 'release/build/assets/CaseWorkspaceView-Abcd.js'
        patched = cc.patch(site, name)
        self.assertIn(b'__aatCaseControlRoom(m.firstAppearance?.courtroom?m.firstAppearance.courtroom:"Initial hearing logged.")', patched)
        self.assertEqual(cc.patch(site + site, name), site + site)
        self.assertEqual(cc.patch(site, 'Other.js'), site)
        self.assertEqual(cc.patch(site.replace(b'First appearance recorded', b'Other'), name), site.replace(b'First appearance recorded', b'Other'))

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_display_only_and_unknowns(self):
        script=r'''const exact=new Map([['Closed','已结案'],['Trial','庭审'],['Discovery','证据开示'],['TRIAL PREP','庭审准备'],['Ambiguous','甲'],['AMBIGUOUS','乙']]);const localization={caseControlRules:[['Case {0}','案件 {0}'],['Courtroom {0}','第{0}法庭'],['First Appearance Courtroom {0}','初庭第{0}法庭']]};
'''+cc.RENDERER+r'''
const assert=require('assert');
function template(s) {return s==='in 55d'?'55 days':s==='4d overdue'?'4 days late':s;}
exact.set('today','TODAY');exact.set('tomorrow','TOMORROW');
for (const [value,want] of [['in 55d','55 days'],['4d overdue','4 days late'],['today','TODAY'],['tomorrow','TOMORROW']])
 assert.equal(caseControlChildren('span',{'data-aat-trial-countdown':true,children:value}),want);
assert.equal(caseControlChildren('span',{children:'in 55d'}),undefined);

exact.set('Defendant','被告');exact.set('Plaintiff','原告');exact.set('Appellant','上诉人');exact.set('Client','委托人');
for (const [en,zh] of [['Defendant','被告'],['Plaintiff','原告'],['Appellant','上诉人'],['Client','委托人']])
 assert.deepEqual(caseControlChildren('span',{'data-aat-case-list-role':true,children:['Logan Yoon',` (${en})`,' • ','CR-2026-170']}),['Logan Yoon',` (${zh})`,' • ','CR-2026-170']);
assert.equal(caseControlChildren('span',{'data-aat-case-list-role':true,children:['Logan',' (Unknown)',' • ','CR-1']}),undefined);
assert.equal(caseControlChildren('span',{children:['Logan',' (Defendant)',' • ','CR-1']}),undefined);

assert.equal(caseControlRoom('Courtroom 2C'),'第2C法庭');
assert.equal(caseControlRoom('Courtroom 9Z'),'第9Z法庭');
assert.equal(caseControlRoom('First Appearance Courtroom 3'),'初庭第3法庭');
assert.equal(caseControlRoom('Courtroom 2C evil'),'Courtroom 2C evil');
assert.equal(caseControlRoom('First Appearance Courtroom 0'),'First Appearance Courtroom 0');
assert.equal(caseControlRoom('Initial hearing logged.'),'Initial hearing logged.');
assert.equal(caseControlChildren('span',{className:'breadcrumb__text breadcrumb__text--current',children:'Case CR-2026-072'}),'案件 CR-2026-072');
assert.equal(caseControlChildren('p',{className:'text-lg font-semibold text-purple-200 uppercase',children:'closed'}),'已结案');
assert.equal(caseControlChildren('p',{className:'text-lg font-semibold text-purple-200 uppercase',children:'TRIAL'}),'庭审');
assert.equal(caseControlChildren('p',{className:'text-lg font-semibold text-purple-200 uppercase',children:'discovery'}),'证据开示');
assert.equal(caseControlChildren('p',{className:'text-lg font-semibold text-purple-200 uppercase',children:'trial prep'}),'庭审准备');
assert.equal(caseControlChildren('p',{className:'text-lg font-semibold text-purple-200 uppercase',children:'ambiguous'}),undefined);
assert.deepEqual(caseControlChildren('p',{className:'text-sm text-[var(--color-text-primary)] leading-relaxed',children:['1/15/2026',' - ','Courtroom 2D']}),['1/15/2026',' - ','第2D法庭']);
assert.equal(caseControlChildren('input',{className:'breadcrumb__text',children:'Case CR-2026-072'}),undefined);
assert.equal(caseControlChildren('span',{className:'breadcrumb__text',children:'Case Unknown Person'}),undefined);
assert.equal(caseControlChildren('p',{className:'text-lg font-semibold text-purple-200 uppercase',children:'Unknown'}),undefined);
assert.equal(caseControlChildren('p',{className:'text-sm text-[var(--color-text-primary)] leading-relaxed',children:['Unknown',' - ','Courtroom 2D']}),undefined);
'''
        subprocess.run(['node','-'],input=script,check=True,text=True,encoding='utf8')


class HearingScheduleTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_arraignment_us_date_uses_scoped_real_generated_facade(self):
        import game
        source = 'The court has set the arraignment for {0}. It is held on that day.'
        for mode in (1, 2):
          with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
            item = game._Candidate(source, 'test', 'renderer/CaseWorkspaceView/p/children', ('{0}',), 2, mode)
            facade = game._localization('./vendor.js', [(item, '法院已将提审定于{0}。提审在该日进行。')], target='zh-CN')
            root = Path(directory)
            (root/'package.json').write_text('{"type":"module"}', encoding='utf8')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({props:p}),jsxs:(t,p)=>({props:p})};', encoding='utf8')
            (root/'facade.js').write_bytes(facade)
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';
import {j} from './facade.js';
const p={className:'text-xs text-emerald-200/80','data-testid':'arraignment-set-for',children:['The court has set the arraignment for ','2/3/2026','. It is held on that day.']};
assert.equal(j.jsxs('p',p).props.children,'法院已将提审定于2026年2月3日。提审在该日进行。');
''', encoding='utf8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_arraignment_date_rejects_unknown_scope_and_invalid_date(self):
        import live_extra
        script="const exact=new Map();const localization={targetLocale:'zh-CN'};"+live_extra.DATE_RENDERER+cc.RENDERER+'''
const assert=require('node:assert/strict');
function template(s){return s.replace('The court has set the arraignment for ','DATE: ').replace('. It is held on that day.','');}
const p={'data-testid':'arraignment-set-for',children:['The court has set the arraignment for ','2/3/2026','. It is held on that day.']};
assert.equal(caseControlChildren('p',p),'DATE: 2026年2月3日');
for(const value of ['2/30/2026','13/3/2026','2026-02-03','Feb 3, 2026','2/3/26'])
  assert.equal(caseControlChildren('p',{...p,children:[p.children[0],value,p.children[2]]}),undefined);
assert.equal(caseControlChildren('p',{...p,'data-testid':'other'}),undefined);
assert.equal(caseControlChildren('span',p),undefined);
assert.equal(caseControlChildren('p',{...p,children:['Other ',p.children[1],p.children[2]]}),undefined);
localization.targetLocale='en-US';assert.equal(caseControlChildren('p',p),undefined);
'''
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_components_reuse_rules_and_date(self):
        import live_extra
        script="const exact=new Map();const localization={targetLocale:'zh-CN',caseControlRules:[['Courtroom {0}','法庭 {0}'],['Set by the court at the arraignment ({0})','由法院在提审时确定（{0}）']]};function localize(x){return x==='Scheduled: '?'已排期： ':x;}"+live_extra.DATE_RENDERER+cc.RENDERER+"""
const assert=require('node:assert/strict');
const scheduled={children:['Scheduled: ','2026-02-02',' - ','Courtroom 2C']};
assert.deepEqual(caseControlChildren('span',scheduled),['已排期： ','2026-02-02',' - ','法庭 2C']);
assert.equal(caseControlChildren('span',{children:['Scheduled: ','2026-02-02',' - ','Central Courthouse']}),undefined);
assert.equal(caseControlChildren('div',scheduled),undefined);
const date={className:'text-slate-300',children:['Set by the court at the arraignment (','Feb 3',')']};
assert.equal(caseControlChildren('span',date),'由法院在提审时确定（2月3日）');
assert.equal(caseControlChildren('p',{...date,'data-testid':'days-to-trial-at-arraignment'}),'由法院在提审时确定（2月3日）');
assert.equal(caseControlChildren('span',{...date,className:'other'}),undefined);
assert.equal(caseControlChildren('span',{...date,children:[date.children[0],'Feb 30',')']}),undefined);
assert.equal(caseControlChildren('span',{...date,children:[date.children[0],'2月3日',')']}),undefined);
localization.targetLocale='fr-FR';assert.equal(caseControlChildren('span',date),undefined);
"""
        subprocess.run(['node','-'],input=script,check=True,text=True,encoding='utf8')
    def test_ambiguous_template_not_used(self):
        from types import SimpleNamespace
        item=SimpleNamespace(source=cc.TRIAL_DATE,expanded=('{0}',))
        self.assertEqual(cc.rules([(item,'甲{0}'),(item,'乙{0}')]),[])

if __name__=='__main__': unittest.main()
