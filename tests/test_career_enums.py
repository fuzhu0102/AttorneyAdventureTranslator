import unittest
import career_enums
import game


class CareerEnumTests(unittest.TestCase):
    def collect(self, screen, text, domains, sites):
        data = text.encode()
        career_enums.collect(screen, game._parse(data, 'test.js').root_node, data,
                             game._walk, game._name, game._literal, domains, sites)

    def test_task_display_and_reject_unrelated_fields(self):
        domains, sites = {}, set()
        self.collect('CaseWorkspaceView', '''
          const view = {className:"task-item-category", children:x.category.replace(/_/g," ")};
          const priority = {className:"task-item-priority", children:x.priority};
          const task = {id:"one",title:"Task",category:"COURT_FILING",priority:"HIGH",checklist:[]};
          const other = {category:"SECRET_SETTING",priority:"PRIVATE",title:"Not a task"};
          const map = {discovery:"DISCOVERY",motion:"MOTION_DRAFTING",status_conference:"COURT_FILING",trial:"TRIAL_PREP",sentencing:"ADMINISTRATIVE",appeal:"ADMINISTRATIVE",custom:"ADMINISTRATIVE"};
        ''', domains, sites)
        values = set(career_enums.candidates(domains, sites))
        for item in [('category', 'COURT FILING'),
                     ('category', 'MOTION DRAFTING'), ('category', 'TRIAL PREP'), ('priority', 'HIGH')]:
            self.assertIn(item, values)
        self.assertNotIn(('category', 'COURT_FILING'), values)
        self.assertNotIn(('category', 'SECRET SETTING'), values)
        self.assertNotIn(('priority', 'PRIVATE'), values)

    def test_cross_module_sources_require_display_evidence(self):
        domains, sites = {}, set()
        self.collect('Main game', '''const x=[
          {id:"appeal",category:"trial",summary:"text",preserved:true,standardOfReview:"de_novo",meritStrength:5},
          {id:"judge",name:"Judge",courtroom:"one",tier:"high",personality:"strict_constructionist"},
          {id:"plan",taskType:"research",plannedHours:1,label:"Study"},
          {id:"t",type:"x",description:"x",pressureScore:1,severity:"x",mitigation:"PEER_DEBRIEF"},
          {id:"x",personality:"PRIVATE_INPUT",mitigation:"OTHER_INPUT"}];''', domains, sites)
        self.assertEqual(list(career_enums.candidates(domains, sites)), [])
        self.collect('CaseWorkspaceView', 'const x=a.standardOfReview.replace(/_/g," ");', domains, sites)
        self.collect('PracticeDashboard', 'const x=a.personality.replace(/_/g," ");const y=a.taskType.replace(/_/g," ");const z=a.mitigation.replace(/_/g," ").toLowerCase();', domains, sites)
        values = set(career_enums.candidates(domains, sites))
        for item in [('standardOfReview','de novo'),('personality','strict constructionist'),('taskType','research'),('mitigation','peer debrief')]: self.assertIn(item, values)
        self.assertNotIn(('personality','PRIVATE INPUT'), values)
        self.assertNotIn(('mitigation','other input'), values)

    def test_tabs_actions_and_custody_are_limited_to_proven_structures(self):
        domains, sites = {}, set()
        self.collect('CaseWorkspaceView', '''
          const marker = {"data-case-tab":"x", text:"pretrial motions plea authority victim contact investigation-panel witness_followup digital_forensics"};
          const tabs = {label:"Strategy & Resolution",tabs:["motions","plea_authority","victim_contact","discovery"]};
          const wrong = {label:"Other",tabs:["secret_key"]};
          const group = {id:"foundation",label:"Foundation",actions:["crime_scene","documents","witness_followup"]};
          const other = {id:"other",label:"Other",actions:["secret_action"]};
        ''', domains, sites)
        self.collect('Main game', '''const e={id:"x",title:"Evidence",description:"text",type:"DOCUMENT",chainOfCustody:"questionable"};''', domains, sites)
        self.collect('ExhibitArtView', '''const s="CHAIN: "; const x=e.chainOfCustody.toUpperCase();''', domains, sites)
        found = set(career_enums.candidates(domains, sites))
        for pair in [('tab','pretrial motions'),('tab','plea authority'),('tab','victim contact'),('investigation','crime scene'),('chainOfCustody','QUESTIONABLE')]:
            self.assertIn(pair, found)
        self.assertNotIn(('tab','secret key'), found)
        self.assertNotIn(('investigation','secret action'), found)

    def test_generated_chain_domain_requires_assignment_to_evidence(self):
        domains, sites = {}, set()
        self.collect('Main game', '''const x=r<.08?"broken":r<.24?"questionable":"intact";items.push({id:i,description:d,chainOfCustody:x,source:"police"});''', domains, sites)
        self.assertEqual(domains['chainOfCustody'], {'broken', 'questionable', 'intact'})
        other, unused = {}, set()
        self.collect('Main game', '''const x=r<.08?"broken":r<.24?"questionable":"intact";items.push({status:x});''', other, unused)
        self.assertNotIn('chainOfCustody', other)

    def test_old_candidate_is_preserved(self):
        dest = {}
        game._record(dest, 'HIGH', 'old', 'old/key', (), 2)
        old = next(iter(dest.values())).entry()['id']
        game._record(dest, 'HIGH', 'new', 'renderer/career/visible enum/priority', (), 2, preserve_existing=True)
        self.assertEqual(next(iter(dest.values())).entry()['id'], old)


if __name__ == '__main__':
    unittest.main()
