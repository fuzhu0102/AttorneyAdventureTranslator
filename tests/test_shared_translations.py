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
        self.project.version = '0.7.3'
        self.project.scan = SimpleNamespace(fingerprint='test')
        self.project.unfinished_ids = set()
        self.project.entries = [dict(id=k, source=source, key=k, context='', translation='', locked=False)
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

    def test_v2_rejects_invalid_unicode_before_preview(self):
        pack = {'format': 'attorney-adventure-translations-v2', 'language': 'zh-CN',
                'revision': 'zh-CN-r1', 'entries': [{'id': self.a, 'translation': '证物 {0}\ud800'}]}
        with self.assertRaisesRegex(ValueError, '格式不正确'):
            self.run_import(pack)

    def test_v2_upgrade_manual_conflict_and_downgrade(self):
        def v2(rev, text):
            return {'format': 'attorney-adventure-translations-v2', 'language': 'zh-CN',
                    'revision': f'zh-CN-r{rev}', 'entries': [{'id': self.a, 'translation': text}]}
        self.assertEqual(self.run_import(v2(1, '旧 {0}')), 1)
        self.path.write_text(json.dumps(v2(2, '新 {0}')), encoding='utf-8')
        preview = self.project.preview_shared_update(self.path)
        self.assertEqual(preview['update_count'], 1)
        self.assertEqual(self.project.import_memory(self.path), 0)
        self.assertEqual(self.project.import_memory(self.path, expected_package_sha256=preview['package_sha256'], allow_updates=True, expected_preview_sha256=preview['preview_sha256']), 1)
        self.assertEqual(self.run_import(v2(1, '旧 {0}')), 0)
        self.project.edit(self.a, '手改 {0}', False)
        self.path.write_text(json.dumps(v2(3, '再更新 {0}')), encoding='utf-8')
        self.assertEqual(self.project.preview_shared_update(self.path)['conflict_count'], 1)

    def test_v2_migration_and_preview_binding(self):
        import hashlib
        self.project.edit(self.a, '旧 {0}', False)
        obj = {'format': 'attorney-adventure-translations-v2', 'language': 'zh-CN', 'revision': 'zh-CN-r2',
               'entries': [{'id': self.a, 'translation': '新 {0}',
                            'previous_sha256': hashlib.sha256('旧 {0}'.encode()).hexdigest()}]}
        self.path.write_text(json.dumps(obj), encoding='utf-8')
        preview = self.project.preview_shared_update(self.path)
        self.assertTrue(preview['examples'][0]['inferred'])
        self.project.edit(self.a, '手改 {0}', False)
        with self.assertRaises(ValueError):
            self.project.import_memory(self.path, expected_package_sha256=preview['package_sha256'], allow_updates=True, expected_preview_sha256=preview['preview_sha256'])
        self.path.write_text(json.dumps({'language': 'zh-CN', 'entries': []}), encoding='utf-8')
        with self.assertRaises(ValueError):
            self.project.import_memory(self.path, expected_package_sha256=preview['package_sha256'])

    def test_v2_migration_success_lock_and_fill_only(self):
        import hashlib
        self.project.edit(self.a, '旧 {0}', False)
        self.project.edit(self.b, '锁定', True)
        obj = {'format': 'attorney-adventure-translations-v2', 'language': 'zh-CN', 'revision': 'zh-CN-r2',
               'entries': [{'id': self.a, 'translation': '新 {0}', 'previous_sha256': hashlib.sha256('旧 {0}'.encode()).hexdigest()},
                           {'id': self.b, 'translation': '替换'}, {'id': self.c, 'translation': '证人'}]}
        self.path.write_text(json.dumps(obj), encoding='utf-8')
        preview = self.project.preview_shared_update(self.path)
        self.assertEqual((preview['update_count'], preview['locked_count'], preview['fill_count']), (1, 1, 1))
        self.assertEqual(self.project.import_memory(self.path, expected_package_sha256=preview['package_sha256']), 1)
        preview = self.project.preview_shared_update(self.path)
        self.assertEqual(self.project.import_memory(self.path, expected_package_sha256=preview['package_sha256'],
                         expected_preview_sha256=preview['preview_sha256'], allow_updates=True), 1)
        self.assertEqual([x['translation'] for x in self.project.entries], ['新 {0}', '锁定', '证人'])
        with self.project._database() as db:
            self.assertEqual(db.execute('SELECT translation,revision FROM shared_baseline WHERE id=?', (self.a,)).fetchone(), ('新 {0}', 2))

    def test_v2_invalid_and_oversized_revision_are_atomic(self):
        base = {'format': 'attorney-adventure-translations-v2', 'language': 'zh-CN', 'revision': 'zh-CN-r2',
                'entries': [{'id': self.a, 'translation': '证物 {0}'}]}
        variants = [dict(base, revision='zh-CN-r9223372036854775808'),
                    dict(base, revision='zh-CN-r' + '9' * 5000),
                    dict(base, entries=base['entries'] * 2),
                    dict(base, entries=[{'id': self.a, 'translation': '证物'}]),
                    dict(base, entries=[{'id': self.a, 'translation': '证物 {0}', 'extra': 1}])]
        for obj in variants:
            with self.subTest(revision=obj['revision'][:30]), self.assertRaises(ValueError):
                self.run_import(obj)
            with self.project._database() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM memory').fetchone()[0], 0)

    def test_version_mismatch_only_fills(self):
        self.run_import(self.pack([{'id': self.a, 'translation': '旧 {0}'}]))
        obj = {'format': 'attorney-adventure-translations-v2', 'language': 'zh-CN', 'revision': 'zh-CN-r2',
               'game_version': '0.7.4', 'release_date': '2026-12-27',
               'entries': [{'id': self.a, 'translation': '新 {0}'}, {'id': self.b, 'translation': '物体'}]}
        self.path.write_text(json.dumps(obj), encoding='utf-8')
        preview = self.project.preview_shared_update(self.path)
        self.assertTrue(preview['version_mismatch'])
        self.assertEqual((preview['game_version'], preview['release_date'], preview['revision']), ('0.7.4', '2026-12-27', 'zh-CN-r2'))
        self.assertEqual((preview['conflict_count'], preview['fill_count']), (1, 1))
        self.assertEqual(self.project.import_memory(self.path, expected_package_sha256=preview['package_sha256'],
                         expected_preview_sha256=preview['preview_sha256'], allow_updates=True), 1)
        self.assertEqual(self.project.by_id[self.a]['translation'], '旧 {0}')
        self.assertEqual(self.project.by_id[self.b]['translation'], '物体')
        for change in ({'release_date': '2026-02-30'}, {'release_date': '20261227'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_import(dict(obj, **change))
        del obj['release_date']
        with self.assertRaises(ValueError):
            self.run_import(obj)

    def test_memory_filename_and_export_metadata(self):
        from datetime import date
        self.assertEqual(self.project.memory_filename(date(2026, 12, 27)), 'zh-CN0.7.3(261227).json')
        self.project.version = '../unsafe/path'
        self.assertNotIn('/', self.project.memory_filename(date(2026, 12, 27)))
        self.project.version = '0.7.3'
        self.project.folder = Path(self.temp.name) / 'game'
        self.project.edit(self.a, '证物 {0}', False)
        self.project.export_memory(self.path)
        obj = json.loads(self.path.read_text(encoding='utf-8-sig'))
        self.assertEqual(obj['game_version'], '0.7.3')
        self.assertEqual(obj['export_date'], date.today().isoformat())
        self.assertEqual(self.project.import_memory(self.path), 1)


if __name__ == '__main__':
    unittest.main()
