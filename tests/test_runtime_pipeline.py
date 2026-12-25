import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import backend
import game
import runtime_patch


@unittest.skipUnless(shutil.which('node'), 'Node is required')
class RuntimePipelineTests(unittest.TestCase):
    def test_record_review_reopen_and_render(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'game'
            archive = folder / 'resources' / 'app.asar'
            archive.parent.mkdir(parents=True)
            archive.write_bytes(b'test fixture')
            fingerprint = backend._sha(archive)
            def scan(_):
                return SimpleNamespace(fingerprint=fingerprint, version='test', entries=[], _candidates={})
            with patch.dict(os.environ, {'APPDATA': str(root)}), patch.object(backend, 'DATA', root / 'data'), patch.object(backend.game, 'scan', scan):
                project = backend.Project(str(folder), 'zh-CN')
                user_data = root / 'attorney-adventure'
                patched_main, patched_preload = runtime_patch.patches(b'', b'', fingerprint, 'zh-CN')
                renderer = game._localization('./unused.js', [], observations=[]).decode('utf-8')
                renderer = renderer[renderer.index('const localization'):].replace('export function localize', 'function localize').split('export const j =')[0]
                js = '''const fs=require('fs'),path=require('path');
const {pathToFileURL}=require('url');
const callbacks={}; const ipcMain={on:(name,fn)=>callbacks[name]=fn};
const app={getPath:()=>USERDATA,on:(name,fn)=>{if(name==='before-quit')globalThis.quit=fn}};
const frame={url:pathToFileURL(path.join(__dirname,'release','build','index.html')).href};
const win={isDestroyed:()=>false,webContents:{mainFrame:frame}};
const ipcRenderer={send:(name,item)=>callbacks[name]({sender:win.webContents,senderFrame:frame},item)};
const contextBridge={exposeInMainWorld:(name,value)=>globalThis[name]=value};
const originalRuntime={};
'''.replace('USERDATA', json.dumps(str(user_data)))
                js += patched_main.decode() + '\n' + patched_preload.decode() + '\n' + renderer
                js += '''\nfor (const n of [11,22,33]) renderProps("p", {children:`The hearing begins in ${n} days.`});
flushCaptures(); quit();'''
                proc = subprocess.run(['node', '-'], input=js, cwd=root, capture_output=True, text=True, encoding='utf-8')
                self.assertEqual(proc.returncode, 0, proc.stderr)
                items = project.runtime_items(refresh=True)
                item = next(x for x in items if x['source'] == 'The hearing begins in {0} days.')
                self.assertEqual(item['kind'], 'template')
                ids = project.runtime_add([item['id']])
                self.assertEqual(len(ids), 1)
                entry_id = next(iter(ids))
                project.edit(entry_id, '听证将在 {0} 天后开始。', False)
                reopened = backend.Project(str(folder), 'zh-CN')
                self.assertEqual(reopened.by_id[entry_id]['translation'], '听证将在 {0} 天后开始。')
                candidate = reopened.scan._candidates[entry_id]
                localized = game._localization('./unused.js', [(candidate, reopened.by_id[entry_id]['translation'])]).decode('utf-8')
                localized = localized[localized.index('const localization'):].replace('export function localize', 'function localize').split('export const j =')[0]
                localized += '\nconsole.log(JSON.stringify([renderProps("p",{children:"The hearing begins in 44 days."}).children,renderProps("p",{children:"The hearing begins in many days."}).children]));'
                proc = subprocess.run(['node', '-'], input=localized, capture_output=True, text=True, encoding='utf-8')
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(proc.stdout), ['听证将在 44 天后开始。', 'The hearing begins in many days.'])
                self.assertNotIn('attorneyTranslationCapture', game._localization('./unused.js', []).decode())

if __name__ == '__main__':
    unittest.main()
