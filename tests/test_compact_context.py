import json
import sqlite3
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

import backend
import engine


class CompactContextTests(unittest.TestCase):
    def run_text(self, entries, config=None, mode='context'):
        with patch.object(engine, 'DEFAULT_PROMPT', 'SCENE={scene}\nCTX={context}\nTEXT={text}'), \
             patch.object(engine.field_usage, 'describe', side_effect=lambda x: x.get('usage_example')):
            return engine._llm_text(entries, config or {}, 'zh-CN', mode)

    def context(self, result):
        return json.loads(result.split('\nCTX=',1)[1].split('\nTEXT=',1)[0])

    def test_groups_each_description_once_and_binds_to_ids(self):
        rows=[{'id':'a','source':'A {0}','key':'internal/raw/path','context':'Hearing',
               'context_kind':'ui','usage_example':'Action label'},
              {'id':'b','source':'B','key':'internal/other','context':'Hearing',
               'context_kind':'ui','usage_example':'Different role'},
              {'id':'c','source':'C','context':'Other','context_kind':'sequence','usage_example':'Action label'}]
        result=self.run_text(rows)
        ctx=self.context(result)
        self.assertEqual(result.count('Hearing'),1)
        self.assertEqual(result.count('Action label'),1)
        self.assertNotIn('internal/raw/path',result)
        self.assertTrue(any(g.get('scene')=='Hearing' and g.get('ids')==['a','b'] for g in ctx['groups']))
        self.assertTrue(any(g.get('usage')=='Action label' and g.get('ids')==['a','c'] for g in ctx['groups']))
        self.assertIn('same interface; not a conversation',result)
        self.assertIn('ordered sequence',result)
        self.assertIn('"placeholders": ["{0}"]',result)

    def test_single_and_missing_context_and_neighbor_binding(self):
        one={'id':'a','source':'A','scene':'Hearing','context_kind':'case','usage_example':'A label'}
        result=self.run_text([one])
        self.assertIn('CTX=未提供',result)
        self.assertEqual(json.loads(result.split('\nTEXT=',1)[1]),[{'id':'a','source':'A','scene':'Hearing','relation':'same case','usage':'A label'}])
        result=self.run_text([{'id':'a','source':'A'}],mode='quick')
        self.assertIn('CTX=未提供',result)
        neighbors={'batch_context':[{'id':'a','before':[{'source':'Before','context':'Hearing'}],'after':[]}]}
        result=self.run_text([one],neighbors)
        self.assertEqual(json.loads(result.split('\nTEXT=',1)[1])[0]['before'],[1])
        self.assertEqual(result.count('"source":"Before"'),1)

    def test_custom_template_keeps_original_context_contract(self):
        row={'id':'a','source':'A','key':'renderer/private/path','context':'Room','scene':'Scene'}
        result=self.run_text([row],{'prompt':'Custom {scene}|{context}|{text}'})
        self.assertIn('Custom Scene|',result)
        self.assertIn('"key": "renderer/private/path"',result)
        self.assertIn('"context": "Room"',result)
        self.assertNotIn('"groups"',result)

    def test_builtin_plus_one_character_is_custom(self):
        row={'id':'a','source':'A','key':'internal/raw/path','context':'Room'}
        config={'prompt':'SCENE={scene}\nCTX={context}\nTEXT={text} '}
        result=self.run_text([row],config)
        self.assertIn('internal/raw/path',result)

    def test_shared_scene_is_explicitly_an_example(self):
        row={'id':'a','source':'Open','context':'One screen','context_kind':'shared'}
        result=self.run_text([row])
        self.assertIn('any scene shown is one example, use a shared meaning',result)
        self.assertIn('One screen',result)

    def test_related_deduplicated_and_never_added_to_targets(self):
        rows=[{'id':'a','source':'Target A','context':'Court'},
              {'id':'b','source':'Target B','context':'Court'}]
        cfg={'batch_context':[{'id':'a','before':[],'after':[],
                               'related':[{'source':'Shared reference','context':'Court'}]},
                              {'id':'b','before':[],'after':[],
                               'related':[{'source':'Shared reference','context':'Court'}]}]}
        result=self.run_text(rows,cfg)
        self.assertEqual(result.count('"source":"Shared reference"'),1)
        target_json=json.loads(result.split('\nTEXT=',1)[1])
        self.assertEqual([row['id'] for row in target_json],['a','b'])
        self.assertEqual([row['related'] for row in target_json],[[1],[1]])
        self.assertTrue(all(row['source']!='Shared reference' for row in target_json))

    def test_related_contributes_to_batch_budget_and_review_count(self):
        items=[{'id':'a','source':'A','context':'Court'}, {'id':'b','source':'B','context':'Court'}]
        def windows(scan, entries, depth):
            return [{'id':entry['id'],'before':[],'after':[],
                     'related':[{'source':entry['id']*17000,'context':'Court'}]} for entry in entries]
        with patch.object(backend.game,'batch_context',windows):
            batches=list(backend._translation_batches(None,items,{'mode':'context','context_depth':1,'batch_size':20}))
        self.assertEqual([len(batch) for batch,_ in batches],[1,1])

        project=object.__new__(backend.Project)
        project.target='zh-CN'
        project.scan=SimpleNamespace(fingerprint='version')
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE reviews(lang TEXT, version TEXT, id TEXT, baseline TEXT, status TEXT, proposed TEXT, reason TEXT, context_count INTEGER)')
        db.execute("INSERT INTO reviews VALUES('zh-CN','version','a','原译','queued','','',0)")
        @contextmanager
        def database():
            with db: yield db
        project._database=database
        project._review_count=lambda unused: 0
        settings={'batch_context':[{'related':[{'source':'Reference','context':'Court'}]}]}
        project._save_reviews([{'id':'a','source':'A','context':'Court','translation':'原译'}],
                              {'a':{'translation':'新译','reason':'修正'}},settings)
        self.assertEqual(db.execute('SELECT context_count FROM reviews').fetchone()[0],1)


if __name__=='__main__': unittest.main()
