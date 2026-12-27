import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import game
import runtime_patch


@unittest.skipUnless(shutil.which('node'), 'Node.js required')
class RuntimeCaptureTests(unittest.TestCase):
    def test_ipc_validates_sender_and_filters_sensitive_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefix = r'''const {EventEmitter}=require('events'); const path=require('path'); const fs=require('fs');
const app=new EventEmitter(); app.getPath=()=>__dirname;
const ipcMain=new EventEmitter();
const frame={url:require('url').pathToFileURL(path.join(__dirname,'release','build','index.html')).href};
const contents={mainFrame:frame}; const win={webContents:contents,isDestroyed:()=>false};
'''
            main, preload = runtime_patch.patches(prefix.encode(), b'', 'a'*64, 'zh-Hans')
            main += r'''
const good={sender:contents,senderFrame:frame};
ipcMain.emit('attorney-translation-observation-v1',good,{text:'A visible English sentence.',kind:'text',count:2,context:'p'});
ipcMain.emit('attorney-translation-observation-v1',good,{text:'mail me at person@example.com',kind:'text',count:1});
ipcMain.emit('attorney-translation-observation-v1',{sender:{},senderFrame:frame},{text:'Foreign sender content.',kind:'text',count:1});
ipcMain.emit('attorney-translation-observation-v1',good,{text:'Please review {0} before continuing.',template:'Please review {0} before continuing.',kind:'slot',count:1,context:'p'});
ipcMain.emit('attorney-translation-observation-v1',good,{text:'Please review {0} before continuing.',template:'different',kind:'slot',count:1,context:'p'});
ipcMain.emit('attorney-translation-observation-v1',good,{text:'Please review {0} before continuing.',template:'Please review {0} before continuing.',kind:'slot',count:1,context:'input'});
app.emit('before-quit');
'''.encode()
            (root/'main.js').write_bytes(main)
            subprocess.run(['node',str(root/'main.js')],check=True)
            lines=(root/'AttorneyAdventureTranslator'/('a'*64+'-zh-Hans.jsonl')).read_text(encoding='utf-8').splitlines()
            self.assertEqual(len(lines),2)
            record=json.loads(lines[0]); self.assertEqual(record['count'],2); self.assertEqual(record['context'],'p')
            self.assertTrue(record['id'])
            slot=json.loads(lines[1]); self.assertEqual(slot['text'],slot['template']); self.assertEqual(slot['kind'],'slot')
            self.assertIn(b'contextBridge.exposeInMainWorld',preload)

    def test_top_level_try_catch_prevents_startup_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main, preload = runtime_patch.patches(b'', b'', 'a' * 64, 'zh-Hans')
            self.assertIn(b'try {', main)
            self.assertIn(b'} catch (_) {}', main)
            self.assertIn(b'try {', preload)
            self.assertIn(b'} catch (_) {}', preload)
            (root / 'main.js').write_bytes(main)
            (root / 'preload.js').write_bytes(preload)
            subprocess.run(['node', str(root / 'main.js')], check=True)
            subprocess.run(['node', str(root / 'preload.js')], check=True)

    def test_failed_capture_reports_template_source_without_case_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = '''const output=[]; globalThis.attorneyTranslationCapture={record:x=>output.push(x)};
const localization={observations:[['The file belongs to {0}.',['The file belongs to ','.'],true,[]]],translatedSources:[]};
''' + runtime_patch.RENDERER + '''
observe('The file belongs to Alice Smith.','The file belongs to Alice Smith.','p');
flushCaptures();
if (output.length !== 1 || output[0].kind !== 'failed' || output[0].text !== 'The file belongs to {0}.' || output[0].template !== 'The file belongs to {0}.') process.exit(1);
if (JSON.stringify(output).includes('Alice')) process.exit(2);
'''
            script = root / 'check.js'
            script.write_text(source, encoding='utf-8')
            subprocess.run(['node', str(script)], check=True)

    def test_stopped_capture_clears_pending_and_ignores_new_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefix = r'''const {EventEmitter}=require('events'); const path=require('path'); const fs=require('fs');
const app=new EventEmitter(); app.getPath=()=>__dirname;
const ipcMain=new EventEmitter();
const frame={url:require('url').pathToFileURL(path.join(__dirname,'release','build','index.html')).href};
const contents={mainFrame:frame}; const win={webContents:contents,isDestroyed:()=>false};
const RealMap=Map, maps=[];
global.Map=class extends RealMap { constructor(...args){ super(...args); maps.push(this); } };
'''
            main, _ = runtime_patch.patches(prefix.encode(), b'', 'a' * 64, 'zh-Hans')
            self.assertIn(b'function stopCapture()', main)
            self.assertIn(b'if (stopped) return;', main)
            self.assertIn(b'fs.lstatSync(filename)', main)
            self.assertIn(b'st.isSymbolicLink()', main)
            main += (r'''
const good={sender:contents,senderFrame:frame};
const directory=path.join(__dirname,'AttorneyAdventureTranslator');
const target=path.join(directory,'%s');
fs.mkdirSync(target,{recursive:true});
ipcMain.emit('attorney-translation-observation-v1',good,{text:'A visible English sentence.',kind:'text',count:1});
app.emit('before-quit');
fs.rmSync(target,{recursive:true});
ipcMain.emit('attorney-translation-observation-v1',good,{text:'Another visible English sentence.',kind:'text',count:1});
app.emit('before-quit');
if (maps[0].size !== 0) process.exit(1);
if (fs.existsSync(target)) process.exit(2);
''' % ('a' * 64 + '-zh-Hans.jsonl')).encode()
            (root / 'main.js').write_bytes(main)
            subprocess.run(['node', str(root / 'main.js')], check=True)

    def test_symlink_log_target_is_not_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefix = r'''const {EventEmitter}=require('events'); const path=require('path'); const fs=require('fs');
const app=new EventEmitter(); app.getPath=()=>__dirname;
const ipcMain=new EventEmitter();
const frame={url:require('url').pathToFileURL(path.join(__dirname,'release','build','index.html')).href};
const contents={mainFrame:frame}; const win={webContents:contents,isDestroyed:()=>false};
'''
            main, _ = runtime_patch.patches(prefix.encode(), b'', 'a' * 64, 'zh-Hans')
            main += r'''
const good={sender:contents,senderFrame:frame};
ipcMain.emit('attorney-translation-observation-v1',good,{text:'A visible English sentence.',kind:'text',count:1});
app.emit('before-quit');
'''.encode()
            directory = root / 'AttorneyAdventureTranslator'
            directory.mkdir()
            target = root / 'outside.jsonl'
            target.write_text('', encoding='utf-8')
            link = directory / ('a' * 64 + '-zh-Hans.jsonl')
            try:
                os.symlink(target, link)
            except (OSError, NotImplementedError):
                self.skipTest('Symbolic links are unavailable')
            (root / 'main.js').write_bytes(main)
            subprocess.run(['node', str(root / 'main.js')], check=True)
            self.assertEqual(target.read_text(encoding='utf-8'), '')

    def test_renderer_wrapper_unwraps_motion_tags_for_privacy_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'package.json').write_text('{"type":"module"}', encoding='utf-8')
            (root / 'vendor.js').write_text('export const j={jsx(type,props){return {type,props}},jsxs(type,props){return {type,props}}};', encoding='utf-8')
            (root / 'facade.js').write_bytes(game._localization('./vendor.js', [], observations=[]))
            (root / 'check.mjs').write_text('''import assert from 'node:assert/strict';
const output=[]; globalThis.attorneyTranslationCapture={record:x=>output.push(x)};
let flush; globalThis.addEventListener=(event,fn)=>{if(event==='pagehide')flush=fn};
const {j}=await import('./facade.js');
const motion=Symbol.for('motionComponentSymbol');
j.jsx({[motion]:'span'},{children:'Private sentence for motion span.'});
j.jsx({[motion]:'input'},{placeholder:'Private placeholder for motion input.'});
flush();
assert.equal(output.length,0,JSON.stringify(output));
''', encoding='utf-8')
            subprocess.run(['node', str(root / 'check.mjs')], check=True)

    def test_inline_slot_capture_deduplicates_and_rejects_sensitive_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = '''const output=[]; globalThis.attorneyTranslationCapture={record:x=>output.push(x)};
const localization={observations:[],translatedSources:[]};
''' + runtime_patch.RENDERER + '''
observeInline('Please review {0} before continuing.','p');
observeInline('Please review {0} before continuing.','span');
observeInline('Please review {0} before continuing.','input');
observeInline('Please review {0} for Jane Smith today.','p');
observeInline('Please review {0} for case 123 today.','p');
observeInline('Email person@example.com about {0} today.','p');
observeInline('Please review {1} before continuing.','p');
observeInline('Please review {0} before continuing.\\nAnother sentence.','p');
observeInline('Please review {0} before continuing.','button');
captureAllowed=false; observeInline('Please check {0} before filing.','p'); captureAllowed=true;
flushCaptures();
if (output.length !== 1 || output[0].kind !== 'slot' || output[0].template !== output[0].text || output[0].count !== 1) process.exit(1);
'''
            script = root/'check.js'; script.write_text(source,encoding='utf-8')
            subprocess.run(['node',str(script)],check=True)

    def test_inline_children_only_record_proven_static_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = '''const output=[]; globalThis.attorneyTranslationCapture={record:x=>output.push(x)};
const localization={observations:[['Deadline in {0} days',['Deadline in ',' days'],false,[]],['Hearing on {0}.',['Hearing on ','.'],false,[]]],translatedSources:[],staticInlineTexts:['Unread'],staticInlineTemplates:['Deadline in {0} days','Hearing on {0}.']};
''' + runtime_patch.RENDERER + '''
observe('Sensitive Person','Sensitive Person','strong');
observe('Confidential Value','Confidential Value','span');
observe('Unread','Unread','span');
observe('Deadline in 5 days','Deadline in 5 days','span');
observe('Hearing on Jan 16, 2026.','Hearing on Jan 16, 2026.','span');
observe('Deadline in Private Person days','Deadline in Private Person days','span');
observeInline('Please review {0} before continuing.','p');
flushCaptures();
if (output.length!==4 || output[0].text!=='Unread' || output[1].text!=='Deadline in {0} days' || output[2].text!=='Hearing on {0}.' || output[3].text!=='Please review {0} before continuing.') process.exit(1);
if (JSON.stringify(output).includes('Sensitive Person') || JSON.stringify(output).includes('Confidential Value')) process.exit(2);
'''
            script = root/'check.js'; script.write_text(source,encoding='utf-8')
            subprocess.run(['node',str(script)],check=True)

    def test_parent_slot_never_records_child_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'package.json').write_text('{"type":"module"}',encoding='utf-8')
            (root/'vendor.js').write_text('export const j={jsx(type,props){return {type,props}},jsxs(type,props){return {type,props}}};',encoding='utf-8')
            source='Please review {0} before continuing.'
            (root/'facade.js').write_bytes(game._localization('./vendor.js',[],observations=[],inline_skeletons={('p',source)},static_inline_texts={'Unread'}))
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';
const output=[];globalThis.attorneyTranslationCapture={record:x=>output.push(x)};
let flush;globalThis.addEventListener=(event,fn)=>{if(event==='pagehide')flush=fn};
const {j}=await import('./facade.js');
const child=j.jsx('strong',{children:'Sensitive Person'});
j.jsxs('p',{children:['Please review ',child,' before continuing.']});
j.jsx('span',{children:'Unread'});
flush();
assert.equal(output.length,2);
assert.equal(output[0].text,'Please review {0} before continuing.');
assert.equal(output[0].kind,'slot');
assert.equal(output[1].text,'Unread');
assert.ok(!JSON.stringify(output).includes('Sensitive Person'));
''',encoding='utf-8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)

    def test_static_numeric_template_records_only_source(self):
        candidate=game._Candidate('Deadline in {0} days','test','renderer/example',('{0}',),2,1)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'package.json').write_text('{"type":"module"}',encoding='utf-8')
            (root/'vendor.js').write_text('export const j={jsx(type,props){return {type,props}},jsxs(type,props){return {type,props}}};',encoding='utf-8')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',[],observations=[candidate]))
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';
const output=[];globalThis.attorneyTranslationCapture={record:x=>output.push(x)};
let flush;globalThis.addEventListener=(event,fn)=>{if(event==='pagehide')flush=fn};
const {j}=await import('./facade.js');
j.jsx('span',{children:'Deadline in 5 days'});
j.jsx('span',{children:'Deadline in Private Person days'});
flush();assert.equal(output.length,1);assert.equal(output[0].text,'Deadline in {0} days');
''',encoding='utf-8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)

    def test_renderer_records_only_template_variable_and_skips_input(self):
        c=game._Candidate('The file belongs to {0}.','ctx','key',('{0}',),2,1)
        exact=game._Candidate('Known piece','ctx','other',(),2,1)
        label=game._Candidate('pending','ctx','state',(),2,1)
        typed=game._Candidate('The hearing is on {0}.','ctx','typed',('{0}',),2,1,variable_types=('date',))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'package.json').write_text('{"type":"module"}',encoding='utf-8')
            (root/'vendor.js').write_text('export const j={jsx(type,props){return {props}},jsxs(type,props){return {props}}};',encoding='utf-8')
            (root/'facade.js').write_bytes(game._localization('./vendor.js',[(c,'案卷属于{0}。'),(exact,'已知'),(typed,'听证日期为{0}。')],observations=[c,exact,typed,label]))
            (root/'check.mjs').write_text('''import assert from 'node:assert/strict';
const collected=[]; globalThis.attorneyTranslationCapture={record:x=>collected.push(x)};
let flush; globalThis.addEventListener=(event,fn)=>{if(event==='pagehide')flush=fn};
const {j}=await import('./facade.js');
assert.equal(j.jsx('p',{children:'The file belongs to Alice.'}).props.children,'案卷属于Alice。');
assert.equal(j.jsx('input',{placeholder:'The file belongs to Alice.',children:'Private typed text belongs here.'}).props.placeholder,'案卷属于Alice。');
j.jsxs('p',{children:[2,' new filings waiting in the queue.']});
j.jsxs('p',{children:['Known piece',' Missing portion remains.']});
assert.equal(j.jsx('p',{children:'The hearing is on January 3, 2027.'}).props.children,'听证日期为January 3, 2027。');
assert.equal(j.jsx('p',{children:'The file belongs to pending.'}).props.children,'案卷属于pending。');
flush(); assert.equal(collected.length,3); assert.ok(!JSON.stringify(collected).includes('Alice'));
assert.equal(collected[0].text,'2 new filings waiting in the queue.');
assert.equal(collected[1].text,' Missing portion remains.');
assert.equal(collected[2].kind,'variable'); assert.equal(collected[2].text,'pending'); assert.equal(collected[2].context,'p');
''',encoding='utf-8')
            subprocess.run(['node',str(root/'check.mjs')],check=True)


if __name__ == '__main__': unittest.main()
