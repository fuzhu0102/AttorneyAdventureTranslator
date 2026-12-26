import shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, printed_evidence as printed

class PrintedEvidenceTests(unittest.TestCase):
    def test_static_collection_excludes_values_names_and_other_screens(self):
        data=b'''const je=({text:t,top:s,left:a,columns:i,type:n,centre:r})=>{const l=t.slice(0,i),m=r===void 0?a:r-l.length*n.pitch/2,g=s+n.cap;return 0};
        const art={kind:"slip",lines:[{text:"STORE NAME",center:true},{text:"CASH PURCHASE RECEIPT",center:true},
        {text:"DATE: 01/27/2026",right:"TIME: 07:40"},{text:"QTY: 1 CS",right:"$900.00"},{label:"SELLER SIG:",signature:"Person Name"}]};'''
        root=game._parse(data,'fixture.js').root_node
        out=printed.candidates('ExhibitArtView',root,data,game._walk,game._name,game._literal)
        self.assertEqual(out,{'CASH PURCHASE RECEIPT','DATE:','TIME:','QTY:','SELLER SIG:'})
        self.assertFalse(printed.candidates('Other',root,data,game._walk,game._name,game._literal))

    def test_breath_labels_follow_actual_fields_and_values(self):
        data=b'''const je=({text:t,top:s,left:a,columns:i,type:n,centre:r})=>{const l=t.slice(0,i),m=r===void 0?a:r-l.length*n.pitch/2,g=s+n.cap;return 0};
        const art={kind:"breathTicket",ticket:{pulse:"7",date:"2026",signature:"Name"}};
        const rows=v=>[`SAMPLE RATE: ${v.pulse}`,`CUSTOM DATE: ${v.date}`,`SECRET: ${v.signature}`,"RESULT: OK"];
        const view=({ticket:z})=>{const a=rows(z);return e.jsx("svg",{"data-testid":"breath-ticket",children:e.jsx(m,{text:"NEW REPORT"})})};'''
        root=game._parse(data,'fixture.js').root_node
        out=printed.candidates('ExhibitArtView',root,data,game._walk,game._name,game._literal)
        self.assertEqual(out,{'SAMPLE RATE:','CUSTOM DATE:','RESULT:','NEW REPORT'})
        self.assertNotIn('TEST DATE:',out)
        self.assertNotIn('SECRET:',out)

    def test_patch_both_verified_paths_or_neither(self):
        data=b'''je=({text:t,top:s,left:a,columns:i,type:n,centre:r})=>{const l=t.slice(0,i),m=r===void 0?a:r-l.length*n.pitch/2,g=s+n.cap;return e.jsx(e.Fragment,{children:Array.from(l).map((o,u)=>o===" "?null:e.jsx("text",{transform:`${m+u*n.pitch+n.pitch/2} ${Is[o]??1}`,children:o},u))})},gt=1;
        Fs=()=>{const u=r.text.slice(0,o);return e.jsxs("g",{children:[r.center?e.jsx(je,{text:u,top:m,left:ne,columns:pe}):e.jsx(je,{text:u,top:m,left:ne,columns:pe})]})};z={"data-testid":"paper-slip"};'''
        out=printed.patch(data,'release/build/assets/ExhibitArtView-Abcd1234.js')
        self.assertNotEqual(out,data);self.assertIn(b'__aatPrintedLayout(t,i,n.pitch,n.fontSize)',out)
        self.assertIn(b'__aatPrintedFit(r.text,o)',out);self.assertEqual(out.count(b'text:u,top:m,left:ne,columns:o'),2)
        broken=data.replace(b'data-testid":"paper-slip',b'data-testid":"wrong')
        self.assertEqual(printed.patch(broken,'release/build/assets/ExhibitArtView-Abcd1234.js'),broken)
        self.assertEqual(printed.patch(data,'release/build/assets/Other-Abcd1234.js'),data)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_values_preserved_and_cjk_fits_columns(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'package.json').write_text('{"type":"module"}',encoding='utf8')
            script='const localization={printedLabels:[["TEST DATE:","测试日期："],["SUBJECT:","受检人："],["CASH PURCHASE RECEIPT","现金购买收据"]]};\n'+printed.RENDERER+'''
import assert from 'node:assert/strict';
assert.equal(printedTranslate('TEST DATE: 02/18/2026'),'测试日期： 02/18/2026');
assert.equal(printedTranslate('SUBJECT: SARAH CHEN'),'受检人： SARAH CHEN');
assert.equal(printedTranslate('UNKNOWN: 123'),'UNKNOWN: 123');
assert.equal(printedTranslate('TEST DATE: 22:32 $900.00 .090'),'测试日期： 22:32 $900.00 .090');
let out=printedLayout('TEST DATE: 02/18/2026',10,30,70);
assert.equal(out.text,'测试日期： 02/18/2026');assert.ok(out.width<=300.00001);
assert.ok(printedScale('测',1,out)<=out.pitch/out.fontSize);
assert.equal(printedFit('UNKNOWN NAME',4),'UNKN');
assert.equal(printedFit('TEST DATE: 02/18/2026',10),'测试日期： 02/18/2026');
'''
            (p/'t.mjs').write_text(script,encoding='utf8');subprocess.run(['node',str(p/'t.mjs')],check=True)
