import json,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
import backend, runtime_patch

class CaptureQualityTests(unittest.TestCase):
    def test_legacy_failed_template_reanalysis_preserves_review(self):
        with TemporaryDirectory() as d:
            root=Path(d); folder=root/'game'; archive=folder/'resources/app.asar'; archive.parent.mkdir(parents=True); archive.write_bytes(b'original')
            scan=lambda _: SimpleNamespace(fingerprint=backend._sha(archive),version='x',entries=[],_candidates={})
            with patch.object(backend,'DATA',root/'private'),patch.object(backend,'game',SimpleNamespace(scan=scan)),patch.dict('os.environ',{'APPDATA':str(root)}):
                p=backend.Project(str(folder),'zh-CN'); log=root/'attorney-adventure/AttorneyAdventureTranslator'/f'{p.scan.fingerprint}-zh-CN.jsonl'; log.parent.mkdir(parents=True)
                log.write_text(json.dumps({'id':'a','kind':'failed','text':'{0} scheduled','count':62})+'\n'+json.dumps({'id':'b','kind':'text','text':'The court is ready today.'})+'\n',encoding='utf8')
                rows=p.runtime_items(refresh=True); self.assertTrue(any(x['kind']=='failed' for x in rows)); row=next(x for x in rows if x['kind']!='failed'); p.runtime_ignore([row['id']])
                with p._database() as db: db.execute('DELETE FROM runtime_analysis_revision')
                rows=p.runtime_items(refresh=True); self.assertEqual(next(x for x in rows if x['id']==row['id'])['status'],'ignored')

    def test_renderer_suppresses_repeat_and_placeholder_failure(self):
        self.assertIn('now - previous < 30000', runtime_patch.RENDERER)
        self.assertIn('value === source', runtime_patch.RENDERER)
        self.assertIn("!/\\{\\d+\\}/.test(value)", runtime_patch.RENDERER)
