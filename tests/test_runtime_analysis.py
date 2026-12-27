import unittest
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch
import game
import runtime_analysis

class AnalysisTests(unittest.TestCase):
    def test_templates_and_sensitive(self):
        entries = [{'id':'a','source':'Hello {0}, welcome back.','translation':'你好 {0}'}]
        rows = [{'text':'Hello Sam, welcome back.','count':2,'kind':'text'},
                {'text':'password: private secret', 'count':1,'kind':'text'}]
        result = runtime_analysis.analyze(rows, entries)
        self.assertEqual(len(result), 1)
        self.assertEqual((result[0]['kind'], result[0]['entry_id']), ('failed', 'a'))

    def test_numbers_require_three_and_preserve_legal_claims(self):
        rows = [{'text':f'The hearing starts in {i} days.', 'count':1, 'kind':'text'} for i in (1,2,3)]
        rows += [{'text':f'Count {i} is denied.', 'count':1, 'kind':'text'} for i in (1,2,3)]
        result = runtime_analysis.analyze(rows, [])
        self.assertTrue(any(x['source']=='The hearing starts in {0} days.' and x['count']==3 for x in result))
        self.assertEqual(sum(x['kind']=='text' for x in result),3)

    def test_dates_names_and_law(self):
        rows = [{'text':f'Judge {name} will attend on {date}.', 'kind':'text', 'count':1}
                for name,date in [('Jane Smith','2026-01-01'),('John Brown','2026-02-02'),('Mary Jones','2026-03-03')]]
        rows += [{'text':f'The court applies ER {n} to this hearing.', 'kind':'text','count':1} for n in (401,402,403)]
        result = runtime_analysis.analyze(rows, [])
        self.assertTrue(any(x['source']=='Judge {0} will attend on {1}.' and x['count']==3 for x in result))
        self.assertEqual(sum(x['source'].startswith('The court applies ER') for x in result),3)

    def test_types_and_legal_boundaries(self):
        self.assertEqual(runtime_analysis.infer_types('Wait {0} days.', ['Wait 2 days.', 'Wait 5 days.']), ['number'])
        self.assertEqual(runtime_analysis.infer_types('Wait {0} days.', ['Wait 2 days.', 'Wait a few days.']), [])
        self.assertFalse(runtime_analysis._LEGAL.search('November notice'))
        self.assertTrue(runtime_analysis._LEGAL.search('ER 403'))
        self.assertTrue(runtime_analysis._LEGAL.search('US Code § 42'))

    @unittest.skipUnless(shutil.which('node'), 'Node unavailable')
    def test_typed_renderer(self):
        candidate = game._Candidate('Wait {0} days.', '', 'x', ('{0}',), 2, 1, variable_types=('number',))
        body = game._localization('./ignored.js', [(candidate, '等待 {0} 天。')]).decode()
        body = body[body.index('const localization'):].replace('export function localize', 'function localize').split('export const j =')[0]
        body += '\nconsole.log(JSON.stringify([localize("Wait 3 days."),localize("Wait many long days.")]));'
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / 'renderer.js'
            script.write_text(body, encoding='utf-8')
            out = subprocess.run(['node', str(script)], capture_output=True, text=True, encoding='utf-8', check=True)
        self.assertEqual(json.loads(out.stdout), ['等待 3 天。', 'Wait many long days.'])

    def test_variables_and_count_aggregation(self):
        rows = [{'text':'Jane Smith', 'kind':'variable', 'template':'Judge {0} presides.', 'count':1},
                {'text':'John Brown', 'kind':'variable', 'template':'Judge {0} presides.', 'count':1},
                {'text':'ER 403', 'kind':'variable', 'count':1},
                {'text':'A small baggie', 'kind':'variable', 'template':'Found {0} nearby.', 'count':1},
                {'text':'The hearing is in 2 days.', 'kind':'text', 'count':2},
                {'text':'The hearing is in 2 days.', 'kind':'text', 'count':3}]
        result = runtime_analysis.analyze(rows, [])
        self.assertEqual({x['source'] for x in result}, {'A small baggie', 'The hearing is in 2 days.'})
        self.assertEqual(next(x['count'] for x in result if 'hearing' in x['source']), 5)

    def test_typed_matching(self):
        self.assertTrue(runtime_analysis._match('Wait {0} days.', 'Wait 3 days.', ('number',)))
        self.assertFalse(runtime_analysis._match('Wait {0} days.', 'Wait many days.', ('number',)))

    def test_inline_slot_reuses_only_inline_candidate(self):
        source='The hearing for {0} begins today.'
        records=[{'kind':'slot','text':source,'template':source,'count':1}]
        entries=[{'id':'ordinary','source':source,'translation':'','variable_types':[]},
                 {'id':'inline','source':source,'translation':'','variable_types':['inline']}]
        result=runtime_analysis.analyze(records,entries)
        self.assertEqual((result[0]['kind'],result[0]['entry_id']),('slot','inline'))
        self.assertFalse(runtime_analysis.analyze([{'kind':'slot','text':source,'template':'Different {0} template.'}],entries))

    def test_trusted_inline_skeleton_reuses_ordinary_existing_id(self):
        source='The hearing for {0} begins today.'
        record={'kind':'slot','text':source,'template':source,'count':1,'context':'p'}
        entries=[{'id':'ordinary','source':source,'translation':'','key':'renderer/original','variable_types':[]}]
        self.assertEqual(runtime_analysis.analyze([record],entries)[0]['entry_id'],'')
        row=runtime_analysis.analyze([record],entries,inline_sources={source})[0]
        self.assertEqual((row['kind'],row['entry_id']),('slot','ordinary'))

    def test_short_date_deadline_typed_variation(self):
        rows=[{'text':f'Discovery deadline {n}d ({date})','kind':'text','count':1}
              for n,date in [(21,'2026-02-06'),(14,'2026-02-07'),(7,'2026-02-08')]]
        result=runtime_analysis.analyze(rows,[])
        self.assertEqual(result[0]['source'],'Discovery deadline {0}d ({1})')
        self.assertEqual(result[0]['kind'],'template')
        self.assertEqual(runtime_analysis.infer_types(result[0]['source'],result[0]['samples']),['number','date'])
        self.assertFalse(runtime_analysis._match(result[0]['source'],'Discovery deadline manyd (2026-02-06)',('number','date')))
        self.assertEqual(runtime_analysis.infer_types('Hearing starts on {0}.',['Hearing starts on Jan 16, 2026.']),['date'])

    def test_constant_value_is_not_guessed_dynamic(self):
        rows=[{'text':f'Discovery deadline {n}d (2026-02-06)','kind':'text','count':1} for n in (7,14,21)]
        self.assertTrue(all(x['kind']=='suspect' for x in runtime_analysis.analyze(rows,[])))

    def test_equal_translation_is_not_reported_as_failed(self):
        for translation in ('RCW 9.94A.411(2)', '  RCW 9.94A.411(2)\n'):
            entry={'id':'law','source':'RCW 9.94A.411(2)','translation':translation}
            for kind in ('text','failed'):
                with self.subTest(kind=kind, translation=translation):
                    result=runtime_analysis.analyze([{'text':'RCW 9.94A.411(2)','kind':kind,'count':1}],[entry])
                    self.assertEqual(len(result),1)
                    self.assertNotEqual(result[0]['kind'],'failed')
                    self.assertEqual(result[0]['source'],'RCW 9.94A.411(2)')

    def test_overlapping_span_chain_uses_last_kept_end(self):
        class Match:
            def __init__(self,start,end): self.start_byte=start; self.end_byte=end
            def start(self): return self.start_byte
            def end(self): return self.end_byte
            def group(self,*_): return '123'
        class FakeNumber:
            def finditer(self,text): return iter([Match(0,10),Match(2,4),Match(5,6)])
        class NoPerson:
            def finditer(self,text): return iter(())
        suffix='mnopqrstuvwxyz'
        texts=['abcdefghij'+suffix,'klmnopqrst'+suffix,'uvwxyzABCD'+suffix]
        records=[{'text':text,'kind':'text','count':1} for text in texts]
        with patch.object(runtime_analysis,'_NUMBER',FakeNumber()), patch.object(runtime_analysis,'_PERSON',NoPerson()):
            result=runtime_analysis.analyze(records,[])
        self.assertEqual(len(result),1)
        self.assertEqual((result[0]['kind'],result[0]['source']),('template','{0}'+suffix))
        self.assertEqual(result[0]['members'],texts)

    def test_same_start_overlap_keeps_longer_span(self):
        class Match:
            def __init__(self,start,end): self.start_byte=start; self.end_byte=end
            def start(self): return self.start_byte
            def end(self): return self.end_byte
            def group(self,*_): return '123'
        class FakeNumber:
            def finditer(self,text): return iter([Match(0,4),Match(0,10)])
        class NoPerson:
            def finditer(self,text): return iter(())
        suffix='mnopqrstuvwxyz'
        texts=['abcdefghij'+suffix,'klmnopqrst'+suffix,'uvwxyzABCD'+suffix]
        records=[{'text':text,'kind':'text','count':1} for text in texts]
        with patch.object(runtime_analysis,'_NUMBER',FakeNumber()), patch.object(runtime_analysis,'_PERSON',NoPerson()):
            result=runtime_analysis.analyze(records,[])
        self.assertEqual(len(result),1)
        self.assertEqual((result[0]['kind'],result[0]['source']),('template','{0}'+suffix))

    def test_under_evidenced_numeric_bucket_groups_duplicate_texts(self):
        records=[{'text':'The court scheduled 1 hearings today.','kind':'text','count':2,'context':'calendar'},
                 {'text':'The court scheduled 1 hearings today.','kind':'text','count':3},
                 {'text':'The court scheduled 2 hearings today.','kind':'text','count':4,'context':'docket'}]
        result=runtime_analysis.analyze(records,[])
        by_source={row['source']:row for row in result}
        self.assertEqual(set(by_source),{'The court scheduled 1 hearings today.','The court scheduled 2 hearings today.'})
        first=by_source['The court scheduled 1 hearings today.']
        self.assertEqual((first['kind'],first['count'],first['samples'],first['context'],first['members']),
                         ('suspect',5,['The court scheduled 1 hearings today.'],'calendar',['The court scheduled 1 hearings today.']))
        second=by_source['The court scheduled 2 hearings today.']
        self.assertEqual((second['kind'],second['count'],second['samples'],second['context']),
                         ('suspect',4,['The court scheduled 2 hearings today.'],'docket'))

    def test_verified_deadline_requires_known_translated_label(self):
        record={'kind':'text','text':'Discovery deadline 21d (2026-02-06)','count':1}
        entries=[{'id':'label','source':'Discovery deadline','translation':'证据开示期限'}]
        result=runtime_analysis.analyze([record],entries)
        self.assertEqual((result[0]['source'],result[0]['kind']),('Discovery deadline {0}d ({1})','template'))
        self.assertEqual(runtime_analysis.infer_types(result[0]['source'],result[0]['samples']),['number','date'])
        self.assertEqual(runtime_analysis.analyze([record],[])[0]['kind'],'suspect')

if __name__ == '__main__': unittest.main()
