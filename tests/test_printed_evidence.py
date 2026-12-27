import re, shutil, subprocess, tempfile, unittest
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

    def test_patch_real_073_printed_template_and_renamed_identifiers(self):
        template=b'''je=({text:t,top:s,left:a,columns:i,type:n,centre:r})=>{const l=t.slice(0,i),m=r===void 0?a:r-l.length*n.pitch/2,g=s+n.cap;return e.jsx(e.Fragment,{children:Array.from(l).map((o,u)=>o===" "?null:e.jsx("text",{className:"printed-type",transform:`translate(${(m+u*n.pitch+n.pitch/2).toFixed(1)} ${g.toFixed(1)}) scale(${Is[o]??1} 1)`,textAnchor:"middle",fontSize:n.fontSize,fill:Me,children:o},u))})},gt=({y:t,left:s,right:a,type:i})=>{return null};
        Fs=({lines:t,label:s,className:a})=>{const i=Math.max(Ps,Bs-t.length*tt/2),n=t.map((r,l)=>{const m=i+l*tt;if("signature"in r){return e.jsx(je,{text:r.label,top:m,left:ne,columns:pe,type:q})}const g=r.right??"",o=pe-g.length-(g?1:0),u=r.text.slice(0,o);return e.jsxs("g",{children:[r.center?e.jsx(je,{text:u,top:m,left:ne,columns:pe,type:q,centre:(ne+Re)/2}):e.jsx(je,{text:u,top:m,left:ne,columns:pe,type:q}),g?e.jsx(je,{text:g,top:m,left:ne+(pe-g.length)*q.pitch,columns:pe,type:q}):null]},l)});return e.jsxs("svg",{"data-testid":"paper-slip",children:n})};'''
        out=printed.patch(template,'release/build/assets/ExhibitArtView-CQm29JfB.js')
        self.assertNotEqual(out,template)
        self.assertIn(b'__aatPrintedLayout(t,i,n.pitch,n.fontSize)',out)
        self.assertIn(b'(m+u*l.pitch+l.pitch/2).toFixed(1)',out)
        self.assertIn(b'${g.toFixed(1)}',out)
        self.assertIn(b'__aatPrintedScale(o,Is[o]??1,l)',out)
        self.assertIn(b'__aatPrintedFit(r.text,o)',out)
        self.assertEqual(out.count(b'text:u,top:m,left:ne,columns:o,type:q'),2)
        game._parse(out,'fixture')

        renamed=template.replace(b'"g"',b'"__TAG__"')
        for old,new in ((b'je',b'fn'),(b'gt',b'gn'),(b't',b'tx'),(b's',b'sx'),(b'a',b'ax'),
                        (b'i',b'ix'),(b'n',b'nx'),(b'r',b'rx'),(b'l',b'lx'),(b'm',b'mx'),
                        (b'g',b'gx'),(b'o',b'ch'),(b'u',b'ux'),(b'Is',b'MZ'),(b'Me',b'MK'),
                        (b'e',b'qq'),(b'Fs',b'Fz'),(b'q',b'qx'),(b'pe',b'px')):
            renamed=re.sub(rb'(?<![\w$])'+old+rb'(?![\w$])',new,renamed)
        renamed=renamed.replace(b'"__TAG__"',b'"g"')
        out=printed.patch(renamed,'release/build/assets/ExhibitArtView-CQm29JfB.js')
        self.assertNotEqual(out,renamed)
        self.assertIn(b'__aatPrintedLayout(tx,ix,nx.pitch,nx.fontSize)',out)
        self.assertIn(b'(mx+ux*lx.pitch+lx.pitch/2).toFixed(1)',out)
        self.assertIn(b'${gx.toFixed(1)}',out)
        self.assertIn(b'__aatPrintedScale(ch,MZ[ch]??1,lx)',out)
        self.assertIn(b'__aatPrintedFit(rx.text,ch)',out)
        self.assertEqual(out.count(b'text:ux,top:mx,left:ne,columns:ch,type:qx'),2)
        game._parse(out,'fixture')

    def test_patch_with_renamed_compressed_identifiers(self):
        data=b'''je=({text:t,top:s,left:a,columns:i,type:n,centre:r})=>{const l=t.slice(0,i),m=r===void 0?a:r-l.length*n.pitch/2,g=s+n.cap;return e.jsx(e.Fragment,{children:Array.from(l).map((o,u)=>o===" "?null:e.jsx("text",{transform:`${m+u*n.pitch+n.pitch/2} ${Is[o]??1}`,children:o},u))})},gt=1;
        Fs=()=>{const u=r.text.slice(0,o);return e.jsxs("g",{children:[r.center?e.jsx(je,{text:u,top:m,left:ne,columns:pe}):e.jsx(je,{text:u,top:m,left:ne,columns:pe})]})};z={"data-testid":"paper-slip"};'''
        for old,new in ((b't',b'tx'),(b's',b'sx'),(b'a',b'ax'),(b'i',b'ix'),(b'n',b'nx'),
                        (b'r',b'rx'),(b'l',b'lx'),(b'm',b'mx'),(b'o',b'ch'),
                        (b'u',b'ux'),(b'Is',b'MZ'),(b'gt',b'zx'),(b'Fs',b'Fz')):
            data=re.sub(rb'(?<![\w$])'+old+rb'(?![\w$])',new,data)
        out=printed.patch(data,'release/build/assets/ExhibitArtView-Abcd1234.js')
        self.assertNotEqual(out,data)
        self.assertIn(b'__aatPrintedLayout(tx,ix,nx.pitch,nx.fontSize)',out)
        self.assertIn(b'__aatPrintedFit(rx.text,ch)',out)
        self.assertIn(b'__aatPrintedScale(ch,MZ[ch]??1,lx)',out)
        self.assertEqual(out.count(b'text:ux,top:mx,left:ne,columns:ch'),2)
        game._parse(out,'fixture')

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
