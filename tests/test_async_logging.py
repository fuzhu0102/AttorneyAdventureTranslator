import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import batch_jobs
import engine
import run_log
from test_batch_jobs import FakeAPI, FakeProject


class AsyncLoggingTests(unittest.TestCase):
    def test_retry_logs_only_classification_and_continues_if_log_fails(self):
        error = engine._TransportError('secret raw URL and text', retryable=True)
        config = {'retries': 1, 'timeout': 1}
        with patch.object(engine, '_request_once', side_effect=[error, {'ok': True}]), \
             patch.object(run_log, 'write', side_effect=OSError('log unavailable')) as log, \
             patch.object(run_log, 'current_batch', return_value=None):
            self.assertEqual(engine._request_json('Custom', 'https://example.test', {}, config, Event()), {'ok': True})
        self.assertEqual(log.call_args.args, ('http_retry',))
        self.assertEqual(log.call_args.kwargs, {'attempt': 1, 'error': 'other'})

    def test_submit_and_poll_counts_and_no_sensitive_fields(self):
        with tempfile.TemporaryDirectory() as root, patch.object(batch_jobs, 'BatchAPI', FakeAPI), \
             patch.object(run_log, 'write') as log:
            project = FakeProject(root)
            config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test', 'batch_size': 1}
            for _ in range(2):
                batch_jobs.run(project, config, False, Event(), lambda *args: None)
        calls = [(x.args[0], x.kwargs) for x in log.call_args_list]
        self.assertEqual(calls, [
            ('async_start', {'operation': 'submit'}),
            ('async_end', {'operation': 'submit', 'status': 'ok', 'count': 2}),
            ('async_start', {'operation': 'poll'}),
            ('async_end', {'operation': 'poll', 'status': 'ok', 'count': 2, 'accepted': 2, 'rejected': 0}),
        ])

    def test_http_retry_only_emits_valid_status_and_category(self):
        error = engine._TransportError('HTTP 429 secret https://example.test', retryable=True)
        with patch.object(engine, '_request_once', side_effect=[error, {}]), \
             patch.object(run_log, 'write') as log, patch.object(run_log, 'current_batch', return_value=None):
            engine._request_json('Custom', 'https://example.test', {}, {'retries': 1, 'timeout': 1}, Event())
        self.assertEqual(log.call_args.kwargs, {'attempt': 1, 'error': 'http', 'http_status': 429})

    def test_batch_exception_is_classified_without_exception_text(self):
        with tempfile.TemporaryDirectory() as root, patch.object(run_log, 'write') as log, \
             patch.object(batch_jobs, '_run', side_effect=TimeoutError('secret text')):
            with self.assertRaises(TimeoutError):
                batch_jobs.run(FakeProject(root), {}, False, Event(), lambda *args: None)
        self.assertEqual(log.call_args.kwargs, {'operation': 'submit', 'status': 'error', 'error': 'timeout'})

    def test_batch_cancellation_is_logged_as_cancelled(self):
        with tempfile.TemporaryDirectory() as root, patch.object(run_log, 'write') as log, \
             patch.object(batch_jobs, '_run', side_effect=engine.CancelledError('cancelled')):
            with self.assertRaises(engine.CancelledError):
                batch_jobs.run(FakeProject(root), {}, False, Event(), lambda *args: None)
        self.assertEqual(log.call_args.kwargs,
                         {'operation': 'submit', 'status': 'cancelled', 'error': 'none'})

    def test_classifier_failure_preserves_original_batch_exception(self):
        with tempfile.TemporaryDirectory() as root, patch.object(run_log, 'write'), \
             patch.object(run_log, 'classify', side_effect=OSError('logger failed')), \
             patch.object(batch_jobs, '_run', side_effect=TimeoutError('original')):
            with self.assertRaisesRegex(TimeoutError, 'original'):
                batch_jobs.run(FakeProject(root), {}, False, Event(), lambda *args: None)
