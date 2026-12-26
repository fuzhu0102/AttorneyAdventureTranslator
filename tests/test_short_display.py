import unittest, tempfile, subprocess, shutil, json
from pathlib import Path
import game, short_display

class ShortDisplayTests(unittest.TestCase):
    def collect(self,screen,js):
        data=js.encode('utf8'); root=game._parse(data,'x.js').root_node; dest={};domains={}
        short_display.collect(screen,root,data,game._walk,game._name,game._literal,game._record,dest,domains)
        return dest,domains

    def test_verified_structures_not_enums_or_sensitive_fields(self):
        data='''const a={id:"one",name:"Alice Smith",role:"Defense Witness (Alibi)",statements:[],deposition:[]};
        const b={depQ:"Who had access to this account?",depA:"Others had access to it.",crossOne:"Who moved the money here?",crossOneA:"I do not know who moved it.",crossTwo:"Who had access at that time?",crossTwoA:"I cannot say who did that."};
        const c={format:"The examination lasts two full hours.",passLineNote:"Scores use a scaled practice line.",questions:[],passLine:70};
        const d={id:"secret",role:"admin",name:"Bob Jones",statements:[]};
        const e={subject:"private@example.test",channel:"x",direction:"in",summary:"x",requiresFollowUp:true};'''
        out,domains=self.collect('Main game',data); sources={x.source for x in out.values()}
        self.assertIn('Defense Witness (Alibi)',sources)
        self.assertIn('Who had access to this account?',sources)
        self.assertIn('Scores use a scaled practice line.',sources)
        self.assertNotIn('admin',sources);self.assertNotIn('private@example.test',sources)
        self.assertIn('Who moved the money here?',domains['cross_question'])
        self.assertIn('I do not know who moved it.',domains['cross_response'])

    def test_choices_do_not_rewrite_logic_and_phase_map_requires_shape(self):
        js='''const q={choices:["The defendant acted without intent.","The court should dismiss this case."],correctIndex:1,explanation:"A reason",prompt:"Choose a response."};'''
        out,_=self.collect('Main game',js);self.assertEqual(len(out),2)
        phases=','.join(k+':"The court begins this phase now."' for k in ['ARRAIGNMENT','DISCOVERY','MOTIONS','VOIR_DIRE','OPENINGS','TRIAL','SENTENCING'])
        out,_=self.collect('VersusApp','const phases={'+phases+'};');self.assertEqual(len(out),1)
        out,_=self.collect('VersusApp','const phases={ARRAIGNMENT:"The court begins this phase now."};');self.assertFalse(out)

    def test_stage_tables_all_witness_categories_and_education_titles(self):
        role_values=','.join(k+':["The witness supplied a reliable observation."]' for k in ('ALIBI','CHARACTER','EXPERT','EYEWITNESS','INFORMANT','POLICE','VICTIM'))
        out,_=self.collect('Main game','const roles={'+role_values+'};');self.assertEqual(len(out),1)
        choices='const q={choices:["Appeal to Authority","Post Hoc Ergo Propter Hoc"],correctIndex:1,explanation:"A reason",prompt:"Choose a response."};'
        out,_=self.collect('Main game',choices);self.assertEqual(len(out),2)
        keys=('ARRAIGNMENT','DISCOVERY','MOTIONS','VOIR_DIRE','OPENINGS','TRIAL','INSTRUCTIONS','CLOSINGS','DELIBERATION','SENTENCING')
        phases=','.join(k+':"The court begins '+k+' phase."' for k in keys)
        out,_=self.collect('VersusApp','const phases={'+phases+'};');self.assertEqual(len(out),len(keys))
        out,_=self.collect('PreTrialView','const x={harsh:"Worse than the going rate.",standard:"About the going rate.",favorable:"Better than the going rate.",generous:"Well below the going rate."};')
        self.assertEqual(len(out),4)
        out,_=self.collect('CaseWorkspaceView','const x={badge:"success",hero:"Conviction reversed.",label:"Success"};');self.assertEqual(len(out),1)

    def test_only_exact_cross_site_is_patched(self):
        src=b'''C(`DEFENSE: ${u.question}\n\nWITNESS: "${w.witnessResponse}"\n\n(${w.description})`);'''
        out=short_display.patch(src,'release/build/assets/TrialView-Abcd1234.js')
        self.assertIn(b'__aatCrossPart("question",u.question)',out)
        self.assertIn(b'__aatCrossPart("response",w.witnessResponse)',out)
        self.assertEqual(short_display.patch(src,'release/build/assets/Other-Abcd1234.js'),src)
        self.assertEqual(short_display.patch(src+src,'release/build/assets/TrialView-Abcd1234.js'),src+src)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_cross_mapping_does_not_modify_unknown_or_wrong_kind(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'package.json').write_text('{"type":"module"}',encoding='utf8')
            script='const localization='+json.dumps({'crossParts':[['question\0Known question?','已知问题？'],['response\0Known response.','已知回答。']]},ensure_ascii=False)+';\n'+short_display.RENDERER+'''
import assert from 'node:assert/strict';
assert.equal(crossPart('question','Known question?'),'已知问题？');
assert.equal(crossPart('response','Known response.'),'已知回答。');
assert.equal(crossPart('response','Known question?'),'Known question?');
assert.equal(crossPart('question','Private user input'),'Private user input');
'''
            (p/'t.mjs').write_text(script,encoding='utf8');subprocess.run(['node',str(p/'t.mjs')],check=True)
