import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('audit_display_sources', Path(__file__).resolve().parents[1]/'tools'/'audit_display_sources.py')
audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)

class AuditDisplaySourcesTests(unittest.TestCase):
    def test_direct_helper_and_unproven_are_separate(self):
        data=b'''const log=(state,entry)=>state.dayAdvanceLog.push(entry);
log(s,{type:"event",message:"Known event."});
s.dayAdvanceLog.push({type:"event",message:`Due in ${n} days.`});
log(s,externalValue);
const candidate={type:"warning",message:state.payload};
const notAnEvent={title:"Ignored"};toast({title:"Saved",message:"Saved item.",type:"success"});'''
        rows=audit.audit_chunk('fixture.js',data,{'Known event.'})
        self.assertTrue(any(r[1].startswith('log helper') and r[3:5]==('constant','exact_source') for r in rows))
        self.assertTrue(any(r[1]=='direct dayAdvanceLog.push' and r[3:5]==('template','no_exact_source') for r in rows))
        self.assertTrue(any(r[3]=='indirect_unresolved' and r[5] is None for r in rows))
        self.assertTrue(any('display unproven' in r[1] and r[3]=='indirect_external_or_state' for r in rows))
        self.assertFalse(any(r[5]=='Ignored' for r in rows))
        self.assertTrue(any(r[1].startswith('toast-shaped') and r[5]=='Saved item.' for r in rows))

    def test_description_and_lines_container_are_unproven(self):
        data=b'''function build(x){return `Court date ${x.date} for ${x.clientName}`;} const first={caseId:id,event:setting,description:build(setting),urgent:true};
const second={lines:items.map(item=>`Paid from checking: ${item.description}, $${item.amount}.`)};'''
        rows=audit.audit_chunk('fixture.js',data,set())
        self.assertTrue(any(r[1].startswith('case event description') and r[2]=='description' and r[3]=='indirect_unresolved' for r in rows))
        self.assertTrue(any(r[1].startswith('description helper return') and r[5]=='Court date {0} for {1}' for r in rows))
        self.assertTrue(any(r[1].startswith('lines container') and r[2]=='lines' and r[3]=='template' and r[5]=='Paid from checking: {0}, ${1}.' for r in rows))

    def test_indirect_details_have_offsets_and_lexical_source(self):
        data=b'''const log=(s,entry)=>s.dayAdvanceLog.push(entry);
function show(){const text=flag?"First version.":"Second version.";log(s,{type:"event",message:text});}'''
        rows=audit.audit_chunk('fixture.js',data,set(),details=True)
        row=next(r for r in rows if r[3]=='indirect_unresolved' and r[6]['expression']=='text')
        self.assertTrue(row[1].startswith('log helper call (lexically verified)'))
        self.assertEqual(data[row[6]['offset']:row[6]['end']],b'text')
        self.assertEqual(row[6]['origin_class'],'local_static_or_finite_candidate')
        self.assertEqual(row[6]['bindings'][0]['source'],'flag?"First version.":"Second version."')

    def test_nontext_and_line_shapes_remain_in_denominator(self):
        data=b'''const schema=validate({id:string(),type:string(),title:string(),description:string()});
const a={type:"x",title:void 0};const c={type:"x",title:dictionary[index]};const b={lines:[{rule:true},{gap:true},{text:"Food",right:"$12"}]};'''
        rows=audit.audit_chunk('fixture.js',data,set(),details=True)
        details=[r[6] for r in rows if r[3]=='indirect_unresolved']
        self.assertEqual(sum(x['shape']=='non_text_absent' for x in details),1)
        self.assertEqual(sum(x['shape']=='computed_lookup' for x in details),1)
        self.assertEqual(sum(x['shape']=='non_text_schema_definition' for x in details),1)
        self.assertEqual(sum(x['shape']=='non_text_layout_marker' for x in details),2)
        self.assertEqual(sum(x['shape']=='receipt_or_document_line_container' for x in details),1)
        self.assertTrue(all(x['write_status']=='display_unproven' for x in details))

    def test_conditionals_and_filtered_data(self):
        data=b'''push({type:"info",message:ok?"Approved.":"Declined."});'''
        rows=audit.audit_chunk('fixture.js',data,{'Approved.'})
        self.assertEqual({(r[3],r[4],r[5]) for r in rows},{('constant','exact_source','Approved.'),('constant','no_exact_source','Declined.')})
        self.assertTrue(all('display unproven' in r[1] for r in rows))
