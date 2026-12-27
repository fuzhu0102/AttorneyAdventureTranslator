import json
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from unittest.mock import patch

import backend
import batch_jobs
import engine


class FakeProject:
    def __init__(self, root):
        self.target = 'zh-CN'
        self.scan = type('Scan', (), {'fingerprint': 'version'})()
        self._review_key = (self.target, self.scan.fingerprint)
        self.path = str(Path(root) / 'test.db')
        self.entries = [{'id': str(i), 'source': f'hello {i}', 'translation': '', 'locked': False, 'key': str(i), 'context': ''} for i in range(2)]
        self.by_id = {x['id']: x for x in self.entries}
        self.unfinished_ids = set()
        with self._database() as db:
            db.execute('CREATE TABLE batch_jobs (lang,version,address,provider,batch_id,payload,PRIMARY KEY(lang,version))')
            db.execute('CREATE TABLE pending (lang,version,id,PRIMARY KEY(lang,version,id))')
            db.execute('CREATE TABLE memory (lang,id,source,hint,translation,locked,PRIMARY KEY(lang,id))')

    @contextmanager
    def _database(self):
        db = sqlite3.connect(self.path)
        try:
            with db:
                yield db
        finally:
            db.close()


class FakeAPI:
    def __init__(self, config):
        pass
    def upload(self, data, cancel=None):
        self.__class__.requests = [json.loads(x) for x in data.splitlines()]
        return 'file'
    def create(self, file_id, cancel=None):
        return 'batch'
    def retrieve(self, batch_id, cancel=None):
        return {'status': 'completed', 'output_file_id': 'output'}
    def download(self, file_id, cancel=None):
        lines = []
        for req in reversed(self.requests):
            cid = req['custom_id']
            # The source group is one row per request in this test.
            idx = self.requests.index(req)
            body = {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps({'translations': [{'id': str(idx), 'translation': f'译文{idx}'}]})}}]}
            lines.append(json.dumps({'custom_id': cid, 'response': {'status_code': 200, 'body': body}}))
        return '\n'.join(lines).encode()


