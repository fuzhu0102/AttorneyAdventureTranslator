import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import backend


class SharedTranslationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'import.json'
        self.a, self.b, self.c = ('a' * 32, 'b' * 32, 'c' * 32)
        self.project = backend.Project.__new__(backend.Project)
        self.project.memory = Path(self.temp.name) / 'memory'
        self.project.target = 'zh-CN'
        self.project.scan = SimpleNamespace(fingerprint='test')
        self.project.unfinished_ids = set()
        self.project.entries = [dict(id=k, source=source, key=k, translation='', locked=False)
                                for k, source in [(self.a, 'Evidence {0}'), (self.b, 'Object'), (self.c, 'Witness')]]
        self.project.by_id = {entry['id']: entry for entry in self.project.entries}

    def pack(self, entries):
        return {'format': 'attorney-adventure-translations-v1', 'language': 'zh-CN', 'entries': entries}

    def run_import(self, obj):
        self.path.write_text(json.dumps(obj, ensure_ascii=True), encoding='utf-8')
        return self.project.import_memory(self.path)

    def test_fill_only_and_unknown(self):
        self.project.edit(self.b, '已有', False)
        self.project.edit(self.c, '锁定', True)
        rows = [{'id': self.a, 'translation': '证物 {0}'}, {'id': self.b, 'translation': '其他'},
                {'id': self.c, 'translation': '其他'}, {'id': 'd' * 32, 'translation': '未知'}]
        self.assertEqual(self.run_import(self.pack(rows)), 1)
        self.assertEqual([e['translation'] for e in self.project.entries], ['证物 {0}', '已有', '锁定'])

    def test_concurrent_database_update_and_pending_preserved(self):
        with self.project._database() as db:
            db.execute('INSERT INTO memory VALUES (?,?,?,?,?,?)', ('zh-CN', self.a, 'Evidence {0}', self.a, '新译文 {0}', 0))
            db.execute('INSERT INTO pending VALUES (?,?,?)', ('zh-CN', 'test', self.a))
        self.project.unfinished_ids.add(self.a)
        self.assertEqual(self.run_import(self.pack([{'id': self.a, 'translation': '旧译文 {0}'}])), 0)
        with self.project._database() as db:
            self.assertEqual(db.execute('SELECT translation FROM memory').fetchone()[0], '新译文 {0}')
            self.assertEqual(db.execute('SELECT count(*) FROM pending').fetchone()[0], 1)
        self.assertIn(self.a, self.project.unfinished_ids)

    def test_invalid_package_atomic(self):
        valid = {'id': self.a, 'translation': '证物 {0}'}
        bad = [self.pack([valid, valid]), self.pack([valid, {'id': self.b.upper(), 'translation': 'x'}]),
               self.pack([valid, {'id': self.b, 'translation': ''}]),
               self.pack([valid, {'id': self.a, 'translation': 'x'}]),
               self.pack([valid, {'id': self.b, 'translation': 'x', 'source': 'Object'}]),
               self.pack([{'id': self.a, 'translation': '缺少占位符'}]),
               dict(self.pack([valid]), extra=1), dict(self.pack([valid]), language='en'),
               dict(self.pack([valid]), format='unknown')]
        for obj in bad:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                self.run_import(obj)
            with self.project._database() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM memory').fetchone()[0], 0)

    def test_duplicate_json_field_rejected(self):
        self.path.write_text('{"format":"attorney-adventure-translations-v1","language":"zh-CN","entries":[],"entries":[]}', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.project.import_memory(self.path)

    def test_legacy_updates_unlocked_and_missing_source_does_not_become_shared(self):
        self.project.edit(self.b, '原译', False)
        self.assertEqual(self.run_import({'language': 'zh-CN', 'entries': [
            {'id': self.b, 'source': 'Object', 'translation': '新译'}]}), 1)
        self.assertEqual(self.project.by_id[self.b]['translation'], '新译')
        with self.assertRaises(ValueError):
            self.run_import({'language': 'zh-CN', 'entries': [{'id': self.a, 'translation': '证物 {0}'}]})

    def test_import_memory_enforces_size_limit_and_recursion_error(self):
        valid = self.pack([{'id': self.a, 'translation': '证物 {0}'}])
        with patch.object(backend, 'MAX_IMPORT_BYTES', 10):
            with self.assertRaisesRegex(ValueError, '格式不正确'):
                self.run_import(valid)
        with patch.object(backend.json, 'loads', side_effect=RecursionError):
            with self.assertRaisesRegex(ValueError, '格式不正确'):
                self.run_import(valid)

    def test_shared_pack_only_checks_written_rows_and_rejects_surrogates(self):
        self.project.by_id[self.b]['source'] = 'Evidence {0}'
        self.project.edit(self.b, '已有 {0}', False)
        self.project.by_id[self.c]['source'] = 'Evidence {0}'
        self.project.edit(self.c, '锁定 {0}', True)
        rows = [{'id': self.a, 'translation': '证物 {0}'},
                {'id': self.b, 'translation': '缺少占位符'},
                {'id': self.c, 'translation': '缺少占位符'}]
        self.assertEqual(self.run_import(self.pack(rows)), 1)
        self.assertEqual(self.project.by_id[self.b]['translation'], '已有 {0}')
        self.assertEqual(self.project.by_id[self.c]['translation'], '锁定 {0}')
        with self.assertRaisesRegex(ValueError, '格式不正确'):
            self.run_import(self.pack([{'id': self.a, 'translation': 'bad\ud800'}]))

    def test_legacy_pack_validates_entry_shapes(self):
        bad_objects = [
            {'language': 'zh-CN'},
            {'language': 'zh-CN', 'entries': {}},
            {'language': 'zh-CN', 'entries': [[]]},
            {'language': 'zh-CN', 'entries': [{'id': self.a, 'source': 'Evidence {0}', 'translation': 1}]},
            {'language': 'zh-CN', 'entries': [{'id': self.a, 'source': 1, 'translation': '证物 {0}'}]},
            {'language': 'zh-CN', 'entries': [{'id': 1, 'source': 'Evidence {0}', 'translation': '证物 {0}'}]},
            {'language': 'zh-CN', 'entries': [{'id': self.a, 'source': 'Evidence {0}', 'translation': 'bad\ud800'}]},
        ]
        for obj in bad_objects:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                self.run_import(obj)


if __name__ == '__main__':
    unittest.main()
