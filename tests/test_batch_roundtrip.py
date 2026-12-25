from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import backend


class BatchServer(BaseHTTPRequestHandler):
    calls = []
    requests = []
    create_fails = False

    def log_message(self, *args):
        pass

    def send(self, code, value):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(code)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        self.calls.append(('POST', self.path))
        if self.path == '/v1/files':
            message = BytesParser(policy=default).parsebytes(
                ('Content-Type: ' + self.headers['Content-Type'] + '\r\nMIME-Version: 1.0\r\n\r\n').encode() + body)
            data = next(part.get_payload(decode=True) for part in message.iter_parts() if part.get_filename())
            self.requests[:] = [json.loads(line) for line in data.splitlines()]
            self.send(200, {'id': 'file-input'})
        elif self.path == '/v1/batches':
            self.send(500 if self.create_fails else 200, {'id': 'batch-one'})
        else:
            self.send(404, {})

    def do_GET(self):
        self.calls.append(('GET', self.path))
        if self.path == '/v1/batches/batch-one':
            self.send(200, {'status': 'completed', 'output_file_id': 'file-output'})
        elif self.path == '/v1/files/file-output/content':
            output = []
            for request in self.requests:
                prompt = request['body']['messages'][-1]['content']
                rows = json.loads(prompt.split('待处理条目：', 1)[1])
                translations = [{'id': x['id'], 'translation': '译文-' + x['id']} for x in rows]
                content = json.dumps({'translations': translations}, ensure_ascii=False)
                response = {'choices': [{'finish_reason': 'stop', 'message': {'content': content}}]}
                output.append(json.dumps({'custom_id': request['custom_id'], 'response': {'status_code': 200, 'body': response}}, ensure_ascii=False))
            self.send(200, ('\n'.join(output) + '\n').encode())
        else:
            self.send(404, {})


class BatchRoundtripTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.folder = root / 'game'
        archive = self.folder / 'resources' / 'app.asar'
        archive.parent.mkdir(parents=True)
        archive.write_bytes(b'test archive')
        entries = [dict(id=k, key='ui.' + k, source=k, context='Court', placeholders=[]) for k in ('a', 'b')]
        def scan(folder):
            path = Path(folder) / 'resources' / 'app.asar'
            return SimpleNamespace(path=path, fingerprint=backend._sha(path), version='test', entries=entries)
        self.enterContext(patch.object(backend, 'DATA', root / 'private'))
        self.enterContext(patch.object(backend, 'game', SimpleNamespace(scan=scan)))
        BatchServer.calls = []
        BatchServer.requests = []
        BatchServer.create_fails = False
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), BatchServer)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.config = {'provider': 'Custom', 'api_key': 'test-key', 'base_url': f'http://127.0.0.1:{self.server.server_port}/v1', 'model': 'test-model', 'timeout': 2, 'batch_size': 2}

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def project(self):
        return backend.Project(str(self.folder), 'zh-CN')

    def run_batch(self, project):
        return project.batch_translate(self.config, False, Event(), lambda *_: None)

    def test_reopen_receive_and_preserve_manual_edit(self):
        project = self.project()
        self.run_batch(project)
        self.assertTrue(project.batch_pending())
        reopened = self.project()
        self.assertTrue(reopened.batch_pending())
        reopened.edit('a', '人工编辑', False)
        self.run_batch(reopened)
        self.assertFalse(reopened.batch_pending())
        checked = self.project()
        self.assertEqual(checked.by_id['a']['translation'], '人工编辑')
        self.assertEqual(checked.by_id['b']['translation'], '译文-b')
        self.assertEqual(BatchServer.calls.count(('POST', '/v1/batches')), 1)
        self.run_batch(checked)
        self.assertEqual(BatchServer.calls.count(('POST', '/v1/batches')), 1)

    def test_ambiguous_creation_is_not_submitted_again(self):
        BatchServer.create_fails = True
        with self.assertRaises(Exception):
            self.run_batch(self.project())
        self.assertTrue(self.project().batch_pending())
        BatchServer.create_fails = False
        with self.assertRaises(ValueError):
            self.run_batch(self.project())
        self.assertEqual(BatchServer.calls.count(('POST', '/v1/batches')), 1)
        self.assertEqual(BatchServer.calls.count(('POST', '/v1/files')), 1)


if __name__ == '__main__':
    unittest.main()
