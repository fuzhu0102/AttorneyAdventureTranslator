import shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, court_deadline

DATA=b'''const Component=()=>{const value=F.useMemo(()=>{let result=null;const append=(date,label)=>{const converted=convert(date),days=calculate(converted);result={daysRemaining:days,label:label||"Deadline",dueDate:converted};};append(event.date,`Next court date (${event.title})`);return result},[]);return j.jsx("p",{children:typeof value.daysRemaining==="number"?value.daysRemaining<0?`${value.label} overdue`:`${value.label} ${value.daysRemaining}d (${value.dueDate})`:`${value.label} ${value.dueDate}`})};'''

class CourtDeadlineTests(unittest.TestCase):
    def candidates(self):
        rows={};court_deadline.collect('CaseWorkspaceView',game._parse(DATA,'fixture').root_node,DATA,game._walk,game._name,game._literal,game._record,rows);return list(rows.values())
    def test_variable_text_and_unsupported_shapes(self):
        changed=DATA.replace(b'Next court date (',b'Upcoming hearing [').replace(b'${event.title})',b'${event.title}]').replace(b' overdue',b' expired')
        rows={};court_deadline.collect('CaseWorkspaceView',game._parse(changed,'fixture').root_node,changed,game._walk,game._name,game._literal,game._record,rows)
        self.assertEqual({x.source for x in rows.values()},{'Upcoming hearing [{0}] expired','Upcoming hearing [{0}] {1}d ({2})','Upcoming hearing [{0}] {1}'})
        for bad in (changed.replace(b'dueDate:converted',b'dueDate:unrelated'),changed.replace(b'${value.label} ${value.dueDate}',b'${value.dueDate} ${value.label}')):
            rows={};court_deadline.collect('CaseWorkspaceView',game._parse(bad,'fixture').root_node,bad,game._walk,game._name,game._literal,game._record,rows);self.assertFalse(rows)

    def test_verified_structure(self):
        values={x.source for x in self.candidates()}
        self.assertEqual(values,{'Next court date ({0}) overdue','Next court date ({0}) {1}d ({2})','Next court date ({0}) {1}'})
        other={};court_deadline.collect('Other',game._parse(DATA,'fixture').root_node,DATA,game._walk,game._name,game._literal,game._record,other);self.assertFalse(other)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_generated_new_wording_uses_same_render_contract(self):
        changed=DATA.replace(b'Next court date (',b'Upcoming hearing [').replace(b'${event.title})',b'${event.title}]').replace(b' overdue',b' expired')
        rows={};court_deadline.collect('CaseWorkspaceView',game._parse(changed,'fixture').root_node,changed,game._walk,game._name,game._literal,game._record,rows)
        translations={'Upcoming hearing [{0}] expired':'将开听证[{0}]已过期','Upcoming hearing [{0}] {1}d ({2})':'将开听证[{0}] {1}天（{2}）','Upcoming hearing [{0}] {1}':'将开听证[{0}] {1}'}
        entries=[(c,translations[c.source]) for c in rows.values()]
        entries.append((game._Candidate('Change of Plea','test','existing',(),2,1),'变更答辩'))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'package.json').write_text('{"type":"module"}')
            (root/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',entries))
            (root/'test.mjs').write_text('''import assert from 'node:assert/strict';import {j} from './facade.js';
const show=s=>j.jsx('p',{children:s}).props.children;
assert.equal(show('Upcoming hearing [Change of Plea] 4d (2026-12-31)'),'将开听证[变更答辩] 4天（2026-12-31）');
assert.equal(show('Upcoming hearing [Change of Plea] 4d (bad-date)'),'Upcoming hearing [Change of Plea] 4d (bad-date)');
''',encoding='utf8');subprocess.run(['node',str(root/'test.mjs')],check=True)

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
