import subprocess
import tempfile
import unittest
from pathlib import Path
import career_enum_display
import game


class CareerEnumDisplayTests(unittest.TestCase):
    def test_patches_only_proven_controls(self):
        data = b'''const x={name:c.name,"data-testid":`witness-interview-status-${c.id}`,children:[c.role?`${String(c.role).replace(/_/g," ")}. `:"",k]};'''
        patched = career_enum_display.patch(data, 'CaseWorkspaceView-abcdefgh.js')
        self.assertIn(b'__aatWitnessRole(c.role),k', patched)
        self.assertIn(b'name:c.name', patched)
        self.assertEqual(career_enum_display.patch(data, 'Other-abcdefgh.js'), data)
        chain = b'''const x={children:["CHAIN: ",h?.toUpperCase()]};'''
        self.assertIn(b'__aatCareerChain(h)', career_enum_display.patch(chain, 'ExhibitArtView-abcdefgh.js'))

    def test_unique_role_and_chain_with_ambiguous_fallback(self):
        translations = [(game._Candidate('Witness','test','test',(),2,1),'证人'),
                        (game._Candidate('broken','test','test',(),2,1),'损坏'),
                        (game._Candidate('questionable','test','test',(),2,1),'存疑'),
                        (game._Candidate('QUESTIONABLE','test','test',(),2,1),'有疑点')]
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder); (p/'package.json').write_text('{"type":"module"}',encoding='utf8')
            (p/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};',encoding='utf8')
            (p/'facade.js').write_bytes(game._localization('./vendor.js',translations))
            (p/'check.js').write_text('''import {careerWitnessRole as role,careerChain as chain} from './facade.js';
              if (role('witness')!=='证人。 ' || role('unknown_role')!=='unknown role. ' || chain('broken')!=='损坏' || chain('questionable')!=='有疑点' || chain('intact')!=='INTACT') process.exit(1);''',encoding='utf8')
            subprocess.run(['node',str(p/'check.js')],check=True)


if __name__ == '__main__': unittest.main()
