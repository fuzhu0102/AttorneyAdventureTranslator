import unittest
import engine, field_usage

class DisplaySourceIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.entries=[
            {'id':'a','source':' · standard cap {0}% · {1} no-plea charges tracked','key':'renderer/CaseWorkspaceView/span/children','context_kind':'ui','placeholders':['{0}','{1}'],'translation':'旧译'},
            {'id':'b','source':'The court notes it. {0}, so that meets it, but counsel needs the reports.','key':'renderer/ArraignmentOverlay/game data/result','context_kind':'ui','slot_meanings':{'{0}':'complete sentence explaining the discovery deadline'},'placeholders':['{0}'],'translation':'旧译'}]
    def test_original_and_slots_remain_in_generated_requests(self):
        for entry in self.entries:
            expanded=field_usage.expand_display_source(entry)
            self.assertIsNotNone(expanded)
            for slot in entry['placeholders']:self.assertEqual(expanded.count(slot),entry['source'].count(slot))
            for mode in ('context','suggestions'):
                prompt=engine._llm_text([entry],{},'zh-CN',mode)
                self.assertIn('"original_source"',prompt);self.assertIn(entry['source'],prompt)
                self.assertIn(expanded,prompt)
                for slot in entry['placeholders']:self.assertIn(slot,prompt)
    def test_other_fields_shared_terms_custom_and_other_language(self):
        for entry in self.entries:
            for variant in (dict(entry,key='renderer/Other/span/children'),dict(entry,context_kind='shared')):
                self.assertIsNone(field_usage.expand_display_source(variant))
                self.assertNotIn('"original_source"',engine._llm_text([variant],{},'zh-CN','context'))
            self.assertNotIn('"original_source"',engine._llm_text([entry],{},'fr','context'))
            self.assertNotIn('"original_source"',engine._llm_text([entry],{'prompt':'CUSTOM {text}'},'zh-CN','context'))
        for entry,glossary in zip(self.entries,['standard cap = 用户术语','court = 用户术语']):
            self.assertNotIn('"original_source"',engine._llm_text([entry],{'glossary':glossary},'zh-CN','context'))
    def test_discovery_requires_proven_slot(self):
        entry=dict(self.entries[1],slot_meanings={'{0}':'unknown'})
        self.assertIsNone(field_usage.expand_display_source(entry))

if __name__=='__main__':unittest.main()
