import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

import backend
import engine
import run_log


SECRET = 'TEST_PASSWORD_NEVER_RECORD_8274'
URL = 'https://private.invalid/test-secret-8274'
SOURCE = 'Private source text never save 8274'


class LogPrivacyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.enterContext(patch.object(run_log, 'directory', return_value=self.root / 'logs'))

    def records(self):
        path = self.root / 'logs' / 'application.log'
        return [json.loads(line) for line in path.read_text(encoding='utf8').splitlines()] if path.exists() else []

    def assert_private(self):
        content = run_log.recent()
        for value in (SECRET, URL, SOURCE):
            self.assertNotIn(value, content)

    def run_batch(self, action, *, review=False, count=1):
        batch = [{'id': str(i), 'source': SOURCE, 'placeholders': []} for i in range(count)]
        return backend._run_batches(iter([(batch, {})]), action,
                                    lambda rows, accepted, settings: len(rows), {}, threading.Event(),
                                    lambda *args: None, total=count, review=review)

    def test_enum_whitelist_drops_private_fields_and_values(self):
        run_log.write('batch_end', operation='translate', status='error', error='timeout', count=1)
        run_log.write('batch_end', operation='translate', status='error', error=SECRET)
        run_log.write('batch_end', operation='translate', status='error', error='other', source=SOURCE)
        run_log.write(URL, operation='translate')
        records = self.records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['error'], 'timeout')
        self.assert_private()

    def test_exception_classification_never_emits_raw_exception(self):
        for error, category in [(TimeoutError(SECRET + URL), 'timeout'),
                                (engine.TranslationError('HTTP 429 '+SECRET+' '+URL), 'http'),
                                (RuntimeError(SECRET+' '+URL+' '+SOURCE), 'other')]:
            run_log.write('batch_end', operation='translate', status='error', error=run_log.classify(error))
            self.assertEqual(self.records()[-1]['error'], category)
        self.assert_private()

    def test_broken_exception_string_never_interrupts_classification(self):
        class BrokenException(Exception):
            def __str__(self):
                raise RuntimeError(SECRET)
        self.assertEqual(run_log.classify(BrokenException()), 'other')
        self.assert_private()

    def test_ordinary_and_review_failures_are_distinct_and_redacted(self):
        def fail_timeout(batch, settings): raise TimeoutError(SECRET+' '+URL+' '+SOURCE)
        def fail_429(batch, settings): raise engine.TranslationError('HTTP 429 '+SECRET+' '+URL+' '+SOURCE)
        self.run_batch(fail_timeout)
        self.run_batch(fail_429, review=True)
        rows = self.records()
        self.assertTrue(any(x.get('operation') == 'translate' and x.get('error') == 'timeout' for x in rows))
        self.assertTrue(any(x.get('operation') == 'review' and x.get('error') == 'http' for x in rows))
        self.assert_private()

    def test_actual_http_429_mapping_without_network(self):
        error = HTTPError(URL, 429, SECRET, {}, None)
        transport = engine._http_error(error)
        def action(batch, settings):
            return engine._request_json('Custom', URL, {}, {'retries': 0}, threading.Event(), {'text': SOURCE})
        with patch.object(engine, '_request_once', side_effect=transport) as request:
            self.run_batch(action)
        self.assertEqual(request.call_count, 1)
        self.assertTrue(any(row.get('event') == 'batch_end' and row.get('error') == 'http' and row.get('http_status') == 429 for row in self.records()))
        self.assert_private()

    def test_retry_records_http_category_and_status_without_payload(self):
        transport = engine._http_error(HTTPError(URL, 429, SECRET, {}, None))
        cancel = threading.Event()
        with patch.object(cancel, 'wait', return_value=False), patch.object(engine, '_request_once', side_effect=[transport, {'ok': True}]):
            self.assertEqual(engine._request_json('Custom', URL, {}, {'retries': 1}, cancel, {'text': SOURCE}), {'ok': True})
        retry = next(row for row in self.records() if row['event'] == 'http_retry')
        self.assertEqual(retry['error'], 'http')
        self.assertEqual(retry.get('http_status'), 429)
        self.assert_private()

    def test_partial_rejection_does_not_log_payload(self):
        def partial(batch, settings):
            return engine.BatchResult({batch[0]['id']: '译文'} if len(batch)>1 else {},
                                      {e['id']: SECRET+' '+URL+' '+SOURCE for e in batch[1:] if len(batch)>1}
                                      if len(batch)>1 else {batch[0]['id']: SECRET})
        self.run_batch(partial, count=2)
        self.assertTrue(any(x.get('rejected', 0) > 0 for x in self.records()))
        self.assert_private()

    def test_unwritable_log_does_not_interrupt_translation(self):
        with patch.object(run_log, 'directory', side_effect=PermissionError(SECRET+' '+URL)):
            result = self.run_batch(lambda batch, settings: {row['id']:'译文' for row in batch})
        self.assertIn('1/1', result)
        self.assert_private()

if __name__ == '__main__':
    unittest.main()
