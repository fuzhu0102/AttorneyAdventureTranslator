import unittest
import game
import court_speech


class CourtSpeechTests(unittest.TestCase):
    def collect(self, text):
        data=text.encode(); root=game._parse(data, 'fixture.js').root_node; out={}
        court_speech.collect('VersusApp',root,data,game._walk,game._name,game._literal,game._decode_segment,game._record,out)
        return {entry.source for entry in out.values()}

    def test_correlated_plural_and_scoped_wrapper(self):
        source='''const Qx=(t,s)=>!t||!zs(s)?t:t.replace(/\\bCrR (?=\\d)/g,"CrRLJ ");
        function reducer(i,s){switch(s.type){case "SAY":return i.transcript.push({...s.entry,text:Qx(s.entry.text,i.file.court)}),i;}}
        function scene(s,c,P,names){const say=(who,text,em)=>{s({type:"SAY",entry:{stage:"VOIR_DIRE",speaker:who,text:text}})};
        say("COURT",`The following jurors are accepted: ${names.join(", ")}.`);
        say("COURT",`The last ${c===1?"juror":`${c} jurors`} named will serve as ${c===1?"an alternate":"alternates"} under CrR 6.5.`);
        say("COURT",`The balance has ${P} juror${P===1?"":"s"} we did not reach.`);
        {let say=other; say("COURT","This shadowed call is excluded.");}
        other("COURT","This unrelated call is excluded.");}'''
        values=self.collect(source)
        self.assertIn('The following jurors are accepted: {0}.',values)
        self.assertIn('The last juror named will serve as an alternate under CrR 6.5.',values)
        self.assertIn('The last {0} jurors named will serve as alternates under CrR 6.5.',values)
        self.assertIn('The last juror named will serve as an alternate under CrRLJ 6.5.',values)
        self.assertIn('The balance has {0} juror we did not reach.',values)
        self.assertIn('The balance has {0} jurors we did not reach.',values)
        self.assertFalse(any('juror named will serve as alternates' in x or 'jurors named will serve as an alternate ' in x for x in values))
        self.assertFalse(any('excluded' in x for x in values))

    def test_preserve_existing(self):
        data=b'''function scene(s){const say=(who,text)=>s({type:"SAY",entry:{stage:"VOIR_DIRE",speaker:who,text:text}});say("COURT","A literal court statement.")}'''
        existing={}; game._record(existing,'A literal court statement.','old','old-key',(),2)
        before=next(iter(existing.values())).entry()['id']
        court_speech.collect('VersusApp',game._parse(data,'x').root_node,data,game._walk,game._name,game._literal,game._decode_segment,game._record,existing)
        self.assertEqual(next(iter(existing.values())).entry()['id'],before)

    def test_does_not_invent_lower_court_variant(self):
        data='function scene(s){const say=(x,y)=>s({type:"SAY",entry:{text:y}});say("COURT","Under CrR 6.5 the panel is ready.")}'
        values=self.collect(data)
        self.assertIn('Under CrR 6.5 the panel is ready.',values)
        self.assertNotIn('Under CrRLJ 6.5 the panel is ready.',values)
    def test_number_preservation_and_remapped_rule_exclusion(self):
        source='''const f=(t,s)=>!t||!isLower(s)?t:t.replace(/\\bCrR (?=\\d)/g,"CrRLJ ");
        function reducer(i,s){switch(s.type){case "SAY":return i.transcript.push({...s.entry,text:f(s.entry.text,i.file.court)}),i;}}
        function scene(s){const say=(x,y)=>s({type:"SAY",entry:{text:y}});
        say("COURT","Under CrR 6.4(b) we proceed.");
        say("COURT","Under CrR 4.7(a)(1)(iv) we proceed.");}'''
        values=self.collect(source)
        self.assertIn('Under CrRLJ 6.4(b) we proceed.',values)
        self.assertNotIn('Under CrRLJ 4.7(a)(1)(iv) we proceed.',values)
