import json
import unittest
from unittest.mock import patch

import batch_api
import engine


class BatchEndpointTests(unittest.TestCase):
    def setUp(self):
        self.config = {'provider': 'Custom', 'api_key': 'test-key',
                       'base_url': 'https://live.example/v1',
                       'batch_base_url': 'https://batch.example/v1/', 'timeout': 2}

    def test_empty_endpoint_keeps_live_address_and_openai_default(self):
        cfg = dict(self.config, batch_base_url='')
        self.assertEqual(batch_api.batch_base_url(cfg), 'https://live.example/v1')
        self.assertEqual(batch_api.batch_base_url({'provider': 'OpenAI', 'api_key': 'test-key'}),
                         'https://api.openai.com/v1')

    def test_all_protocol_calls_use_one_separate_root(self):
        api = batch_api.BatchAPI(self.config)
        self.assertEqual(api.base_url, 'https://batch.example/v1')
        self.assertEqual(engine._llm_connection('Custom', self.config)[0], 'https://live.example/v1')
        calls = []

        def request(path, data=None, content_type=None, cancel=None):
            calls.append((api.base_url + path, data))
            if path == '/files':
                return b'{"id":"file-1"}'
            if path == '/batches':
                return b'{"id":"batch-1"}'
            if path.startswith('/batches/'):
                return b'{"status":"completed"}'
            return b'{"custom_id":"row"}\n'

        with patch.object(api, '_request', side_effect=request):
            self.assertEqual(api.upload(b'{}\n'), 'file-1')
            self.assertEqual(api.create('file-1'), 'batch-1')
            self.assertEqual(api.retrieve('batch-1')['status'], 'completed')
            self.assertEqual(api.download('file-1'), b'{"custom_id":"row"}\n')
        self.assertEqual([x[0] for x in calls], [
            'https://batch.example/v1/files', 'https://batch.example/v1/batches',
            'https://batch.example/v1/batches/batch-1', 'https://batch.example/v1/files/file-1/content'])
        self.assertEqual(json.loads(calls[1][1])['endpoint'], '/v1/chat/completions')

    def test_independent_root_is_not_auto_appended_with_v1(self):
        self.assertEqual(batch_api.batch_base_url(dict(self.config, batch_base_url='https://batch.example')),
                         'https://batch.example')

    def test_official_credentials_cannot_be_sent_to_a_custom_batch_url(self):
        with self.assertRaises(engine.TranslationError) as caught:
            batch_api.BatchAPI({'provider': 'OpenAI', 'api_key': 'test-secret',
                                'batch_base_url': 'https://other.example/v1'})
        self.assertNotIn('test-secret', str(caught.exception))

    def test_invalid_endpoints_and_remote_plaintext_are_rejected(self):
        invalid = ['https://user:pass@example.com/v1', 'https://example.com/v1?key=secret',
                   'https://example.com/v1#token', 'https://example.com/v1/chat/completions',
                   'https://example.com/v1/files', 'https://example.com/v1/batches/id',
                   'http://example.com/v1', 'https://example.com/\\bad', 'not a url']
        for address in invalid:
            with self.subTest(address=address), self.assertRaises(engine.TranslationError) as caught:
                batch_api.batch_base_url(dict(self.config, batch_base_url=address))
            self.assertNotIn('test-key', str(caught.exception))

    def test_non_string_endpoint_is_rejected(self):
        with self.assertRaises(engine.TranslationError):
            batch_api.batch_base_url(dict(self.config, batch_base_url=42))


if __name__ == '__main__':
    unittest.main()
