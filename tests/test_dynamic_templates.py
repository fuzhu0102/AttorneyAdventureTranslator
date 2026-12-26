import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import game
import venue_intro
import argument_templates
import dynamic_sources

SCRIPT = '''const venue=x=>/federal/.test(x)?{party:"the United States",short:"The government",office:"the federal office"}:{party:"the State",short:"The State",office:"the state office"};
const intro=(name,charges,court)=>{const count=charges.length===1?"one count":`${charges.length} counts`,side=venue(court);return `Panel: ${side.party} against ${name}, on ${count}. ${side.short} by ${side.office}; ${side.short.toLowerCase()} carries burden.`};
const x={text:`The State offered “${item.title}”${element?` to prove ${element.label.toLowerCase()}`:""}.`,restsOnEvidenceIds:[item.id],elementIds:[element.id]};
const y={stage:"TRIAL",text:`Move to strike — ${ground.label.toLowerCase()}.`};
const opening={text:`You will see “${item.title},” and it will show you exactly what happened.`,evidenceId:item.id,elementIds:[]};
function rebuttal(elements, exhibits) { const find=id=>elements.find(e=>e.id===id)?.label.toLowerCase(); const v={elementIds:[1]}.elementIds[0],x=v?find(v):void 0,j=exhibits[0]; return {text:`Counsel says the State never proved ${x}. “${j.title}” proves it. Look at it again.`,restsOnEvidenceIds:[j.id],elementIds:[v]}; }
const unrelated={text:`Other ${person.toLowerCase()}.`,restsOnEvidenceIds:[],elementIds:[]};'''.encode()

class DynamicTemplatesTests(unittest.TestCase):
    def candidates(self):
        root=game._parse(SCRIPT,'fixture').root_node
        rows={}
        for module in (venue_intro, argument_templates):
            module.collect('VersusApp',root,SCRIPT,game._walk,game._name,game._literal,game._decode_segment,game._record,rows)
        return list(rows.values())

    def test_extracts_linked_venues_and_nested_branches(self):
        rows=self.candidates()
        intro=[c for c in rows if c.key.endswith('court introduction')]
        self.assertEqual(len(intro),4)
        self.assertFalse(any('the United States' in c.source and 'the state office' in c.source for c in intro))
        self.assertTrue(any(c.variable_types == ('title','label') for c in rows))
        self.assertTrue(any(c.variable_types == ('objection',) for c in rows))
        self.assertTrue(any(c.source.startswith('Counsel says the State never proved') and c.variable_types == ('label','title') for c in rows))
        self.assertTrue(any(c.source.startswith('Other ') and c.variable_types == ('opaque',) for c in rows))

    def test_domain_collection_excludes_unrelated_labels(self):
        data=b'''const a={ground:"HEARSAY",label:"Hearsay",authority:"ER 801",blurb:"text",target:"answer"};
const b={id:"ev",title:"Video",description:"Found",source:"police",quality:1,disclosedByProsecution:true};
const other={label:"Private Name"};'''
        root=game._parse(data,'fixture').root_node; domains={}
        dynamic_sources.collect('VersusApp',root,data,game._walk,game._name,game._literal,domains)
        self.assertEqual(domains, {'objection': {'Hearsay'}, 'title': {'Video'}})
        element=b'const a={label:"Wrongful taking",statement:"That it happened.",keywords:[]};'
        dynamic_sources.collect('elements',game._parse(element,'fixture').root_node,element,game._walk,game._name,game._literal,domains)
        self.assertEqual(domains['label'], {'Wrongful taking'})

    @unittest.skipUnless(shutil.which('node'),'Node.js required')
    def test_priority_and_both_display_paths(self):
        rows=self.candidates()
        intro=next(c for c in rows if 'United States' in c.source and '{1} counts' in c.source)
        argument=next(c for c in rows if c.variable_types == ('title','label'))
        opening=next(c for c in rows if c.source.startswith('You will see'))
        rebuttal=next(c for c in rows if c.source.startswith('Counsel says the State never proved'))
        strike=next(c for c in rows if c.source.startswith('Move to strike'))
        item=lambda s,k:game._Candidate(s,'test',k,(),2,1)
        generic=game._Candidate('Panel: {0} against {1}, on {2}. {3} by {4}; {5} carries burden.','test','prior',tuple('{%d}'%i for i in range(6)),2,1)
        translated=[(intro,'案件 {0}，{1} 项。'),(argument,'证据 {0} 证明 {1}。'),(opening,'将看到 {0}。'),(rebuttal,'未证明 {0}；{1} 证明。'),(strike,'请求删除：{0}。'),(generic,'错误 {0}'),
          (item('Video','renderer/Other/game data/title'),'录像'),(item('Hearsay','renderer/ExhibitArtView/game data/heading'),'传闻'),(item('Leading','renderer/TrialView/span/children'),'诱导'),(item('Wrongful taking','renderer/Other/game data/label'),'不法取走')]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',translated,dynamic_candidates=rows, dynamic_sources={'title': {'Video'}, 'label': {'Wrongful taking'}, 'objection': {'Hearsay','Leading'}}))
            (root/'test.mjs').write_text('''import assert from 'node:assert/strict'; import {j,localize} from './facade.js';
const court='Panel: the United States against Ana Santos, on 3 counts. The government by the federal office; the government carries burden.';
const text='The State offered “Video” to prove wrongful taking.';
assert.equal(localize(court),'案件 Ana Santos，3 项。');
assert.equal(j.jsx('span',{children:court}).props.children,'案件 Ana Santos，3 项。');
assert.equal(j.jsx('div',{children:text}).props.children,'证据 录像 证明 不法取走。');
assert.equal(j.jsx('span',{children:text}).props.children,'证据 录像 证明 不法取走。');
assert.equal(localize('You will see “Video,” and it will show you exactly what happened.'),'将看到 录像。');
assert.equal(localize('Counsel says the State never proved wrongful taking. “Video” proves it. Look at it again.'),'未证明 不法取走；录像 证明。');
assert.equal(localize('Move to strike — hearsay.'),'请求删除：传闻。');
assert.equal(localize('Move to strike — leading.'),'请求删除：诱导。');
assert.equal(localize('Move to strike — unknown.'),'请求删除：unknown。');
const unknown='The State offered “Unknown” to prove unknown.'; assert.equal(localize(unknown),'证据 Unknown 证明 unknown。');
const untrans='Panel: the State against Ana Santos, on 2 counts. The State by the state office; the state carries burden.'; assert.equal(localize(untrans),untrans);
''',encoding='utf8')
            subprocess.run(['node',str(root/'test.mjs')],check=True)
