import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import game
import static_visible_extra


class StaticVisibleExtraTests(unittest.TestCase):
    def extract(self, screen, source):
        data=source.encode('utf-8')
        return [(field,game._literal(node,data)) for field,node in static_visible_extra.candidates(screen,game._parse(data,'fixture').root_node,data,game._walk,game._name,game._literal)]

    def test_verified_fields_and_exclusion(self):
        source='''const a={why:"The court excluded this evidence.",className:"flex font-bold text-red-400"};
const unrelated={why:"a completely different internal setting"};'''
        self.assertEqual([x[0] for x in self.extract('CaseWorkspaceView',source)],['why','why'])
        self.assertEqual(self.extract('Other',source),[])
        self.assertEqual(self.extract('CaseWorkspaceView','const x={className:"long fake style remains internal"};'),[])

    def test_existing_ruling_precedes_new_ruling_even_when_later_in_source(self):
        source = 'const earlier="Overruled. A sufficiently long court ruling."; const old={ruling:"Overruled. A sufficiently long court ruling."};'
        matching = [(field, value[0]) for field, value in self.extract('VersusApp', source)
                    if value[0] == 'Overruled. A sufficiently long court ruling.']
        self.assertEqual(matching[0][0], 'ruling')
        self.assertTrue(any(field == 'objection ruling' for field, _ in matching))

    def test_contact_dictionary_and_court_are_structurally_guarded(self):
        contact='const x={judge:"No contact with judge (RPC 3.5(b)).",defendant:"Talk through counsel (RPC 4.2)."};'
        self.assertEqual({x[0] for x in self.extract('PracticeDashboard',contact)},{'judge','defendant'})
        self.assertFalse(self.extract('PracticeDashboard','const x={judge:"internal judge setting",defendant:"internal defendant setting"};'))
        glossary='const g=[{term:"Chain of Custody",definition:"Definition",category:"Evidence"}];'
        self.assertEqual(self.extract('Main game',glossary)[0][1][0],'Chain of Custody')
        self.assertFalse(self.extract('Main game','const g={term:"internal field",id:"test"};'))
        court='const j={id:"j",name:"X",courtroom:"District 1",tier:"district",personality:"x"};'
        self.assertEqual(self.extract('Main game',court)[0][1][0],'District 1')
        specialties='const x={forensic_pathology:"forensic pathology",ballistics:"ballistics",dna_analysis:"DNA analysis",digital_forensics:"digital forensics",forensic_psychology:"forensic psychology",accident_reconstruction:"accident reconstruction",handwriting_analysis:"handwriting analysis"};'
        self.assertEqual(len(self.extract('Main game',specialties)),7)
        self.assertFalse(self.extract('Main game','const x={digital_forensics:"internal_value"};'))

    @unittest.skipUnless(shutil.which('node'),'Node.js required')
    def test_visible_tooltip_and_nested_court_text_render(self):
        def candidate(src,expanded=()):return game._Candidate(src,'ctx','key',expanded,2,1)
        pairs=[(candidate('The court excluded this evidence.'),'法庭已排除这项证据。'),
               (candidate('District Court, {0}',('{0}',)),'地方法院，{0}'),
               (candidate('District 1'),'第一法庭')]
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'package.json').write_text('{"type":"module"}',encoding='utf8')
            (p/'vendor.js').write_text('export const j={jsx(type,props){return {type,props}},jsxs(type,props){return {type,props}}};',encoding='utf8')
            (p/'facade.js').write_bytes(game._localization('./vendor.js',pairs,target='zh-CN'))
            (p/'check.mjs').write_text('''import assert from 'node:assert/strict';import {j} from './facade.js';
assert.equal(j.jsx('span',{title:'The court excluded this evidence.'}).props.title,'法庭已排除这项证据。');
assert.equal(j.jsx('p',{children:'District Court, District 1'}).props.children,'地方法院，第一法庭');
''',encoding='utf8')
            subprocess.run(['node',str(p/'check.mjs')],check=True)

if __name__=='__main__':unittest.main()
