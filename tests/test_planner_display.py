import shutil,subprocess,tempfile,unittest
from pathlib import Path
import game,planner_display as planner

class PlannerDisplayTests(unittest.TestCase):
    def test_scoped_actions_and_preserve_existing(self):
        data=b'''const x={prepare_case:2,prepare_depositions:2,investigate:3,negotiate:2,research:2,client_meeting:1,file_continuance:1,arrange_interpreter:1};x.plannerAction.replace(/_/g," ");'''
        self.assertEqual(planner.actions('Main game',data),{'prepare case','prepare depositions','investigate','negotiate','research','client meeting','file continuance','arrange interpreter'})
        self.assertFalse(planner.actions('Main game',data.replace(b'plannerAction.replace',b'other.replace')))
        self.assertFalse(planner.actions('Other',data))
        out={};game._record(out,'prepare case','old','old-key',(),2)
        old=out[('prepare case',())].entry()['id'];planner.collect('Main game',data,game._record,out)
        self.assertEqual(out[('prepare case',())].entry()['id'],old)

    def test_aliases_require_unique_exact_or_case_variant(self):
        def c(source):return game._Candidate(source,'test','test',(),2,1)
        rows=[(c('Prepare Case'),'准备案件'),(c('PREPARE CASE'),'案件准备'),(c('Investigate'),'调查')]
        self.assertEqual(dict(planner.aliases(rows,{'prepare case','investigate'})),{'investigate':'调查'})
        rows.append((c('prepare case'),'准备案件'))
        self.assertEqual(dict(planner.aliases(rows,{'prepare case'})),{'prepare case':'准备案件'})

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_localization_scope_case_numbers_and_due_sentences(self):
        def c(source,expanded=()):return game._Candidate(source,'test','test',expanded,2,1)
        rows=[(c('Prepare Case'),'准备案件'),(c('prepare'),'准备'),
              (c('{0} on {1} is due today.',('{0}','{1}')),'{1}的{0}今日到期。'),
              (c('{0} on {1} is past due.',('{0}','{1}')),'{1}的{0}已过期。'),
              (c('{0} is due today.',('{0}',)),'{0}今日到期。'),
              (c('{0} is past due.',('{0}',)),'{0}已过期。')]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (p/'f.js').write_bytes(game._localization('./v.js',rows,dynamic_sources={'planner_action':{'prepare case'}}))
            (p/'t.mjs').write_text('''import assert from 'node:assert/strict';import {localize} from './f.js';
assert.equal(localize('prepare case'),'准备案件');
assert.equal(localize('Prepare Case — CR-2026-123'),'准备案件 — CR-2026-123');
assert.equal(localize('prepare case, CR-2026-123'),'准备案件, CR-2026-123');
assert.equal(localize('prepare case on CR-2026-123 is due today.'),'CR-2026-123的准备案件今日到期。');
assert.equal(localize('prepare case on CR-2026-123 is past due.'),'CR-2026-123的准备案件已过期。');
assert.equal(localize('prepare case is due today.'),'准备案件今日到期。');
assert.equal(localize('unknown action — CR-2026-123'),'unknown action — CR-2026-123');
assert.equal(localize('prepare case — arbitrary name'),'prepare case — arbitrary name');
assert.equal(localize('prepare case on CR-bad is due today.'),'prepare case on CR-bad is due today.');
''',encoding='utf8')
            subprocess.run(['node',str(p/'t.mjs')],check=True)
