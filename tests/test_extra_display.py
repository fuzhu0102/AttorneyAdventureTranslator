import unittest
import game

class ExtraDisplayTests(unittest.TestCase):
    def test_visible_labels_and_existing_ids(self):
        text=b'import {j as e} from "./react-vendor.js";e.jsx("button",{children:"Existing button"});const a={typicalDuration:"1-4 weeks"};const tabs=["relationships","communications"];'
        entries={}; game._script_candidates(text,'CaseWorkspaceView-12345678.js',entries,{})
        mapped={c.source:c.entry()['id'] for c in entries.values()}
        self.assertEqual(mapped['Existing button'],'284fc65333b81529bbdd8023b557af17')
        for source in ['1-4 weeks','relationships','communications']:self.assertIn(source,mapped)
        self.assertNotIn('relationship',mapped)

    def test_ignores_unrelated_chunks(self):
        entries={};game._script_candidates(b'const a=["relationships","1-4 weeks"];','Other-12345678.js',entries,{})
        self.assertFalse(entries)
    def test_date_and_schedule_real_shapes(self):
        import tempfile, subprocess
        from pathlib import Path
        def candidate(source): return game._Candidate(source,'test','key',('{0}',),3,3)
        pairs=[(candidate('{0} hours of today’s schedule are still unallocated.'),'今天还有{0}小时未分配。'),(candidate('{0} more referrals are waiting.'),'还有{0}件等待。'),(candidate('Due {0}.'),'截止{0}。')]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'package.json').write_text('{"type":"module"}'); (p/'vendor.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
            (p/'f.js').write_bytes(game._localization('./vendor.js',pairs,target='zh-CN')); (p/'e.js').write_bytes(game._localization('./vendor.js',pairs,target='en'))
            (p/'t.mjs').write_text('''import assert from "node:assert/strict"; import {j,localize} from "./f.js"; import {localize as en} from "./e.js";
assert.equal(localize("Tue, Jan 20"),"1月20日（星期二）"); assert.equal(localize("Friday, January 16"),"1月16日（星期五）"); assert.equal(en("Tue, Jan 20"),"Tue, Jan 20");
assert.equal(localize("January 14, 2026"),"2026年1月14日");
assert.equal(localize("Jan 16, 2026"),"2026年1月16日"); assert.equal(localize("JAN 16, 2026"),"2026年1月16日");
assert.equal(localize("Completed 2026 01 14"),"已完成：2026年1月14日");
assert.equal(localize("Due January 14, 2026."),"截止2026年1月14日。");
for (const text of ["February 29, 2025","Feb 30, 2026","Completed 2026 02 30","Completed 2026 13 14","Monday, January 16, 2026","January 14","January 14, 2026 extra"]) assert.equal(localize(text),text);
assert.equal(localize("February 29, 2024"),"2024年2月29日"); assert.equal(en("January 14, 2026"),"January 14, 2026");
const court="Court today: 09:00 ARRAIGNMENT (Jane Doe CR-42) Free: 8:00 AM - 9:00 AM; 9:15 AM - 5:00 PM."; assert.equal(localize(court),"今日开庭：09:00 传讯 (Jane Doe CR-42) 空闲：8:00 AM - 9:00 AM; 9:15 AM - 5:00 PM."); assert.equal(en(court),court); assert.equal(localize("Court today: unsafe free text"),"Court today: unsafe free text");
assert.equal(localize("2 more referrals are waiting."),"还有2件等待。");
const strong=j.jsx("strong",{children:"11"});const children=j.jsxs("p",{children:[strong," hour","s"," of today’s schedule ","are"," still unallocated."]}).props.children;assert.deepEqual(children,["今天还有",strong,"小时未分配。"]);
''',encoding='utf8');subprocess.run(['node',str(p/'t.mjs')],check=True)
