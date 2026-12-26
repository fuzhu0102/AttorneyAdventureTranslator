import json
import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest

import game
import versus_display


@unittest.skipUnless(shutil.which('node'), 'Node.js required')
class VersusDisplayTests(unittest.TestCase):
    def test_demand_patch_and_semantic_sources(self):
        data = b'''const p=a.filter(_=>c.reaches(_));const r=[w.length?`Produced on this demand: ${w.map(_=>_.title).join(", ")}.`:"",k.length?`Already produced: ${k.map(_=>_.title).join(", ")}.`:""].filter(Boolean).join(" ");'''
        patched=versus_display.patch(data,'VersusApp-abcdefgh.js')
        self.assertIn(b'__aatDemandLine(w.map(_=>_.title),"produced")',patched)
        self.assertIn(b'__aatDemandLine(k.map(_=>_.title),"already")',patched)
        self.assertEqual(versus_display.patch(data,'Other.js'),data)
        bad=data.replace(b'.reaches(',b'.unrelated(');self.assertEqual(versus_display.patch(bad,'VersusApp-abcdefgh.js'),bad)
        dest={};versus_display.collect('VersusApp',data,game._record,dest)
        self.assertIn((versus_display.PRODUCED,('{0}',)),dest);self.assertIn((versus_display.ALREADY,('{0}',)),dest)

    def test_special_verdict_and_demand_boundaries(self):
        js='const exact=new Map([["Name, First","甲"],["Second","乙"]]);const localization='+json.dumps({'targetLocale':'zh-CN','versusRules':[[versus_display.PRODUCED,'应要求提交：{0}。'],[versus_display.ALREADY,'此前提交：{0}。'],[versus_display.SPECIAL_VERDICT,'特殊裁决：{0}。'],[versus_display.CONJUNCTION,'{0}及{1}']],'versusAggravators':[['Abuse and Trust','滥用信任'],['Force','武力']]},ensure_ascii=False)+';'+versus_display.RENDERER+'''
const assert=require('assert');
assert.equal(versusDemandLine(['Name, First','Second'],'produced'),'应要求提交：甲、乙。');
assert.equal(versusDemandLine(['Name, First'],'already'),'此前提交：甲。');
assert.equal(versusDemandLine(['Name, First','Unknown'],'produced'),'应要求提交：甲、Unknown。');
assert.equal(versusSpecialVerdict('The jury will be given special verdict forms on Abuse and Trust and Force.'),'特殊裁决：滥用信任及武力。');
assert.equal(versusSpecialVerdict('The jury will be given special verdict forms on Abuse and Trust and Unknown.'),'The jury will be given special verdict forms on Abuse and Trust and Unknown.');
assert.equal(versusSpecialVerdict('The jury heard Abuse and Trust.'),'The jury heard Abuse and Trust.');
'''
        subprocess.run(['node','-e',js],check=True)

    def test_generated_file_and_joined_values(self):
        def item(source, key, placeholders=()):
            return game._Candidate(source, 'test', key, placeholders, 2, 1)
        records = [(item(versus_display.CHARGING, 'renderer/VersusApp/generated case file', ('{0}', '{1}', '{2}')), '控告{0}犯{1}，地点{2}。'),
                   (item(versus_display.RELIANCE, 'renderer/VersusApp/generated case file', ('{0}',)), '主要证据{0}。'),
                   (item(versus_display.CONJUNCTION, 'renderer/VersusApp/generated case file', ('{0}', '{1}')), '{0}及{1}'),
                   (item('Self-Checkout CCTV', 'evidence'), '自助结账录像'),
                   (item('Printed Receipt', 'evidence'), '小票'),
                   (item('Wrongful taking', 'element'), '不法取走'),
                   (item('Theft', 'charge'), '盗窃'),
                   (item('Fraud', 'charge'), '欺诈'),
                   (item('Assault in the Second Degree', 'charge'), '二级袭击'),
                   (item('Possession with Intent to Deliver', 'charge'), 'DELIVERY_TAG'),
                   (item('Breaking and Entering', 'charge'), '闯入罪'),
                   (item('Breaking', 'charge'), '破坏'),
                   (item('Entering', 'charge'), '进入'),
                   (item('Audio and Video', 'evidence'), '音像'),
                   (item('Objection — {0}.', 'objection', ('{0}',)), '异议：{0}。'),
                   (item('Lack of foundation', 'ground'), '缺乏基础'),
                   (item('District Court', 'court'), '地区法院')]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'package.json').write_text('{"type":"module"}')
            (root / 'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root / 'facade.js').write_bytes(game._localization('./vendor.js', records))
            (root / 'test.mjs').write_text('''import assert from 'node:assert/strict';
import {j,localize} from './facade.js';
assert.equal(localize('Self-Checkout CCTV · Printed Receipt'), '自助结账录像 · 小票');
assert.equal(localize('WRONGFUL TAKING · unknown'), '不法取走 · unknown');
assert.equal(localize('Theft + Fraud'), '盗窃 + 欺诈');
const cls='text-sm text-[var(--color-text-primary)] leading-relaxed mb-4';
const source='The State charges Alex Tran with Theft and Fraud in District Court. The defendant has entered a plea of not guilty and the matter is set for trial. The State relies principally on “Self-Checkout CCTV” and “Printed Receipt”.';
assert.equal(j.jsx('p',{className:cls,children:source}).props.children, '控告Alex Tran犯盗窃及欺诈，地点地区法院。 主要证据“自助结账录像”及“小票”。');
assert.equal(j.jsx('p',{className:'other',children:source}).props.children,source);
assert.equal(localize('A and B'), 'A and B');
assert.equal(localize('Objection — lack of foundation.'), '异议：缺乏基础。');
const mixed='The State charges Alex Tran with Assault in the Second Degree and Breaking and Entering in District Court. The defendant has entered a plea of not guilty and the matter is set for trial. The State relies principally on “Audio and Video” and “Printed Receipt”.';
assert.equal(j.jsx('p',{className:cls,children:mixed}).props.children,'控告Alex Tran犯二级袭击及闯入罪，地点地区法院。 主要证据“音像”及“小票”。');
const unknown='The State charges Alex Tran with Theft in Unknown Court. The defendant has entered a plea of not guilty and the matter is set for trial.';
assert.equal(j.jsx('p',{className:cls,children:unknown}).props.children,unknown);
const unknownCharge='The State charges Alex Tran with Unknown Charge in District Court. The defendant has entered a plea of not guilty and the matter is set for trial.';
assert.equal(j.jsx('p',{className:cls,children:unknownCharge}).props.children,unknownCharge);
const delgado=unknownCharge.replace('Unknown Charge','Possession with Intent to Deliver');
assert.ok(j.jsx('p',{className:cls,children:delgado}).props.children.includes('DELIVERY_TAG'));
''', encoding='utf8')
            subprocess.run(['node', str(root / 'test.mjs')], check=True)

    def test_capture_waits_for_final_statement(self):
        def item(source, key, placeholders=()):
            return game._Candidate(source, 'test', key, placeholders, 2, 1)
        core = item(versus_display.CHARGING, 'renderer/VersusApp/generated case file', ('{0}', '{1}', '{2}'))
        broad = item('The State {0}. {1}', 'other', ('{0}', '{1}'))
        records = [(core, '控告{0}犯{1}，地点{2}。'), (broad, '州{0}。{1}'),
                   (item('Theft','charge'), '盗窃'), (item('District Court','court'), '地区法院')]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js', records, observations=[broad]))
            (root/'test.mjs').write_text(r'''import assert from 'node:assert/strict';
import {j} from './facade.js';
const out=[]; globalThis.attorneyTranslationCapture={record:x=>out.push(x)};
const cls='text-sm text-[var(--color-text-primary)] leading-relaxed mb-4';
const source='The State charges Alex Tran with Theft in District Court. The defendant has entered a plea of not guilty and the matter is set for trial.';
assert.equal(j.jsx('p',{className:cls,children:source}).props.children,'控告Alex Tran犯盗窃，地点地区法院。');
await new Promise(resolve=>setTimeout(resolve,1200));
assert.equal(out.filter(x=>x.kind==='failed').length,0);
''',encoding='utf8')
            subprocess.run(['node',str(root/'test.mjs')],check=True)

    def test_candidates_require_real_structure(self):
        dest = {}
        data = b'const a=`The State charges ${x} with ${y} in ${z}.`;const b=`The State relies principally on ${x}.`;'
        versus_display.collect('VersusApp', data, game._record, dest)
        self.assertIn((versus_display.CHARGING, ('{0}', '{1}', '{2}')), dest)
        other = {}
        versus_display.collect('Other', data, game._record, other)
        self.assertFalse(other)
