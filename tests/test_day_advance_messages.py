import unittest
import event_texts
import game


class DayAdvanceMessageTests(unittest.TestCase):
    def extract(self, text):
        data=text.encode(); dest={}
        event_texts.collect('Main game',game._parse(data,'test').root_node,data,game._walk,game._name,game._literal,game._decode_segment,game._scope,game._record,dest)
        return {candidate.source for candidate in dest.values()}

    def test_log_helper_uses_second_argument_and_scoped_bindings(self):
        source='''function advance(e) {
          const log=(kind,message,caseId)=>{e.dayAdvanceLog.push({id:k(),date:e.currentDate,type:kind,message:message,caseId:caseId})};
          if (ready) { log("income", e.intern ? `Intern paycheck deposited: $${amount}.` : `Paycheck deposited: $${amount}.`); }
          function shadow(log) { log("internal", "Private input must not be collected."); }
          { const log=(a,b)=>a; log("internal", "Unrelated local message."); }
          { function log(a,b) {} log("x", "Shadowed declaration message."); }
          other("income", "Unrelated call message.");
        }'''
        found=self.extract(source)
        self.assertIn('Intern paycheck deposited: ${0}.',found)
        self.assertIn('Paycheck deposited: ${0}.',found)
        self.assertNotIn('Private input must not be collected.',found)
        self.assertNotIn('Unrelated local message.',found)
        self.assertNotIn('Unrelated call message.',found)
        self.assertNotIn('Shadowed declaration message.',found)

    def test_not_day_log_or_wrong_parameter(self):
        found=self.extract('''const a=(kind,msg)=>x.other.push({id:1,date:0,type:kind,message:msg});a("x","Not a day log.");
          const b=(kind,msg)=>x.dayAdvanceLog.push({id:1,date:0,type:kind,message:kind});b("x","Wrong message parameter.");''')
        self.assertNotIn('Not a day log.',found)
        self.assertNotIn('Wrong message parameter.',found)


if __name__ == '__main__': unittest.main()