class BatchJobsTests(unittest.TestCase):
    def setUp(self):
        import backend
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(backend, 'DATA', Path(temp.name)))

    def test_submit_recover_and_preserve_external_edit(self):
        with tempfile.TemporaryDirectory() as root, patch.object(batch_jobs, 'BatchAPI', FakeAPI):
            p = FakeProject(root)
            config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test', 'batch_size': 1}
            run = lambda: batch_jobs.run(p, config, False, Event(), lambda *args: None)
            self.assertIn('已提交', run())
            self.assertTrue(batch_jobs.pending(p))
            with p._database() as db:
                db.execute('INSERT INTO memory VALUES (?,?,?,?,?,?)', (p.target, '0', 'hello 0', '0', '人工修改', 0))
            self.assertIn('1/2', run())
            with p._database() as db:
                self.assertEqual(db.execute('SELECT translation FROM memory WHERE id=?', ('0',)).fetchone()[0], '人工修改')
                self.assertEqual(db.execute('SELECT translation FROM memory WHERE id=?', ('1',)).fetchone()[0], '译文1')
            self.assertFalse(batch_jobs.pending(p))

    def test_cancel_after_upload_does_not_create_or_queue(self):
        cancel = Event()
        class CancelUpload(FakeAPI):
            def upload(self, data, cancel=None):
                cancel.set()
                return 'file'
            def create(self, file_id, cancel=None):
                raise AssertionError('should not create')
        with tempfile.TemporaryDirectory() as root, patch.object(batch_jobs, 'BatchAPI', CancelUpload):
            p = FakeProject(root)
            config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test'}
            self.assertIn('取消', batch_jobs.run(p, config, True, cancel, lambda *args: None))
            self.assertFalse(batch_jobs.pending(p))
            with p._database() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM pending').fetchone()[0], 0)
            self.assertFalse(p.unfinished_ids)

    def test_invalid_rows_do_not_block_valid_rows(self):
        class InvalidOutput(FakeAPI):
            def download(self, file_id, cancel=None):
                lines = [json.dumps({'custom_id': []})]
                for idx, req in enumerate(self.requests):
                    value = 'bad\ud800' if idx == 0 else '有效译文'
                    body = {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(
                        {'translations': [{'id': str(idx), 'translation': value}]})}}]}
                    lines.append(json.dumps({'custom_id': req['custom_id'],
                                             'response': {'status_code': 200, 'body': body}}))
                return '\n'.join(lines).encode()
        with tempfile.TemporaryDirectory() as root, patch.object(batch_jobs, 'BatchAPI', InvalidOutput):
            p = FakeProject(root)
            config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test', 'batch_size': 1}
            run = lambda: batch_jobs.run(p, config, False, Event(), lambda *args: None)
            run()
            self.assertIn('1/2', run())
            with p._database() as db:
                self.assertEqual(db.execute('SELECT id FROM memory').fetchall(), [('1',)])

    def test_failed_create_is_not_repeated(self):
        class Ambiguous(FakeAPI):
            def create(self, file_id, cancel=None):
                raise OSError('connection lost')
        with tempfile.TemporaryDirectory() as root, patch.object(batch_jobs, 'BatchAPI', Ambiguous):
            p = FakeProject(root)
            config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test'}
            with self.assertRaises(OSError):
                batch_jobs.run(p, config, False, Event(), lambda *args: None)
            with self.assertRaisesRegex(ValueError, '无法确认'):
                batch_jobs.run(p, config, False, Event(), lambda *args: None)

    def test_invalid_timeout_fails_before_creating_reservation(self):
        with tempfile.TemporaryDirectory() as root:
            p = FakeProject(root)
            config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test', 'timeout': 0.01}
            with self.assertRaisesRegex(engine.TranslationError, '超时秒数'):
                batch_jobs.run(p, config, False, Event(), lambda *args: None)
            with p._database() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM batch_jobs').fetchone()[0], 0)
                self.assertEqual(db.execute('SELECT count(*) FROM pending').fetchone()[0], 0)

    def test_heavy_preparation_happens_outside_write_transaction(self):
        probes = []
        with tempfile.TemporaryDirectory() as root, patch.object(batch_jobs, 'BatchAPI', FakeAPI):
            p = FakeProject(root)
            real_batches = backend._translation_batches

            def probe():
                connection = sqlite3.connect(p.path, timeout=0.2)
                try:
                    connection.execute('BEGIN IMMEDIATE')
                    connection.rollback()
                finally:
                    connection.close()
                probes.append(True)

            def slow_batches(*args, **kwargs):
                probe()
                yield from real_batches(*args, **kwargs)

            real_dumps = json.dumps
            first = [True]

            def guarded_dumps(*args, **kwargs):
                if first[0]:
                    first[0] = False
                    probe()
                return real_dumps(*args, **kwargs)

            config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test', 'batch_size': 1}
            with patch.object(backend, '_translation_batches', slow_batches), \
                    patch.object(batch_jobs.json, 'dumps', guarded_dumps):
                result = batch_jobs.run(p, config, False, Event(), lambda *args: None)
            self.assertIn('已提交', result)
            self.assertEqual(len(probes), 2)

    def test_progress_error_clears_pending_reservation(self):
        def progress(*args):
            raise RuntimeError('progress failed')

        with tempfile.TemporaryDirectory() as root, patch.object(batch_jobs, 'BatchAPI', FakeAPI):
            p = FakeProject(root)
            config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test'}
            with self.assertRaisesRegex(RuntimeError, 'progress failed'):
                batch_jobs.run(p, config, False, Event(), progress)
            self.assertFalse(batch_jobs.pending(p))
            with p._database() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM pending').fetchone()[0], 0)
            self.assertFalse(p.unfinished_ids)

    def test_cancel_is_forwarded_to_all_api_calls(self):
        calls = []

        class RecordingAPI(FakeAPI):
            def upload(self, data, cancel=None):
                calls.append(('upload', cancel))
                return super().upload(data, cancel=cancel)
            def create(self, file_id, cancel=None):
                calls.append(('create', cancel))
                return super().create(file_id, cancel=cancel)
            def retrieve(self, batch_id, cancel=None):
                calls.append(('retrieve', cancel))
                return super().retrieve(batch_id, cancel=cancel)
            def download(self, file_id, cancel=None):
                calls.append(('download', cancel))
                return super().download(file_id, cancel=cancel)

        with tempfile.TemporaryDirectory() as root, patch.object(batch_jobs, 'BatchAPI', RecordingAPI):
            p = FakeProject(root)
            config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test', 'batch_size': 1}
            submit_cancel = Event()
            poll_cancel = Event()
            batch_jobs.run(p, config, False, submit_cancel, lambda *args: None)
            batch_jobs.run(p, config, False, poll_cancel, lambda *args: None)
        self.assertEqual(calls, [('upload', submit_cancel), ('create', submit_cancel),
                                 ('retrieve', poll_cancel), ('download', poll_cancel)])

    def test_deeply_nested_remote_json_line_does_not_abort_check(self):
        class DeepInvalid(FakeAPI):
            def download(self, file_id, cancel=None):
                valid = super().download(file_id, cancel=cancel)
                return b'[' * 2000 + b']' * 2000 + b'\n' + valid

        with tempfile.TemporaryDirectory() as root, patch.object(batch_jobs, 'BatchAPI', DeepInvalid):
            p = FakeProject(root)
            config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test', 'batch_size': 1}
            run = lambda: batch_jobs.run(p, config, False, Event(), lambda *args: None)
            run()
            self.assertIn('2/2', run())
            with p._database() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM memory').fetchone()[0], 2)

if __name__ == '__main__':
    unittest.main()
