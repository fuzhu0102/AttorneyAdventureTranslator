import unittest, shutil, subprocess, tempfile, json
from pathlib import Path
import game, indirect_messages

DATA=b'''const writer=(state,entry)=>state.dayAdvanceLog.push(entry);
function task(flag,person){const phrase=flag?`Contacted ${person}.`:`Could not contact ${person}.`;writer(state,{type:"event",message:phrase});}
function graduation(day,exam){writer(state,{type:"event",message:`Graduation on ${day}.`+(exam?` Exam on ${exam}.`:"")});}
const explain=(p,granted)=>{const percent=Math.round(p);return granted?`Review granted (${percent}%).`:`Review denied (${percent}%).`;};
writer(state,{type:"event",message:explain(50,!0)+` Grounds: ${grounds}.`});
function appeal(){const emit=x=>writer(state,{id:1,type:"event",message:x});emit(`Reply due ${date}.`);}
const unrelated={type:"event",message:"Hidden static."};'''

class IndirectMessagesTests(unittest.TestCase):
    def test_joined_appeal_grounds_follow_the_returned_list(self):
        data = b'''function grant(flag) {
            const a=[], b=[];
            if(flag)a.push("conflict of authority");
            b.push("internal value");
            a.push("divided panel below (dissent noted)");
            return {grantChance:0.20, grounds:a};
        }
        const display = x => x.grounds.join("; ");
        function other(){const a=[];a.push("not a ground");}'''
        rows = {}
        indirect_messages.collect('Main game', game._parse(data, 'appeal.js').root_node, data,
                                  game._walk, game._name, game._literal, game._decode_segment,
                                  game._scope, game._record, rows)
        self.assertEqual({row.source for row in rows.values()},
                         {'conflict of authority', 'divided panel below (dissent noted)'})

    def test_verified_indirect_branches_and_wrapper(self):
        rows={};indirect_messages.collect('Main game',game._parse(DATA,'fixture').root_node,DATA,game._walk,game._name,game._literal,game._decode_segment,game._scope,game._record,rows)
        sources={x.source for x in rows.values()}
        self.assertIn('Contacted {0}.',sources);self.assertIn('Could not contact {0}.',sources)
        self.assertIn('Graduation on {0}. Exam on {1}.',sources);self.assertIn('Graduation on {0}.',sources)
        self.assertIn('Review granted ({0}%). Grounds: {1}.',sources)
        self.assertNotIn('Review denied ({0}%). Grounds: {1}.',sources)
        self.assertIn('Reply due {0}.',sources);self.assertNotIn('Hidden static.',sources)
        self.assertTrue(all(x.key=='renderer/Main game/indirect notification' for x in rows.values()))

    def test_dynamic_fallback_is_opaque(self):
        data=b'''const writer=(state,entry)=>state.dayAdvanceLog.push(entry);
const format=x=>x?x.replace(/_/g," "):"task";
function f(input){const msg=`Staff task stalled: ${format(input.type)} for ${input.caseId}.`;writer(state,{type:"event",message:msg});}
'''
        rows={};indirect_messages.collect('Main game',game._parse(data,'fixture').root_node,data,game._walk,game._name,game._literal,game._decode_segment,game._scope,game._record,rows)
        values={x.source for x in rows.values()}
        self.assertIn('Staff task stalled: {0} for {1}.',values)
        self.assertNotIn('Staff task stalled: task for {0}.',values)

    def test_release_clauses_and_visible_dictionary(self):
        data=b'''function outcome(){const choice=flag?"Release continued":"Bail denied";const who=prosecution?"Defendant":"Client";const summary=`${choice}. ${held?`${who} remains held.`:`${who} released.`}`;return {bailDecision:x,releaseStatus:y,releaseConditions:[],summary:summary,findings:[]};}
function display(){const choices={a:"First report",b:"Second report"};toast({type:"success",title:choices[k],message:"Done."});}'''
        rows={};indirect_messages.collect('Main game',game._parse(data,'fixture').root_node,data,game._walk,game._name,game._literal,game._decode_segment,game._scope,game._record,rows)
        values={x.source for x in rows.values()}
        self.assertTrue({'Release continued','Bail denied','Defendant remains held.','Client remains held.','Defendant released.','Client released.','First report','Second report'} <= values)
        self.assertFalse(any(x.startswith('Release continued.') for x in values))

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_bail_summary_preserves_money_and_rejects_unknown(self):
        rules=[('Released on personal recognizance, with conditions','附条件释放'),
               ('Defendant released.','被告已获释。'),('Cash bail set {0}','现金保释金 {0}'),
               ('Client remains in custody until it is posted.','当事人缴纳前仍在押。'),
               ('First appearance logged','首次出庭记录')]
        script='const localization={bailSummaryRules:'+json.dumps(rules,ensure_ascii=False)+'};'+indirect_messages.RENDERER+'''
const assert=require('assert');
assert.equal(bailSummary('Released on personal recognizance, with conditions. Defendant released.'),'附条件释放。被告已获释。');
assert.equal(bailSummary('Cash bail set $5,000. Client remains in custody until it is posted.'),'现金保释金 $5,000。当事人缴纳前仍在押。');
assert.equal(bailSummary('First appearance logged: Cash bail set $5,000. Client remains in custody until it is posted.'),'首次出庭记录: 现金保释金 $5,000。当事人缴纳前仍在押。');
assert.equal(bailSummary('Cash bail set $50000. Client remains in custody until it is posted.'),'现金保释金 $50000。当事人缴纳前仍在押。');
assert.equal(bailSummary('Cash bail set secret. Client remains in custody until it is posted.'),undefined);
assert.equal(bailSummary('Unknown release. Defendant released.'),undefined);
assert.equal(bailSummary('Other: Released on personal recognizance, with conditions. Defendant released.'),undefined);
'''
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.cjs';p.write_text(script,encoding='utf8');subprocess.run(['node',str(p)],check=True)

    def test_shadowed_wrapper_and_external_input_are_not_text(self):
        data=b'''const send=(state,entry)=>state.dayAdvanceLog.push(entry);
function good(){const wrap=x=>send(state,{type:"event",message:x});wrap("Known display.");function bad(wrap){wrap("Internal secret.");}}
function user(x){send(state,{type:"event",message:x});}'''
        rows={};indirect_messages.collect('Main game',game._parse(data,'fixture').root_node,data,game._walk,game._name,game._literal,game._decode_segment,game._scope,game._record,rows)
        values={x.source for x in rows.values()}
        self.assertIn('Known display.',values);self.assertNotIn('Internal secret.',values);self.assertNotIn('{0}',values)
