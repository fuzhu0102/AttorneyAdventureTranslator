import unittest
import game
import field_semantics as fs
import slot_semantics as slots
import context_terms

class FieldEvidenceExtraTests(unittest.TestCase):
    def collect(self, source):
        data=source.encode(); groups={}; dest={}; evidence={}; path='test-abcdef01.js'
        root=game._parse(data,path).root_node
        game._script_candidates(data,path,dest,groups,root=root)
        fs.collect('test',path,root,data,groups,game._walk,game._name,game._literal,evidence)
        return {item.source:item for group in groups.values() for item in group.values()}, evidence

    def test_course_and_element(self):
        c,e=self.collect("const x={subjects:[{id:'law',title:'Law of Evidence',description:'Rules for trial proof.',items:[]}], elements:[{label:'Intent',statement:'The required mental state.',keywords:['intent']}]};")
        self.assertIn('field of study',fs.describe({},c['Law of Evidence'],e)[0])
        self.assertEqual(fs.describe({},c['Law of Evidence'],e)[1],'Rules for trial proof.')
        role,ref=fs.describe({},c['Intent'],e)
        self.assertIn('One element',role);self.assertEqual(ref,'The required mental state.')

    def test_hearing_record_preferred_and_impact_excluded(self):
        c,e=self.collect("const a={text:'Confirm filing',onTheRecord:'Counsel confirmed the filing.',impact:'A hidden consequence.'};")
        self.assertEqual(fs.describe({},c['Confirm filing'],e)[1],'Counsel confirmed the filing.')
        self.assertFalse(fs.allow_reference(c['Confirm filing'],c['A hidden consequence.']))

    def test_hearing_discovery_structure_not_global(self):
        c,e=self.collect("const x={status_hearing:[{id:'discovery',label:'Summarize posture',emphasis:'primary'}]};")
        self.assertIn('evidence disclosure',fs.describe({},c['Summarize posture'],e)[0])
        c,e=self.collect("const x={other:[{id:'discovery',label:'Summarize posture',emphasis:'primary'}]};")
        self.assertIsNone(fs.describe({},c['Summarize posture'],e)[0])

    def test_color_requires_options_and_hex(self):
        source="const x={masculine:[{id:'grey',label:'Grey',hex:'#aaaaaa'}],feminine:[{id:'steel',label:'Steel',hex:'#86a1ac'}]};"
        c,e=self.collect(source);self.assertIn('color or tone',fs.describe({},c['Steel'],e)[0])
        c,e=self.collect("const x={id:'steel',label:'Steel',hex:'#86a1ac'};")
        self.assertIsNone(fs.describe({},c['Steel'],e)[0])

    def test_sentence_and_ja_conditions(self):
        self.assertTrue(context_terms.senses('Actual sentence may vary with enhancements and judge discretion.'))
        self.assertEqual(context_terms.senses('This sentence has five words.'),{})
        self.assertEqual(context_terms.senses('JA {0} assigned.'),{})
        self.assertIn('Judicial assistant, not a judge.',context_terms.senses('JA {0} assigned.',field_role='Assignment of a judicial assistant, not a judge.').values())

    def test_ja_condition_does_not_label_other_branch(self):
        c,e=self.collect("const x={title:'Assignment confirmed',description:x.jaName?`JA ${x.jaName} assigned.`:'Judge assignment recorded.'};")
        self.assertEqual(fs.describe({},c['JA {0} assigned.'],e)[0],'Assignment of a judicial assistant, not a judge.')
        self.assertIsNone(fs.describe({},c['Judge assignment recorded.'],e)[0])

    def test_same_object_ground_values(self):
        src='function f(x,y){return [x.totalStrength,x.thresholdApplied,x.grounds,x.additionalReductionPct,x.granted,y.totalStrength];}'
        data=src.encode();root=game._parse(data,'test.js').root_node;evidence={}
        observe=slots.collect('test',root,data,game._walk,game._name,game._literal,game._decode_segment,evidence)
        members=[n for n in game._walk(root) if n.type=='member_expression']
        xs=[n for n in members if data[n.start_byte:n.end_byte] in (b'x.totalStrength',b'x.thresholdApplied')]
        ys=[n for n in members if data[n.start_byte:n.end_byte]==b'y.totalStrength']
        observe('Score {0} threshold {1}',xs);observe('Other {0}',ys)
        self.assertEqual(slots.describe({'source':'Score {0} threshold {1}'},evidence),{'{0}':'combined strength of mitigation grounds','{1}':'threshold applied to mitigation grounds'})
        self.assertEqual(slots.describe({'source':'Other {0}'},evidence),{'{0}':'total strength'})

if __name__=='__main__':unittest.main()
