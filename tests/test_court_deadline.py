import shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, court_deadline

DATA=b'''const append=(date,label)=>{const badge={label:label||"Deadline",dueDate:date,daysRemaining:days};};
append(date,`Next court date (${event.title})`);
const Badge=()=>j.jsx("p",{children:typeof value.daysRemaining==="number"?value.daysRemaining<0?`${value.label} overdue`:`${value.label} ${value.daysRemaining}d (${value.dueDate})`:`${value.label} ${value.dueDate}`});'''

class CourtDeadlineTests(unittest.TestCase):
    def candidates(self):
        rows={};court_deadline.collect('CaseWorkspaceView',game._parse(DATA,'fixture').root_node,DATA,game._walk,game._name,game._literal,game._record,rows);return list(rows.values())
    def test_verified_structure(self):
        values={x.source for x in self.candidates()}
        self.assertEqual(values,{'Next court date ({0}) overdue','Next court date ({0}) {1}d ({2})','Next court date ({0}) {1}'})
        other={};court_deadline.collect('Other',game._parse(DATA,'fixture').root_node,DATA,game._walk,game._name,game._literal,game._record,other);self.assertFalse(other)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_render_dates_and_unknown_fields(self):
        entries=[]
        translations={'Next court date ({0}) overdue':'下次开庭（{0}）已逾期','Next court date ({0}) {1}d ({2})':'下次开庭（{0}）{1}天（{2}）','Next court date ({0}) {1}':'下次开庭（{0}）{1}'}
        for c in self.candidates():entries.append((c,translations[c.source]))
        entries.append((game._Candidate('Change of Plea','test','existing',(),2,1),'变更答辩'))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',entries))
            (root/'test.mjs').write_text('''import assert from 'node:assert/strict';import {j} from './facade.js';
const show=s=>j.jsx('p',{children:s}).props.children;
assert.equal(show('Next court date (Change of Plea) 4d (2026-12-31)'),'下次开庭（变更答辩）4天（2026-12-31）');
assert.equal(show('Next court date (Change of Plea) overdue'),'下次开庭（变更答辩）已逾期');
assert.equal(show('Next court date (Change of Plea) 2026-12-31'),'下次开庭（变更答辩）2026-12-31');
assert.equal(show('Next court date (Unknown hearing) 4d (bad-date)'),'Next court date (Unknown hearing) 4d (bad-date)');
''',encoding='utf8');subprocess.run(['node',str(root/'test.mjs')],check=True)
