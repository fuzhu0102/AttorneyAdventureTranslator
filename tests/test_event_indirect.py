import unittest, tempfile, shutil, subprocess
from pathlib import Path
import game,event_texts

def collect(src):
 data=src.encode();dest={};event_texts.collect('Main game',game._parse(data,'test').root_node,data,game._walk,game._name,game._literal,game._decode_segment,game._scope,game._record,dest);return list(dest.values())

class IndirectEventTests(unittest.TestCase):
 def test_pure_function_and_scope(self):
  source='''function clock(e,t){return `Court date ${t===0?"today":t>0?`in ${t} day${t===1?"":"s"}`:`${Math.abs(t)} day${Math.abs(t)===1?"":"s"} ago`} for ${e.clientName}`}
  const x={caseId:id,event:"deadline",description:clock(c,d)};
  function bad(e){return api(e)} const y={caseId:id,event:"x",description:bad(c)};
  function shadow(clock){return {caseId:id,event:"x",description:clock(c)}}'''
  values={x.source for x in collect(source)}
  self.assertEqual(values,{'Court date today for {0}','Court date in {0} day for {1}','Court date in {0} days for {1}','Court date {0} day ago for {1}','Court date {0} days ago for {1}'})
 def test_map_sink_structure(self):
  source='''const reducers={reportMoneyMovements:(e,t)=>{const n=e.lastDayReport;if(!(!n||n.dismissed))for(const i of t.payload.lines)n.entries.push({id:k(),date:n.date,type:"finance",message:i})}};
  const {reportMoneyMovements:send}=actions;
  i.dispatch(send({lines:D.map(E=>`Paid from checking: ${E.description}, $${Math.abs(E.amountUSD)}.`)}));
  i.dispatch(send({lines:D.map(E=>`Expense: ${E.description}, total $${E.amountUSD}.`)}));
  i.dispatch(send({lines:D.map(E=>`Ignored ${E.description} ${other.amountUSD}`)}));'''
  values={x.source for x in collect(source)}
  self.assertEqual(values,{'Paid from checking: {0}, ${1}.','Expense: {0}, total ${1}.'})
  renamed=source.replace('send','$send$')
  self.assertEqual({x.source for x in collect(renamed)},{'Paid from checking: {0}, ${1}.','Expense: {0}, total ${1}.'})
 @unittest.skipUnless(shutil.which('node'),'Node required')
 def test_specific_event_template_beats_generic_for(self):
  specific=game._Candidate('Court date in {0} day for {1}','test','renderer/Main game/event message',('{0}','{1}'),2,1)
  generic=game._Candidate('{0} for {1}','test','renderer/test',('{0}','{1}'),2,1)
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);(p/'package.json').write_text('{"type":"module"}');(p/'v.js').write_text('export const j={jsx:(t,p)=>({type:t,props:p}),jsxs:(t,p)=>({type:t,props:p})};')
   (p/'f.js').write_bytes(game._localization('./v.js',[(generic,'{1} 针对 {0}'),(specific,'{1} 的开庭日期在 {0} 天后')],event_candidates=[specific]))
   (p/'t.mjs').write_text("import assert from 'node:assert/strict';import {localize} from './f.js';assert.equal(localize('Court date in 1 day for Cameron Lexington'),'Cameron Lexington 的开庭日期在 1 天后');",encoding='utf8');subprocess.run(['node',str(p/'t.mjs')],check=True)
if __name__=='__main__':unittest.main()
