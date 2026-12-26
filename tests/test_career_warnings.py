import unittest
import tempfile
import subprocess
from pathlib import Path
import game
import career_warnings as cw

class CareerWarningsTests(unittest.TestCase):
    def collect(self, script, ui=True):
        state={}
        if ui:
            data=b'const x={warnings:t.warnings};const y={dataTutorialId:"burnout-meter",children:m.stage};m.warnings.map(x=>e.jsx("div",{children:x}));'
            cw.collect('PracticeDashboard',game._parse(data,'ui').root_node,data,game._walk,game._name,game._literal,state)
        data=script.encode();cw.collect('Main game',game._parse(data,'index').root_node,data,game._walk,game._name,game._literal,state)
        dest={};cw.finish(state,game._record,dest);return {item.source for item in dest.values()}

    def test_only_verified_array_and_render_path(self):
        src='''function warnings(e,t,n,i){const a=[];return e!=="STABLE"&&a.push(`Burnout stage now ${e}. Immediate attention required.`),t.acuteStress&&a.push("Deadline warning."),t.secondaryTrauma&&a.push("Trauma warning."),t.substanceRisk&&n.temptations&&a.push("Temptation warning."),n.wellnessCapacityHours<1&&a.push("Wellness warning."),other.push("Hidden warning."),a.slice(0,4)}function f(){let w=warnings(x,y,z,q);return {warnings:w.slice()}}'''
        got=self.collect(src)
        self.assertIn('Wellness warning.',got)
        self.assertIn('Burnout stage now {0}. Immediate attention required.',got)
        self.assertNotIn('Hidden warning.',got)
        self.assertEqual(self.collect(src,False),set())
        self.assertEqual(self.collect(src.replace('a.slice(0,4)','other.slice(0,4)')),set())

    def test_two_stage_displays_and_warning_use_scoped_values(self):
        source=b'e.jsxs(re,{dataTutorialId:"burnout-meter",actions:e.jsx("span",{children:m.stage})});e.jsxs(re,{dataTutorialId:"burnout-meter",actions:e.jsx("span",{children:s.stage})});e.jsx("span",{children:q.stage})'
        patched=cw.patch(source,'PracticeDashboard-abcdefgh.js')
        self.assertIn(b'__aatBurnoutStage(m.stage)',patched)
        self.assertIn(b'__aatBurnoutStage(s.stage)',patched)
        self.assertIn(b'children:q.stage',patched)
        warning='Burnout stage now {0}. Immediate attention required.'
        rows=[(game._Candidate('CRITICAL','test',cw.STAGE_KEY,(),2,1),'严重'),(game._Candidate(warning,'test',cw.KEY,('{0}',),2,1),'倦怠阶段{0}，需要立即处理。')]
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'package.json').write_text('{"type":"module"}');(p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js',rows))
            (p/'check.js').write_text("""import assert from 'node:assert/strict';import {careerBurnoutStage,localize} from './f.js';
assert.equal(careerBurnoutStage('CRITICAL'),'严重');
assert.equal(localize('Burnout stage now CRITICAL. Immediate attention required.'),'倦怠阶段严重，需要立即处理。');
assert.equal(localize('CRITICAL'),'CRITICAL');
assert.equal(careerBurnoutStage('UNKNOWN'),'UNKNOWN');
""",encoding='utf8');subprocess.run(['node',str(p/'check.js')],check=True)
