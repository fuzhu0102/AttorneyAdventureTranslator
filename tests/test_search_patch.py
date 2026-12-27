import json
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

import search_patch


class SearchPatchTests(unittest.TestCase):
    def test_evidence_bilingual_and_original_state(self):
        source = b'''const marker="evidence-catalog-search";
export function filter(S,a){return !a||S.title.toLowerCase().includes(a.toLowerCase())||S.description.toLowerCase().includes(a.toLowerCase())}'''
        self.run_node(source, 'CaseWorkspaceView-12345678.js', '''
const evidence={title:"Video recording",description:"Found at scene"};
console.log(JSON.stringify([filter(evidence,"video"),filter(evidence,"录像"),filter(evidence,"missing"),evidence.title]));''', [True, True, False, 'Video recording'])

    def test_contact_and_legal_term_ranking(self):
        source = b'''const marker="Search legal terms...";
export function score(d,o){const u=d.term.toLowerCase();return u===o?0:u.startsWith(o)?1:u.includes(o)?2:d.definition.toLowerCase().includes(o)?3:4}'''
        self.run_node(source, 'index-12345678.js', '''
console.log(JSON.stringify([score({term:"Video recording",definition:"Found at scene"},"录像"),score({term:"Video recording",definition:"Found at scene"},"现场"),score({term:"Video recording",definition:"Found at scene"},"video")]));''', [0,3,1])
        source = b'''const marker="contacts-search";export function filter(g,i){return g.name.toLowerCase().includes(i)||g.title.toLowerCase().includes(i)}'''
        self.run_node(source, 'PracticeDashboard-12345678.js', '''console.log(JSON.stringify([filter({name:"Alice",title:"Judge"},"法官"),filter({name:"Alice",title:"Judge"},"alice")]));''', [True,True])

    def test_legal_rules_fields_and_mixed_words(self):
        source = b'''const marker="Search rules, citations, cases";
export function matches(e,t){if(!t)return true;const n=`${e.citation} ${e.title} ${e.washington} ${e.general??""} ${e.inGame??""}`.toLowerCase();return t.toLowerCase().split(/\\s+/).every(i=>n.includes(i))}'''
        self.run_node(source, 'index-12345678.js', '''console.log(JSON.stringify([matches({citation:"ER 404",title:"Video recording",washington:"Found at scene"},"er 录像"),matches({citation:"ER 404",title:"Video recording",washington:"Found at scene"},"er video"),matches({citation:"ER 404",title:"Video recording",washington:"Found at scene"},"absent")]));''', [True,True,False])

    def test_unrecognized_or_ambiguous_is_unchanged(self):
        code=b'const x="evidence-catalog-search"; const s="unchanged";'
        self.assertEqual(search_patch.patch(code, 'CaseWorkspaceView-12345678.js', 'facade.js'), code)
        self.assertEqual(search_patch.patch(code, 'Other-12345678.js', 'facade.js'), code)

    def test_renamed_compressed_identifiers_still_match(self):
        self.run_node(
            b'const marker="evidence-catalog-search";\nexport function filter($S,$a){return !$a||$S.title.toLowerCase().includes($a.toLowerCase())||$S.description.toLowerCase().includes($a.toLowerCase())}',
            'CaseWorkspaceView-12345678.js',
            '''const evidence={title:"Video recording",description:"Found at scene"};
console.log(JSON.stringify([filter(evidence,"video"),filter(evidence,"录像"),filter(evidence,"missing"),evidence.title]));''',
            [True, True, False, 'Video recording'])
        self.run_node(
            b'const marker="contacts-search";export function filter($g,$i){return $g.name.toLowerCase().includes($i)||$g.title.toLowerCase().includes($i)}',
            'PracticeDashboard-12345678.js',
            '''console.log(JSON.stringify([filter({name:"Alice",title:"Judge"},"法官"),filter({name:"Alice",title:"Judge"},"alice")]));''',
            [True, True])
        self.run_node(
            b'const marker="Search legal terms...";\nexport function score($d,$o){const $u=$d.term.toLowerCase();return $u===$o?0:$u.startsWith($o)?1:$u.includes($o)?2:$d.definition.toLowerCase().includes($o)?3:4}',
            'index-12345678.js',
            '''console.log(JSON.stringify([score({term:"Video recording",definition:"Found at scene"},"录像"),score({term:"Video recording",definition:"Found at scene"},"现场"),score({term:"Video recording",definition:"Found at scene"},"video")]));''',
            [0, 3, 1])
        self.run_node(
            b'const marker="Search rules, citations, cases";\nexport function matches($e,$t){if(!$t)return true;const $n=`${$e.citation} ${$e.title} ${$e.washington} ${$e.general??""} ${$e.inGame??""}`.toLowerCase();return $t.toLowerCase().split(/\\s+/).every(i=>$n.includes(i))}',
            'index-12345678.js',
            '''console.log(JSON.stringify([matches({citation:"ER 404",title:"Video recording",washington:"Found at scene"},"er 录像"),matches({citation:"ER 404",title:"Video recording",washington:"Found at scene"},"er video"),matches({citation:"ER 404",title:"Video recording",washington:"Found at scene"},"absent")]));''',
            [True, True, False])

    def run_node(self, source, name, assertions, expected):
        transformed = search_patch.patch(source, name, 'facade.js')
        self.assertNotEqual(source, transformed)
        with TemporaryDirectory() as temp:
            folder=Path(temp)
            (folder/'package.json').write_text('{"type":"module"}',encoding='utf8')
            (folder/'facade.js').write_text('export function searchLocalize(s){return ({"Video recording":"录像","Found at scene":"现场发现","Judge":"法官"})[s]??s}',encoding='utf8')
            (folder/'case.js').write_bytes(transformed)
            (folder/'run.js').write_text('import * as m from "./case.js";const {filter,score,matches}=m;'+assertions,encoding='utf8')
            result=subprocess.run(['node',str(folder/'run.js')],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(result.stdout),expected)
