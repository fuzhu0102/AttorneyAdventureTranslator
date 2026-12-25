import unittest
from datetime import datetime
import json
import run_log_format


class RunLogFormatTests(unittest.TestCase):
    def test_local_time_and_metrics_in_both_languages(self):
        row={'time':'2026-03-04T10:11:12+00:00','event':'batch_end','batch':3,'accepted':8,'rejected':2,'duration_ms':1400,'status':'error','error':'http','http_status':429}
        raw=json.dumps(row)
        local=datetime.fromisoformat(row['time']).astimezone().strftime('%Y-%m-%d %H:%M:%S')
        zh=run_log_format.format_recent(raw,'zh-CN');en=run_log_format.format_recent(raw,'en')
        for value in (local,'批次结束','批次: 3','已接受: 8','未接受: 2','耗时: 1,400 毫秒','HTTP 状态: 429','原因: HTTP 错误'):self.assertIn(value,zh)
        for value in (local,'Batch finished','Batch: 3','Accepted: 8','Not accepted: 2','Duration: 1,400 ms','HTTP status: 429','Reason: HTTP error'):self.assertIn(value,en)

    def test_ignores_untrusted_text_and_invalid_lines(self):
        raw='not json\n'+json.dumps({'time':'2026-01-01T00:00:00+00:00','event':'scan_end','secret':'LEAK','count':'LEAK'})
        output=run_log_format.format_recent(raw)
        self.assertNotIn('LEAK',output)
        self.assertIn('扫描结束',output)
