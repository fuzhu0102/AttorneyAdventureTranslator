import shutil,subprocess,tempfile,unittest
from pathlib import Path
import game,report_display

@unittest.skipUnless(shutil.which('node'),'Node required')
class ReportFacadeIntegrationTests(unittest.TestCase):
    def test_captions_through_real_facade(self):
        entries = [
            (game._Candidate('State of Blorshington v. {0}', 'Career • generated case caption',
                             'renderer/career/generated case caption', ('{0}',), 2, 1), 'Blorshington州诉{0}'),
            (game._Candidate('STATE OF {0} v. {1}', 'Career • document line',
                             report_display.KEY, ('{0}', '{1}'), 2, 1), '{0}州诉{1}'),
        ]
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)
            (p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js',entries,target='zh-CN'))
            (p/'t.mjs').write_text("""import assert from 'node:assert/strict';import {j} from './f.js';
const caption=j.jsx('div',{'data-aat-career-display':'caption',children:'State of Blorshington v. Cameron Lexington'});
assert.equal(caption.children,'Blorshington 州诉 Cameron Lexington');
const document=j.jsx('pre',{className:'whitespace-pre-wrap',children:'STATE OF Blorshington v. Cameron Lexington'});
assert.equal(document.children,'Blorshington 州诉 Cameron Lexington');
assert.equal(j.jsx('pre',{className:'whitespace-pre-wrap',children:'A CASE NO: 42'}).children,'A CASE NO: 42');
""",encoding='utf8')
            subprocess.run(['node',str(p/'t.mjs')],check=True)

    def test_first_appearance_display_only(self):
        rules = [('Set for {0}', '定于{0}'), ('Set for {0} at {1}', '定于{0} {1}'), ('tomorrow', '明天')]
        translated = [(game._Candidate(s, 'Career • first appearance blocked reason', report_display.KEY,
                                       tuple(v for v in ('{0}', '{1}') if v in s), 2, 1), t) for s, t in rules]
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)
            (p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js',translated,target='zh-CN'))
            (p/'t.mjs').write_text("""import assert from 'node:assert/strict';import {j} from './f.js';
const source='Set for 2026-01-05 at 09:00';
const output='定于2026年1月5日 09:00';
const props=Object.freeze({title:source,children:source,disabled:true,'data-testid':'planner-blocked-action'});
const result=j.jsx('button',props);
assert.equal(result.title,output);
assert.equal(result.children,output);
assert.equal(props.title,source);
assert.equal(j.jsx('p',{className:'day-report__next-blocked',children:'Set for tomorrow'}).children,'定于明天');
const array=j.jsxs('p',{className:'text-xs text-amber-300 mt-1',children:[source,' (A)']});
assert.deepEqual(array.children,[output,' (A)']);
assert.equal(j.jsx('p',{children:source}).children,source);
assert.equal(j.jsx('button',{...props,contentEditable:true}).title,source);
for(const value of ['Set for 2026-02-29','Set for tomorrow at 24:00','Set for 2026-01-05 at 09:00 AM']){
  assert.equal(j.jsx('button',{...props,title:value}).title,value);
}
""",encoding='utf8')
            subprocess.run(['node',str(p/'t.mjs')],check=True)

    def test_document_scope_preserves_interactive_evidence(self):
        static=game._Candidate('   (a) This line is part of the legal form.','Career • document line',report_display.KEY,(),2,1)
        templ=game._Candidate('The defendant {0} entered a plea.','Career • document line',report_display.KEY,('{0}',),2,1)
        translated=[(static,'   （甲）本行是法律表格的一部分。'),(templ,'被告{0}已答辩。')]
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js',translated))
            (p/'t.mjs').write_text('''import assert from 'node:assert/strict';import {j} from './f.js';
const text='   (a) This line is part of the legal form.\\nThe defendant Jane Doe entered a plea.\\nUnknown untouched.';
const result=j.jsx('pre',{className:'whitespace-pre-wrap',children:text});
assert.equal(result.children,'   （甲）本行是法律表格的一部分。\\n被告Jane Doe已答辩。\\nUnknown untouched.');
const evidence=j.jsx('pre',{className:'whitespace-pre-wrap','data-testid':'discovery-document-content',children:text});assert.equal(evidence.children,text);
const interactive=j.jsx('pre',{className:'whitespace-pre-wrap',onClick:()=>{},children:text});assert.equal(interactive.children,text);
''',encoding='utf8')
            subprocess.run(['node',str(p/'t.mjs')],check=True)

if __name__=='__main__':unittest.main()
