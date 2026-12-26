import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, scoped_meaning as sm

class ScopedAdditionalTests(unittest.TestCase):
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
