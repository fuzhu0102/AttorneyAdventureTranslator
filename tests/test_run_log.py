import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
import backend
import run_log

class RunLogTests(unittest.TestCase):
    def test_whitelist_and_recent_reject_untrusted_lines(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(backend,'DATA',Path(tmp)):
            run_log.write('scan_start')
            run_log.write('scan_end',status='ok',duration_ms=42)
            run_log.write('scan_end',status='ok',url='https://secret.invalid')
            run_log.write('scan_end',status='arbitrary sensitive content')
            path=run_log.directory()/'application.log'
            with path.open('a',encoding='utf8') as f:
                f.write('{"time":"2026-01-01T00:00:00+00:00","event":"scan_end","secret":"do-not-display"}\n')
                f.write('raw sensitive text\n')
            rows=[json.loads(line) for line in run_log.recent().splitlines()]
            self.assertEqual(len(rows),2)
            self.assertNotIn('sensitive',run_log.recent())
            self.assertNotIn('secret',run_log.recent())

    def test_rotation_and_threaded_writes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(backend,'DATA',Path(tmp)), patch.object(run_log,'_MAX_BYTES',1200):
            threads=[threading.Thread(target=lambda: [run_log.write('batch_start',batch=i,count=1) for i in range(20)]) for _ in range(4)]
            for t in threads:t.start()
            for t in threads:t.join()
            self.assertTrue((run_log.directory()/'application.log.1').exists())
            lines=run_log.recent().splitlines();self.assertTrue(lines)
            self.assertTrue(all(json.loads(line)['event']=='batch_start' for line in lines))

    def test_unwritable_logging_does_not_raise(self):
        with patch.object(run_log,'directory',side_effect=PermissionError('private text')):
            run_log.write('scan_start')
            self.assertEqual(run_log.recent(),'')

if __name__=='__main__':unittest.main()
