import unittest, subprocess, shutil
import game, hearing_labels as h

class HearingLabels(unittest.TestCase):
    def test_producer_is_verified(self):
        d=b'const make=(x,y)=>{const z={id:q,caseId:n,title:x,date:y,category:"court",status:k};return state.calendar.push(z)};const chosen={alpha:"First hearing",beta:"Second hearing"}[kind]||"General hearing";make(chosen,date);const fmt=t=>{switch(t){case"alpha":return"First task";case"beta":return"Second task";default:return t.replace(/_/g," ")}};const summary=task=>{const v=fmt(task.type);return {label:v}};r.jsx("li",{children:[fmt(task.type),other]});'
        def sources(data):
            out={};h.collect('Main game',data,game._record,out);return {x.source for x in out.values()}
        self.assertEqual(sources(d),{'First hearing','Second hearing','General hearing','First task','Second task'})
        self.assertEqual(sources(d.replace(b'make(chosen,date)',b'make(other,date)')),{'First task','Second task'})
        self.assertEqual(sources(d.replace(b'make(chosen,date)',b'((make)=>make(chosen,date))(foreign)')),{'First task','Second task'})
        self.assertEqual(sources(d.replace(b'title:x,date:y,category:"court",status:k',b'status:k,category:"court",date:y,title:x')),{'First hearing','Second hearing','General hearing','First task','Second task'})
        self.assertIn('Different hearing',sources(d.replace(b'First hearing',b'Different hearing')))
        swapped=d.replace(b'make=(x,y)',b'make=(y,x)').replace(b'make(chosen,date)',b'make(date,chosen)')
        self.assertEqual(sources(swapped),sources(d))
        self.assertEqual(sources(d.replace(b'switch(t)',b'switch(hidden)')),{'First hearing','Second hearing','General hearing'})
        self.assertEqual(sources(d.replace(b'switch(t)',b't=hidden;switch(t)')),{'First hearing','Second hearing','General hearing'})
        self.assertEqual(sources(d.replace(b'title:x,date:y',b'title:x,...hidden,date:y')),{'First task','Second task'})
        self.assertEqual(sources(d.replace(b'make(chosen,date)',b'chosen=hidden;make(chosen,date)')),{'First task','Second task'})
        self.assertIn('Open',sources(d.replace(b'First task',b'Open')))
        self.assertIn('Second task',sources(d.replace(b'return"First task"',b'return hidden')))
        self.assertNotIn('First task',sources(d.replace(b'r.jsx("li",{children:',b'other("li",{children:')))

        self.assertNotIn('Secret hidden',sources(d+b'const hidden={type:"private",message:"Secret hidden"};'))
        self.assertEqual(sources(d.replace(b'children:[fmt(task.type),',b'children:[other,')),{'First hearing','Second hearing','General hearing'})
        self.assertEqual(sources(d.replace(b'state.calendar.push(z)',b'debug.push(z)').replace(b'children:[fmt(task.type),',b'children:[other,')),set())

    def test_only_verified_display_site_marked(self):
        site=b'className:"font-semibold text-slate-100 text-sm",children:$renamed.title}'
        self.assertIn(b'data-aat-hearing-label',h.patch(site,'assets/CaseWorkspaceView-123.js'))
        self.assertEqual(h.patch(site,'assets/Other-123.js'),site)
        self.assertEqual(h.patch(site+site,'assets/CaseWorkspaceView-123.js'),site+site)
        for suffix in (b'titleText}',b'title.other}',b'title||fallback}',b'title + other}',b'title()}'):
            bad=b'className:"font-semibold text-slate-100 text-sm",children:a.'+suffix
            self.assertEqual(h.patch(bad,'assets/CaseWorkspaceView-123.js'),bad)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_javascript_replay(self):
        script = 'const localization={hearingLabels:[["Service of notice","通知送达"]]};' + h.RENDERER + """
const assert=require('node:assert/strict');
assert.equal(hearingLabelChildren('span',{'data-aat-hearing-label':true,children:'Service of notice'}),'通知送达');
assert.equal(hearingLabelChildren('span',{children:'Service of notice'}),undefined);
assert.equal(hearingLabelChildren('span',{'data-aat-hearing-label':true,children:'Unrelated'}),undefined);
assert.equal(hearingLabelChildren('span',{'data-aat-hearing-label':true,children:['Service of notice']}),undefined);
"""
        subprocess.run(['node','-e',script],check=True)
if __name__=='__main__':unittest.main()
