import unittest
import game
import static_visible_extra

class VersusVisibleTests(unittest.TestCase):
    def collect(self, source, screen='VersusApp'):
        data = source.encode()
        root = game._parser().parse(data).root_node
        return [(key, game._literal(node, data)[0]) for key, node in
                static_visible_extra.candidates(screen, root, data, game._walk, game._name, game._literal)]

    def test_catalog_only_from_real_card_structure(self):
        result = self.collect('''const c={caseId:"case_internal",charges:["Theft"],severity:"felony",defendant:"Private Name",court:"District Court",arraignment:{},trial:{}};
const G=(t,s,i)=>({id:t.caseId,title:s,severity:t.severity,chargeSummary:t.charges.join(" + "),hook:i,build:run(t)});
const card=G(c,"City v. Tran","A fixed case summary.");
const tabs=[["elements","Elements"],["exhibits","Exhibits"],["witnesses","Witnesses"]];''')
        self.assertIn(('case title', 'City v. Tran'), result)
        self.assertIn(('case summary', 'A fixed case summary.'), result)
        self.assertIn(('case charge', 'Theft'), result)
        self.assertIn(('case court', 'District Court'), result)
        self.assertNotIn('Private Name', [v for _, v in result])
        self.assertNotIn('case_internal', [v for _, v in result])
        self.assertNotIn('elements', [v for _, v in result])

    def test_juror_occupation_follows_random_pool(self):
        result = self.collect('const pool=["Bus driver","Librarian"];const jury={age:30,occupation:pool[Math.floor(rng()*pool.length)],traits:{},visibleTraits:[],questionsAsked:0,status:"active"};const ignored=["Private Name"];')
        self.assertIn(('juror occupation','Bus driver'),result)
        self.assertIn(('juror occupation','Librarian'),result)
        self.assertNotIn('Private Name',[text for _,text in result])
        result = self.collect('const pool=["Not an occupation"];const x={occupation:pool[Math.floor(rng()*pool.length)]};')
        self.assertNotIn('Not an occupation',[text for _,text in result])

    def test_juror_optional_flags_and_category(self):
        source='const q={id:"q",category:"open_ended",short:"How you follow the news",prompt:"Where do you get news?",revealsTraits:[],sdSensitivity:0};'
        result=self.collect(source,'Main game')
        self.assertIn(('juror question','How you follow the news'),result)
        data=source.encode();root=game._parser().parse(data).root_node
        labels=list(static_visible_extra.generated('Main game',root,data,game._walk,game._name,game._literal))
        self.assertIn(('juror question category','open ended'),labels)
        self.assertNotIn(('juror question category','open_ended'),labels)

    def test_reject_unrelated_data(self):
        result = self.collect('const x={caseId:"case",charges:["secret"],defendant:"Name"}; const card=G(x,"Title","Description");')
        self.assertFalse(result)

    def test_trial_and_juror_fields(self):
        result = self.collect('''const q={FOUNDATION:["What did you observe?"],RELEVANCE:["What were your findings?"],HEARSAY_801:[],SPECULATION_701:[],CHARACTER_404:[]}; const r="Sustained. Rephrase, counsel.";''')
        self.assertIn(('trial question', 'What were your findings?'), result)
        self.assertIn(('objection ruling', 'Sustained. Rephrase, counsel.'), result)
        result = self.collect('''const q={id:"internal",category:"open_ended",short:"Tell us about yourself",prompt:"Tell us more.",revealsTraits:[],revealsFlags:[],sdSensitivity:0}; const p=["Teacher","Accountant","Software Engineer","Plumber"];''', 'Main game')
        self.assertIn(('juror question', 'Tell us about yourself'), result)
        self.assertIn(('juror occupation', 'Accountant'), result)
        self.assertNotIn('internal', [v for _, v in result])

if __name__ == '__main__': unittest.main()
