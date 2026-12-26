import shutil,subprocess,tempfile,unittest
from pathlib import Path
import game,report_display

@unittest.skipUnless(shutil.which('node'),'Node required')
class ReportFacadeIntegrationTests(unittest.TestCase):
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
