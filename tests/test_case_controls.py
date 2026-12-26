import json
import shutil
import subprocess
import unittest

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

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_display_only_and_unknowns(self):
        script=r'''const exact=new Map([['Closed','已结案'],['Trial','庭审'],['Discovery','证据开示'],['TRIAL PREP','庭审准备'],['Ambiguous','甲'],['AMBIGUOUS','乙']]);const localization={caseControlRules:[['Case {0}','案件 {0}'],['Courtroom {0}','第{0}法庭']]};
'''+cc.RENDERER+r'''
const assert=require('assert');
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


if __name__=='__main__': unittest.main()
