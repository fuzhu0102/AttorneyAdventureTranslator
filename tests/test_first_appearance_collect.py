import unittest
import game
import report_display as report

class FirstAppearanceCollectTests(unittest.TestCase):
    def collect(self,data):
        return report._first_appearance_outputs(game._parse(data,'fixture.js').root_node,data,game._walk,game._name,game._literal)
    def test_arrays_and_branches_from_returned_fields(self):
        data=b'''const outside="Outside condition";const f=(e,t)=>{const c=["Appear at court"], x=[];t.flightRisk;t.publicSafetyRisk;e.custodyStatus;x.push("A finding.");x.push(t.a?"First outcome.":"Second outcome.");x.push(`The risk${t.a?" is substantial":""}.`);c.push(outside);return {bailDecision:t.a,bailAmount:0,releaseStatus:e.custodyStatus,releaseConditions:c,summary:"ok",findings:x,plea:"no"}};const unrelated=[];unrelated.push("Never collect");'''
        rows=self.collect(data);sources={x[1] for x in rows}
        self.assertTrue({'Appear at court','A finding.','First outcome.','Second outcome.','The risk is substantial.','The risk.','Outside condition'} <= sources)
        self.assertNotIn('Never collect',sources)
    def test_wrong_shape_or_ambiguous_owner_fails_closed(self):
        data=b'const f=()=>{const x=[];x.push("not a court finding");return {findings:x}}'
        self.assertEqual(self.collect(data),[])
    def test_external_shadowed_or_nonliteral_is_not_collected(self):
        data=b'const outside=getName();const f=(e,t)=>{const c=[],x=[];t.flightRisk;t.publicSafetyRisk;e.custodyStatus;c.push(outside);return {bailDecision:1,bailAmount:0,releaseStatus:1,releaseConditions:c,summary:1,findings:x,plea:1}};'
        self.assertEqual(self.collect(data),[])

if __name__=='__main__': unittest.main()
