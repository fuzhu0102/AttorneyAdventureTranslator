import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, scoped_meaning as sm

class ScopedAdditionalTests(unittest.TestCase):
    def test_new_candidates_are_distinct_and_guarded(self):
        cases = [
            ('CaseWorkspaceView', b'"data-testid":`case-need-action-${d.id}`,"data-opens-case-tab":d.action,children:d.actionLabel??"Open"', sm.OPEN_ACTION_KEY),
            ('PracticeDashboard', b'P=i?"Refer to conflicts panel":"Decline"', sm.INTAKE_KEY),
            ('Main game', b'id:"reject",label:"Decline",description:"Send to voicemail"', sm.CALL_KEY),
            ('TrialView', b'openness:"Open",authorityLean:', sm.OPEN_TRAIT_KEY),
        ]
        all_found = {}
        for screen, data, key in cases:
            sm.collect_evidence_metric(screen, data, game._record, all_found)
            isolated = {}
            sm.collect_evidence_metric(screen, data + data, game._record, isolated)
            self.assertFalse(isolated)
            self.assertIn(key, [c.key for c in all_found.values()])
        self.assertEqual(len(all_found), 4)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_scoped_rendering_rejects_other_sites(self):
        rules = [[k, 'VALUE' + str(i)] for i, (k, _) in enumerate(sm._NEW)]
        script = 'const localization={scopedMeanings:' + json.dumps(rules) + '};' + sm.RENDERER + """
const assert=require('node:assert/strict');
assert.equal(scopedMeaning('button',{'data-testid':'case-need-action-x','data-opens-case-tab':'trial',children:'Open'}),'VALUE0');
assert.equal(scopedMeaning('button',{'data-testid':'case-need-action-x',children:'Open'}),undefined);
assert.equal(scopedMeaning('button',{'data-testid':'intake-decline-assignment-btn',children:'Decline'}),'VALUE1');
assert.equal(scopedMeaning('div',{'data-aat-call-decline':true,children:'Decline'}),'VALUE2');
assert.equal(scopedMeaning('span',{'data-aat-juror-openness':true,children:'Open'}),'VALUE3');
assert.equal(scopedMeaning('span',{children:'Open'}),undefined);
"""
        subprocess.run(['node','-'], input=script, text=True, encoding='utf8', check=True)

    def test_found_metric_needs_both_label_and_calculation(self):
        label = b'e.jsx("span",{className:"kanban-card-metric-label",children:"Discovery"}),e.jsxs("span",{className:"kanban-card-metric-value",children:[c.discoveryPercent,"%"]})'
        ratio = b'discoveryPercent:Math.floor((m.evidence?.filter(v=>v.discovered).length||0)/Math.max(m.evidence?.length||1,1)*100)'
        def candidates(data):
            found = {}
            sm.collect_evidence_metric('CaseWorkspaceView', data, game._record, found)
            return list(found.values())
        item, = candidates(label + ratio)
        self.assertEqual(sm.rules([(item, 'Found')]), [(sm.FOUND_KEY, 'Found')])
        for data in (label, ratio, label + label + ratio, label + ratio.replace(b'discovered', b'disclosedOn')):
            self.assertEqual(candidates(data), [])

    def test_day_report_sections_require_five_fields_and_display_site(self):
        data = b'''const headings={missed:"Missed in court",cost:"What it cost you",progress:"What your work produced",docket:"New on the docket",money:"Money"};const display={className:"day-report__section-title"};'''
        def sources(raw):
            found = {}
            game._script_candidates(raw, 'release/build/assets/index-abcdef01.js', found, {})
            return {c.source for c in found.values()}
        expected = {'Missed in court', 'What it cost you', 'What your work produced', 'New on the docket', 'Money'}
        self.assertTrue(expected <= sources(data))
        styles = b'const styles={missed:"day-report__section--missed",cost:"day-report__section--cost",progress:"day-report__section--progress",docket:"day-report__section--docket",money:"day-report__section--money"};'
        combined = sources(data + styles)
        self.assertTrue(expected <= combined)
        self.assertFalse(any('day-report__section--' in s for s in combined))
        self.assertNotIn('Missed in court', sources(data.replace(b'day-report__section-title', b'other')))
        self.assertNotIn('What it cost you', sources(data.replace(b'cost:', b'other:')))

    def test_day_report_next_has_separate_scan_candidate(self):
        site = self.candidate('Next', 'renderer/Main game/h3/children', 'release/build/assets/index-test.js')
        found = sm.split([], {}, {site.group: [site]})
        self.assertEqual([(c.source, c.key) for c in found], [('Next', sm.DAY_NEXT_KEY)])
        self.assertEqual(sm.split([], {}, {site.group: [site, site]}), [])
        other = self.candidate('Next', 'renderer/Main game/button/children', 'release/build/assets/index-test.js')
        self.assertEqual(sm.split([], {}, {other.group: [other]}), [])
        self.assertEqual(sm.rules([(found[0], 'UPCOMING')]), [(sm.DAY_NEXT_KEY, 'UPCOMING')])

    def test_every_scoped_key_is_excluded_from_generated_whole_table(self):
        sources = {spec[3]: spec[0] for spec in sm._SPECS}
        sources.update({sm.DAY_NEXT_KEY: 'Next', sm.FOUND_KEY: 'Discovery',
                        'renderer/PracticeDashboard/referral cases charged': 'Charged',
                        'renderer/PracticeDashboard/referral cases declined': 'Declined'})
        sources.update(dict(sm._NEW))
        self.assertEqual(set(sources), set(sm.SCOPED_KEYS))
        for key, source in sources.items():
            with self.subTest(key=key):
                item = self.candidate(source, key, 'release/build/assets/index-test.js')
                raw = game._localization('./vendor.js', [(item, 'SCOPED VALUE')], target='zh-CN')
                payload = json.loads(raw.split(b'const localization = ', 1)[1].split(b';\n', 1)[0])
                self.assertNotIn(source, dict(payload['whole']))
                self.assertTrue(payload['scopedMeanings'])

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_generated_facade_keeps_next_scoped_in_both_orders(self):
        scoped = self.candidate('Next', sm.DAY_NEXT_KEY, 'release/build/assets/index-test.js')
        ordinary = self.candidate('Next', 'renderer/LawSchoolDashboard/button/children',
                                  'release/build/assets/LawSchoolDashboard-test.js')
        self.assertTrue({spec[3] for spec in sm._SPECS} | {sm.DAY_NEXT_KEY} <= sm.SCOPED_KEYS)
        for rows in ([(scoped, 'UPCOMING'), (ordinary, 'NEXT PAGE')],
                     [(ordinary, 'NEXT PAGE'), (scoped, 'UPCOMING')],
                     [(scoped, 'UPCOMING')]):
            with self.subTest(rows=len(rows), first=rows[0][0].key), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / 'package.json').write_text('{"type":"module"}', encoding='utf-8')
                (root / 'vendor.js').write_text(
                    'export const j={jsx:(type,props)=>({type,props}),jsxs:(type,props)=>({type,props})};',
                    encoding='utf-8')
                (root / 'facade.js').write_bytes(game._localization('./vendor.js', rows, target='zh-CN'))
                expected = 'NEXT PAGE' if len(rows) == 2 else 'Next'
                (root / 'test.mjs').write_text(
                    'import assert from "node:assert/strict"; import {j,localize} from "./facade.js";\n'
                    'assert.equal(j.jsx("h3",{className:"day-report__next-title",children:"Next"}).props.children,"UPCOMING");\n'
                    f'assert.equal(j.jsx("button",{{children:"Next"}}).props.children,{json.dumps(expected)});\n'
                    f'assert.equal(localize("Next"),{json.dumps(expected)});\n', encoding='utf-8')
                subprocess.run(['node', str(root / 'test.mjs')], check=True)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_day_report_next_only_changes_the_verified_heading(self):
        script = 'const localization={scopedMeanings:' + json.dumps([[sm.DAY_NEXT_KEY, 'UPCOMING']]) + '};' + sm.RENDERER + '''
const assert=require('node:assert/strict');
const props={className:'day-report__next-title',children:'Next'};
assert.equal(scopedMeaning('h3',props),'UPCOMING');
assert.equal(scopedMeaning('button',props),undefined);
assert.equal(scopedMeaning('h3',{...props,className:'other'}),undefined);
assert.equal(scopedMeaning('h3',{...props,children:'Back'}),undefined);
'''
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)

    def test_openness_patch_with_renamed_helper_and_keys(self):
        source = b'const a={openness:"Open",authorityLean:"openness"};e.jsx("span",{title:o.label,children:fn9(K1)},K1);e.jsx("span",{children:fn9(K2)},K2);e.jsx("span",{children:fn9(K3)},K3);'
        path = 'release/build/assets/TrialView-a.js'
        patched = sm.patch(source, path)
        self.assertNotEqual(patched, source)
        self.assertEqual(patched.count(b'"data-aat-juror-openness":'), 3)
        self.assertIn(b'"data-aat-juror-openness":K1==="openness",children:fn9(K1)', patched)
        self.assertIn(b'"data-aat-juror-openness":K2==="openness",children:fn9(K2)', patched)
        self.assertIn(b'"data-aat-juror-openness":K3==="openness",children:fn9(K3)', patched)
        game._parse(patched, 'fixture')

    def test_character_accessibility_patch_requires_both_verified_buttons(self):
        center = b'e.jsx("button",{type:"button",onClick:()=>N(r),"aria-label":`${a}, ${C(r)}`,className:"avatar"})'
        tone = b'e.jsx("button",{type:"button",title:s.label,"aria-label":`${a}, ${s.label}`,"aria-pressed":P,"data-testid":`character-tone-${e}-${s.id}`})'
        source = center + b',' + tone
        path = 'release/build/assets/CharacterSelect-a.js'
        self.assertIn(b'"data-aat-character-label":true', sm.patch(source, path))
        self.assertEqual(sm.patch(center, path), center)
        self.assertEqual(sm.patch(source, 'release/build/assets/Other-a.js'), source)
        self.assertEqual(sm.patch(source + source, path), source + source)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_character_accessibility_only_known_parts_and_buttons(self):
        script = "const localization={}; const exact=new Map([['Masculine','BODY A'],['Feminine','BODY B'],['Tan','TONE']]);" + sm.RENDERER + '''
const assert=require('node:assert/strict');
const center={'data-aat-character-label':true};
assert.equal(characterAccessibility('button',center,'aria-label','Masculine, Tan'),'BODY A, TONE');
assert.equal(characterAccessibility('button',{'data-testid':'character-tone-feminine-tan'},'aria-label','Feminine, Tan'),'BODY B, TONE');
assert.equal(characterAccessibility('button',center,'aria-label','Masculine, Unknown'),undefined);
assert.equal(characterAccessibility('button',center,'aria-label','Masculine, Tan, other'),undefined);
assert.equal(characterAccessibility('button',{},'aria-label','Masculine, Tan'),undefined);
assert.equal(characterAccessibility('div',center,'aria-label','Masculine, Tan'),undefined);
assert.equal(characterAccessibility('button',center,'title','Masculine, Tan'),undefined);
'''
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)

    def candidate(self, source, key, path):
        return game._Candidate(source, 'test', key, (), 2, 1, group=(path, 'ui', 1), position=(1, 2))

    def test_split_sites_and_missing_evidence(self):
        specs = [('Trust', 'renderer/CaseWorkspaceView/span/children', 'renderer/PracticeDashboard/game data trust/label', sm.TRUST_KEY),
                 ('Probation', 'renderer/PracticeDashboard/span/children', 'renderer/PracticeDashboard/span/children', sm.PROBATION_KEY)]
        for source, old, new, expected in specs:
            with self.subTest(source=source):
                a = self.candidate(source, old, 'release/build/assets/CaseWorkspaceView-x.js')
                b = self.candidate(source, new, 'release/build/assets/PracticeDashboard-x.js')
                entry = a.entry(); selected = {entry['id']: a}
                self.assertEqual([x.key for x in sm.split([entry], selected, {b.group: [b]})], [expected])
                self.assertEqual(sm.split([entry], selected, {}), [])
                self.assertEqual(sm.split([entry], selected, {b.group: [b, b]}), [])

    def test_patch_requires_proven_adjacent_label(self):
        source = b'e.jsx("span",{children:"Probation"}),e.jsxs("span",{className:"text-amber-300","aria-label":"Probation: Active",children:"Active"})'
        name = 'release/build/assets/PracticeDashboard-a.js'
        marked = sm.patch(source, name)
        self.assertIn(b'"data-aat-bar-probation":true,children:"Probation"', marked)
        self.assertEqual(sm.patch(source, 'release/build/assets/TrialView-a.js'), source)
        self.assertEqual(sm.patch(source.replace(b'Probation: Active', b'Probation: Other'), name), source.replace(b'Probation: Active', b'Probation: Other'))
        self.assertEqual(sm.patch(source + source, name), source + source)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_display_scoped_and_preserve_icon(self):
        payload = [['renderer/PracticeDashboard/trust account', 'TRUST ACCOUNT'], ['renderer/PracticeDashboard/bar probation', 'BAR PROBATION']]
        script = 'const localization={scopedMeanings:' + json.dumps(payload) + '};' + sm.RENDERER + '''
const assert=require('assert');
const icon={type:'icon'};
assert.deepEqual(scopedMeaning(undefined,{'data-testid':'financial-tab-trust',children:[icon,'Trust']}),[icon,'TRUST ACCOUNT']);
assert.equal(scopedMeaning(undefined,{'data-testid':'financial-tab-other',children:[icon,'Trust']}),undefined);
assert.equal(scopedMeaning(undefined,{'data-testid':'financial-tab-trust',children:[icon,'Other']}),undefined);
assert.equal(scopedMeaning('span',{'data-aat-bar-probation':true,children:'Probation'}),'BAR PROBATION');
assert.equal(scopedMeaning('span',{children:'Probation'}),undefined);
assert.equal(scopedMeaning('p',{'data-aat-bar-probation':true,children:'Probation'}),undefined);
'''
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'test.cjs';path.write_text(script,encoding='utf-8');subprocess.run(['node',str(path)],check=True)


class VersionLabelTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_duplicate_outer_only_in_verified_version_slot(self):
        script = 'const localization={};' + sm.RENDERER + """
const assert=require('node:assert/strict');
let outer='版本 ', inner='构建版本 0.7.3';
function localize(s){return s==='Version '?outer:s}
function template(s){return inner}
const props={className:'mt-6 text-xs text-cyan-100/60 text-center font-mono tracking-tight',children:['Version ','Build 0.7.3']};
assert.equal(scopedMeaning('div',props),'构建版本 0.7.3');
assert.equal(scopedMeaning('span',props),undefined);
assert.equal(scopedMeaning('div',{...props,className:'other'}),undefined);
assert.equal(scopedMeaning('div',{...props,children:['Version ','Build custom']}),undefined);
inner='Build 0.7.3';assert.equal(scopedMeaning('div',props),undefined);
inner='构建号 0.7.3';assert.equal(scopedMeaning('div',props),undefined);
inner='构建版本 0.8.0';assert.equal(scopedMeaning('div',props),undefined);
outer='Version ';inner='构建版本 0.7.3';assert.equal(scopedMeaning('div',props),undefined);
"""
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)
