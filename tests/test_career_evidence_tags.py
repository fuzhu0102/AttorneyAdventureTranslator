import unittest, tempfile, shutil, subprocess
from pathlib import Path
import game,career_evidence_tags as tags

class EvidenceTagTests(unittest.TestCase):
    def test_evidence_type_site_and_sources(self):
        source=b'''const x=[{id:"a",type:"DIGITAL",tags:["video"],description:"x"},{id:"b",type:"TESTIMONY",tags:["witness"],description:"y"},{id:"bad",type:"SECRET",tags:[]}];'''
        root=game._parse(source,'x.js').root_node
        self.assertEqual(tags.type_candidates('Main game',root,source,game._walk,game._name,game._literal), {'Digital','Testimony','Misc'})
        self.assertEqual(tags.candidates('Main game',root,source,game._walk,game._name,game._literal), {'video','witness'})
        site=br'''Es=t=>t.replace(/_/g," ").toLowerCase().replace(/\b\w/g,s=>s.toUpperCase()),to=t=>t.type?String(t.type).toUpperCase():t.tags?.length?String(t.tags[0]).toUpperCase():"MISC";f.map(m=>e.jsx("option",{value:m,children:Es(m)},m));e.jsx("span",{className:"evidence-card__type",children:Es(m.type)})'''
        self.assertTrue(tags.type_display_site('CaseWorkspaceView',site))
        patched=tags.patch(site,'release/build/assets/CaseWorkspaceView-Abcd1234.js')
        self.assertIn(b'children:__aatEvidenceType(Es(m.type))',patched)
        self.assertIn(b'value:m,children:__aatEvidenceType(Es(m))',patched)
        self.assertEqual(tags.patch(site.replace(b'MISC',b'OTHER'),'release/build/assets/CaseWorkspaceView-Abcd1234.js'),site.replace(b'MISC',b'OTHER'))

    def test_brady_patch_is_bound_to_panel_and_button_labels(self):
        table = b','.join(b'{value:"' + k.encode() + b'",label:"' + v.encode() + b'"}' for k,v in tags.BRADY_LABELS.items())
        site = b'''"brady-ledger-panel";p?.type&&e.jsx("div",{className:"text-xs uppercase tracking-wider text-slate-500 mt-0.5",children:p.type})]}),e.jsx("div",{className:`text-xs font-bold uppercase tracking-wide ${tl(o.category)}`,children:o.category})'''
        data=table+site
        out=tags.patch(data,'release/build/assets/CaseWorkspaceView-Abcd1234.js')
        self.assertIn(b'children:__aatBradyType(p.type)',out)
        self.assertIn(b'children:__aatBradyCategory(o.category)',out)
        self.assertEqual(tags.patch(data.replace(b'brady-ledger-panel',b'other'), 'release/build/assets/CaseWorkspaceView-Abcd1234.js'),data.replace(b'brady-ledger-panel',b'other'))
        self.assertEqual(tags.patch(data+site,'release/build/assets/CaseWorkspaceView-Abcd1234.js'),data+site)
        self.assertEqual(tags.patch(data,'release/build/assets/Other-Abcd1234.js'),data)

    def test_brady_patch_with_renamed_compressed_identifiers(self):
        table = b','.join(b'{value:"' + k.encode() + b'",label:"' + v.encode() + b'"}' for k,v in tags.BRADY_LABELS.items())
        source = (b'const labels=[' + table + b'];const panel="brady-ledger-panel";'
                  b'function view(itemQ,catQ){return itemQ?.type&&e.jsx("div",{className:"text-xs uppercase tracking-wider text-slate-500 mt-0.5",children:itemQ.type}),'
                  b'e.jsx("div",{className:`text-xs font-bold uppercase tracking-wide ${tl(catQ.category)}`,children:catQ.category})}')
        out = tags.patch(source, 'release/build/assets/CaseWorkspaceView-Abcd1234.js')
        self.assertIn(b'children:__aatBradyType(itemQ.type)', out)
        self.assertIn(b'children:__aatBradyCategory(catQ.category)', out)
        game._parse(out, 'fixture')

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_brady_values_use_evidence_and_button_translations_only(self):
        witness=game._Candidate('witness','Career • evidence tag display',tags.KEY,(),2,1)
        financial=game._Candidate('financial','Career • evidence tag display',tags.KEY,(),2,1)
        label=game._Candidate('Impeachment (Giglio)','button','renderer/CaseWorkspaceView/game data/label',(),2,1)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js',[(witness,'证人'),(financial,'财务'),(label,'弹劾证人')],dynamic_sources={'evidence_type':{'Witness','Financial'}}))
            (p/'t.mjs').write_text('''import assert from 'node:assert/strict'; import {bradyType,bradyCategory,localize} from './f.js';
assert.equal(bradyType('WITNESS'),'证人'); assert.equal(bradyType('witness'),'证人'); assert.equal(bradyType('FINANCIAL'),'财务'); assert.equal(bradyType('financial'),'财务'); assert.equal(bradyType('UNKNOWN'),'UNKNOWN');
assert.equal(bradyCategory('impeachment'),'弹劾证人'); assert.equal(bradyCategory('other'),'other');
assert.equal(localize('impeachment'),'impeachment');''',encoding='utf8')
            subprocess.run(['node',str(p/'t.mjs')],check=True)

    def test_extraction_follows_generator_and_verified_table(self):
        text='''const pool={A:[{tags:["digital","video"],options:["clip"]}],B:[{tags:["false_tag"]}]};
        function build(e,n,sink){const a=[["weapon","scene"]],extra={x:[["witness","statement"]]},s=a.concat(extra[e]??[]);s.push(["crypto","ledger"]);const r=pool[e];for(let i=0;i<2;i++){const v=r?.filter(x=>x.options.some(y=>y));const y=v?v[0]:null,g=y?y.tags:s[0];sink.push({id:1,description:"x",tags:g,quality:1,discovered:true,hidden:false,source:"police"})}}'''
        data=text.encode();root=game._parse(data,'x.js').root_node
        found=tags.candidates('Main game',root,data,game._walk,game._name,game._literal)
        self.assertEqual(found,{'weapon','scene','witness','statement','crypto','ledger','digital','video'})
        self.assertFalse(tags.candidates('Other',root,data,game._walk,game._name,game._literal))

    def test_case_keyed_templates_must_feed_evidence_generator(self):
        text = '''const evidence={dui:{core:[{tags:["witness","statement"],title:"DUI arrest report",describe:(e,t)=>"text"}],extra:[{tags:["digital","video"],title:"Dashcam",describe:()=>"text"},{tags:["secret"],title:"not evidence"}]}};
        const other={dui:{core:[{tags:["private"],title:"x",describe:()=>"x"}],extra:[]}};
        const build=(e,t)=>{const{core:n,extra:i}=evidence[pick(e)];return[...n,...select(t,i)].map(s=>({id:key(),title:s.title,description:s.describe(e,t),tags:[...s.tags],quality:1,source:"police",discovered:true,hidden:false}))};'''
        def extract(source):
            data=source.encode(); root=game._parse(data,'case.js').root_node
            return tags.candidates('Main game',root,data,game._walk,game._name,game._literal)
        self.assertEqual(extract(text), {'witness','statement','digital','video'})
        self.assertEqual(extract(text.replace('tags:[...s.tags]','tags:[...other.tags]')), set())
        self.assertEqual(extract(text.replace('source:"police"','source:"private"')), set())
        renamed=text.replace('{core:n,extra:i}','{core:n$,extra:i$}').replace('...n,','...n$,').replace('select(t,i)','select(t,i$)')
        self.assertEqual(extract(renamed), {'witness','statement','digital','video'})

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_statement_reuses_unique_existing_translation_only_in_tag(self):
        statement = game._Candidate('Statement','existing','old/key',(),2,1)
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder); (p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js',[(statement,'陈述')],dynamic_sources={'evidence_tag':{'statement'}}))
            (p/'test.mjs').write_text('''import assert from 'node:assert/strict'; import {evidenceTag,localize} from './f.js'; assert.equal(evidenceTag('statement'),'陈述'); assert.equal(localize('statement'),'statement');''',encoding='utf8')
            subprocess.run(['node',str(p/'test.mjs')],check=True)

    def test_patch_only_verified_exhibit_site(self):
        data=b'''u.tags?.map(w=>e.jsx("span",{className:"uppercase",children:w},w))'''
        self.assertTrue(tags.display_site('ExhibitArtView',data))
        out=tags.patch(data,'release/build/assets/ExhibitArtView-Abcd1234.js')
        self.assertIn(b'children:__aatEvidenceTag(w)',out)
        self.assertEqual(tags.patch(data,'release/build/assets/Other-Abcd1234.js'),data)
        self.assertEqual(tags.patch(data+data,'release/build/assets/ExhibitArtView-Abcd1234.js'),data+data)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_new_tags_only_translate_in_verified_wrapper(self):
        item=game._Candidate('digital','Career • evidence tag display',tags.KEY,(),2,1)
        underscored=game._Candidate('witness_statement','Career • evidence tag display',tags.KEY,(),2,1)
        document=game._Candidate('Document','Career • evidence type display',tags.TYPE_KEY,(),2,1)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (p/'f.js').write_bytes(game._localization('./v.js',[(item,'数字'),(underscored,'证人陈述'),(document,'文件')],dynamic_sources={'evidence_tag':{'digital'},'evidence_type':{'Digital','Witness Statement','Document'}}))
            (p/'t.mjs').write_text('''import assert from 'node:assert/strict';import {evidenceTag,evidenceType,localize} from './f.js';
assert.equal(evidenceTag('digital'),'数字');assert.equal(evidenceTag('digital-other'),'digital-other');assert.equal(evidenceType('Digital'),'数字');assert.equal(evidenceType('Witness Statement'),'证人陈述');assert.equal(evidenceType('Document'),'文件');assert.equal(evidenceType('Unknown'),'Unknown');assert.equal(localize('digital'),'digital');assert.equal(localize('Document'),'Document');''',encoding='utf8')
            subprocess.run(['node',str(p/'t.mjs')],check=True)
