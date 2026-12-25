import unittest
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
import career_terms
import game

class CareerTermsTests(unittest.TestCase):
    def parse(self,text):
        data=text.encode();root=game._parse(data,'career.js').root_node
        return career_terms.collect(root,data,game._walk,game._name,game._literal)

    def test_skill_keys_derive_exact_runtime_case(self):
        result=self.parse('const x={skills:{legalKnowledge:10,trialAdvocacy:10,negotiation:10,investigation:10,clientRelations:10,timeManagement:10}};')
        self.assertEqual(result['skills'],{'legal Knowledge','trial Advocacy','negotiation','investigation','client Relations','time Management'})
        self.assertNotIn('legalKnowledge',result['skills'])

    def test_title_map_requires_full_identifying_keys(self):
        result=self.parse('const t={law_student:"Law Student",junior_public_defender:"Public Defender",senior_public_defender:"Senior Public Defender",private_associate:"Private Associate",firm_partner:"Firm Partner",junior_prosecutor:"Deputy Prosecutor",senior_prosecutor:"Senior Deputy Prosecutor",da_supervisor:"Deputy Chief Prosecutor"};')
        self.assertIn('Deputy Prosecutor',result['titles'])
        self.assertIn('junior prosecutor',result['titles'])
        self.assertEqual(len(result['titles']),16)
        self.assertEqual(self.parse('const t={junior_prosecutor:"Unrelated"};')['titles'],set())

    def test_runtime_label_and_accessibility_value(self):
        term=game._Candidate('legal Knowledge','career','career',(),2,1)
        sentence=game._Candidate('{0} skill level {1} of 100','career','aria',('{0}','{1}'),2,1)
        with TemporaryDirectory() as temp:
            path=Path(temp)
            (path/'package.json').write_text('{"type":"module"}',encoding='utf8')
            (path/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};',encoding='utf8')
            (path/'facade.js').write_bytes(game._localization('./vendor.js',[(term,'SKILL'),(sentence,'{0}: {1}/100')]))
            (path/'check.js').write_text('import {localize} from "./facade.js";if(localize("legal Knowledge")!=="SKILL"||localize("legal Knowledge skill level 10 of 100")!=="SKILL: 10/100")process.exit(1);',encoding='utf8')
            subprocess.run(['node',str(path/'check.js')],check=True)

    def test_dynamic_values_do_not_produce_names(self):
        result=self.parse('const x={skills:{legalKnowledge:player.name,trialAdvocacy:10,negotiation:10,investigation:10,clientRelations:10,timeManagement:10}};')
        self.assertEqual(result['skills'],set())
