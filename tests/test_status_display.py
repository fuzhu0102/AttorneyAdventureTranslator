import json, shutil, subprocess, unittest
import game,status_display as st

class StatusDisplayTests(unittest.TestCase):
    def collect(self,screen,text):
        data=text.encode();root=game._parse(data,'test.js').root_node;dest={};domain={}
        st.collect(screen,root,data,game._walk,game._name,game._literal,game._record,dest,domain)
        return {x.source for x in dest.values()},domain

    def test_music_quick_options_are_scoped(self):
        text='''const state=x?"Now Playing":y?"Click to Start":"Paused";const label={className:"text-xs uppercase tracking-widest text-cyan-400 font-mono leading-none mb-0.5",children:state};const track={title:e.track.title,"aria-label":`${state}: ${e.track.title}`};
const q=(e,t)=>{const n=e.caseId&&t?.[e.caseId]?.defendant?.name||e.caseNumber;return n&&!e.title.includes(n)?`${e.title} — ${n}`:e.title};
const obj={id:"a",consequence:"discretionary",title:flag?"State’s Offer Outstanding":"Lock Witness Interviews",detail:"text",action:"court"};
const unrelated={id:"x",title:"Private title",detail:"x"};
e.jsx("select",{id:"end-day-quick-action-select",className:"x",children:list.map(B=>e.jsx("option",{value:B.id,children:b(B)},B.id))});'''
        found,domain=self.collect('Main game',text)
        self.assertTrue({'Now Playing','Paused','State’s Offer Outstanding','Lock Witness Interviews'} <= found)
        self.assertNotIn('Private title',found)
        patched=st.patch(text.encode(),'index-Abcd1234.js')
        self.assertIn(b'__aatMusic(state,e.track.title)',patched)
        self.assertIn(b'__aatStatusLabel(state)',patched)
        self.assertIn(b'__aatStatusSuggestion(b(B))',patched)
        self.assertIn(b'value:B.id',patched)
        self.assertEqual(st.patch(text.encode(),'Other-Abcd1234.js'),text.encode())

    def test_milestone_and_objection_source_structures(self):
        case='''const x={"aria-label":"Where the case stands",children:i.milestones.map(d=>e.jsx("span",{className:"sr-only",children:[": ",d.state]}))};'''
        found,_=self.collect('CaseWorkspaceView',case)
        self.assertTrue({'current','upcoming','done'} <= found)
        self.assertIn(b'__aatMilestone(d.state)',st.patch(case.encode(),'CaseWorkspaceView-Abcd1234.js'))
        short='const x={"data-testid":"case-practice-done",children:e.jsx("div",{children:"Case Practice · case over"})};'
        found,_=self.collect('CaseWorkspaceView',short)
        self.assertIn('Case Practice · case over',found)
        self.assertIn(b'__aatStatusShort(',st.patch(short.encode(),'CaseWorkspaceView-Abcd1234.js'))
        trial='''const label="Objection sustained",other="No objection";const x={id:"x",text:"x",feedback:"x",impact:{},objectionType:"Vouching"};const bad={id:"x",objectionType:"PRIVATE"};e.jsx(C,{variant:"danger",size:"sm",children:I.objectionType});'''
        found,_=self.collect('TrialView',trial)
        self.assertIn('Vouching',found);self.assertNotIn('PRIVATE',found)
        self.assertIn(b'__aatStatusObjection(I.objectionType)',st.patch(trial.encode(),'TrialView-Abcd1234.js'))

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_only_fixed_status_changes_names_and_track_preserved(self):
        payload={'statusDomains':{'music':{'Paused':'已暂停','Now Playing':'正在播放'},'suggestions':{'State’s Offer Outstanding':'检方提议待答复','Lock Witness Interviews':'安排证人访谈'},'milestones':{'current':'进行中'},'objections':{'Vouching':'个人担保'}}}
        script='const localization='+json.dumps(payload,ensure_ascii=False)+';\n'+st.RENDERER+'''
const assert=require("node:assert/strict");
assert.equal(statusMusic('Paused','Example track: A'),'已暂停: Example track: A');
assert.equal(statusSuggestion('State’s Offer Outstanding — Doe, Jane'),'检方提议待答复 — Doe, Jane');
assert.equal(statusSuggestion('CR-2026-004 — Doe, Jane'),'CR-2026-004 — Doe, Jane');
assert.equal(statusSuggestion('Other — Name'),'Other — Name');
assert.equal(statusMilestone('current'),'进行中');assert.equal(statusMilestone('private'),'private');
assert.equal(statusObjection('Vouching'),'个人担保');assert.equal(statusObjection('Unknown'),'Unknown');
'''
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_facade_preserves_status_slots_and_option_value(self):
        from pathlib import Path
        import tempfile
        def item(source):return game._Candidate(source,'status',st.KEY,(),2,1)
        translations=[(item('Paused'),'已暂停'),(item('Lock Witness Interviews'),'安排证人访谈'),(game._Candidate('Example: Doe, Jane','test','old',(),2,1),'不要翻译曲名')]
        domains={'music':{'Paused'},'suggestions':{'Lock Witness Interviews'}}
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js',translations,dynamic_sources={'status_domains':domains}))
            (p/'t.mjs').write_text('''import assert from 'node:assert/strict';import {j,statusMusic,statusSuggestion,localize} from './f.js';
const track='Example: Doe, Jane';const s=j.jsx('span',{'data-aat-status-music':true,title:track,children:track,'aria-label':statusMusic('Paused',track)});
assert.equal(s['aria-label'],'已暂停: '+track);assert.equal(s.title,track);assert.equal(s.children,track);assert.equal(s['data-aat-status-music'],undefined);
const option=j.jsx('option',{'data-aat-status-quick':true,value:'unchanged-id',children:statusSuggestion('Lock Witness Interviews — Doe, Jane')});
assert.equal(option.value,'unchanged-id');assert.equal(option.children,'安排证人访谈 — Doe, Jane');assert.equal(option['data-aat-status-quick'],undefined);
assert.equal(localize('Lock Witness Interviews'),'Lock Witness Interviews');''',encoding='utf8')
            subprocess.run(['node',str(p/'t.mjs')],check=True)

if __name__=='__main__':unittest.main()
