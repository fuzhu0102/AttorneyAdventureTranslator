import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from batch_api import BatchAPI
from engine import TranslationError


class Handler(BaseHTTPRequestHandler):
    calls = []
    redirect = False

    def log_message(self, *args):
        pass

    def _handle(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self.calls.append((self.command, self.path, dict(self.headers), body))
        if self.redirect:
            self.send_response(307)
            self.send_header("Location", "http://127.0.0.1:1/stolen")
            self.end_headers()
            return
        if self.path == "/v1/files":
            response = b'{"id":"file-test"}'
        elif self.path == "/v1/batches" and self.command == "POST":
            response = b'{"id":"batch-test"}'
        elif self.path == "/v1/batches/batch-test":
            response = b'{"status":"completed","output_file_id":"file-out","error_file_id":"file-errors"}'
        else:
            response = b'{"custom_id":"one"}\n'
        self.send_response(200)
        self.end_headers()
        self.wfile.write(response)

    do_GET = _handle
    do_POST = _handle


class BatchAPITests(unittest.TestCase):
    def setUp(self):
        Handler.calls = []
        Handler.redirect = False
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.api = BatchAPI({"provider": "Custom", "api_key": "fake-secret", "base_url": f"http://127.0.0.1:{self.server.server_port}/v1", "timeout": 2})

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_full_protocol(self):
        data = b'{"custom_id":"one"}\n'
        self.assertEqual(self.api.upload(data), "file-test")
        self.assertEqual(self.api.create("file-test"), "batch-test")
        self.assertEqual(self.api.retrieve("batch-test")["error_file_id"], "file-errors")
        self.assertEqual(self.api.download("file-out"), data)
        self.assertEqual(self.api.download("file-errors"), data)
        upload = Handler.calls[0]
        self.assertIn('multipart/form-data; boundary=', upload[2]['Content-Type'])
        self.assertIn(b'name="purpose"\r\n\r\nbatch', upload[3])
        self.assertIn(b'filename="batch.jsonl"', upload[3])
        self.assertIn(data, upload[3])
        self.assertEqual(upload[2]['Authorization'], 'Bearer fake-secret')
        self.assertEqual(json.loads(Handler.calls[1][3]), {"input_file_id": "file-test", "endpoint": "/v1/chat/completions", "completion_window": "24h"})
        self.assertEqual(Handler.calls[-1][1], '/v1/files/file-errors/content')

    def test_redirect_is_not_followed_or_retried(self):
        Handler.redirect = True
        with self.assertRaises(TranslationError) as error:
            self.api.create("file-test")
        self.assertNotIn("fake-secret", str(error.exception))
        self.assertEqual(len(Handler.calls), 1)

    def test_rejects_untrusted_identifier_and_insecure_remote(self):
        with self.assertRaises(TranslationError):
            self.api.download("../secret")
        with self.assertRaises(TranslationError):
            BatchAPI({"provider":"Custom", "api_key":"fake-secret", "base_url":"http://example.test/v1"})
        self.assertFalse(Handler.calls)


if __name__ == "__main__":
    unittest.main()
