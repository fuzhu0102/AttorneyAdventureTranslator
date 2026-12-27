import json
import shutil
import subprocess
import unittest

import game
import versus_outcome

class VersusOutcomeTests(unittest.TestCase):
 def test_collect_is_screen_and_signature_scoped(self):
  rows=[]
  def record(dest,source,context,key,tokens,priority,**kwargs):rows.append((source,tokens))
  data='Guilty on all counts. not guilty on all counts. anyGuilty objection to “${ the record does not support it.'.encode()
  versus_outcome.collect('unrelated',data,record,{})
  self.assertFalse(rows)
  versus_outcome.collect('VersusApp',data,record,{})
  self.assertIn(('Guilty on all counts.',()),rows)
  self.assertIn((versus_outcome.APPEAL,('{0}','{1}','{2}')),rows)

 @unittest.skipUnless(shutil.which('node'),'Node unavailable')
 def test_appeal_and_split_verdict_preserve_unknown_values(self):
  rules={versus_outcome.APPEAL:'{0}异议涉及“{1}”，裁定{2}；记录不支持。', 'Guilty on {0}':'{0}有罪', 'not guilty on {0}':'{0}无罪'}
  script='const localization={targetLocale:"zh-CN"};const versusRules=new Map('+json.dumps(list(rules.items()),ensure_ascii=True)+');\n'
  script+='const map=new Map([["Hearsay","传闻证据"],["sustained","成立"],["Theft","盗窃"]]);const versusExact=x=>map.get(x);const versusCharges=x=>map.get(x);\n'
  script+=versus_outcome.RENDERER
  script+='\nconsole.log(JSON.stringify([versusOutcome("Hearsay objection to “Unknown question?” ruled sustained; the record does not support it."),versusOutcome("Guilty on Theft; not guilty on Theft."),versusOutcome("Guilty on Unknown.")]));'
  out=subprocess.run(['node','-'],input=script,capture_output=True,text=True,encoding='utf8',check=True)
  self.assertEqual(json.loads(out.stdout),['传闻证据异议涉及“Unknown question?”，裁定成立；记录不支持。','盗窃有罪；盗窃无罪。','Guilty on Unknown.'])

 @unittest.skipUnless(shutil.which('node'),'Node unavailable')
 def test_facade_preserves_ruling_and_mixed_verdict(self):
  pairs=[(versus_outcome.APPEAL,'{0}异议涉及“{1}”，裁定{2}；记录不支持。'),
         ('Guilty on {0}','{0}有罪'),('not guilty on {0}','{0}无罪'),
         ('Hearsay','传闻证据'),('sustained','成立'),('Theft','盗窃'),
         ('Question?','问题？'),('Guilty on all counts.','各项指控均有罪。')]
  candidates=[]
  for source,translation in pairs:
   tokens=tuple(game._PLACEHOLDER.findall(source))
   candidates.append((game._Candidate(source,'','test',tokens,2,1),translation))
  js=game._localization('./dummy',candidates,target='zh-CN').decode()
  js=js[js.index('const localization'):].replace('export function localize','function localize').split('export const j =')[0]
  js+=r"""
const issue='Hearsay objection to “Question?” ruled sustained; the record does not support it.';
const result=renderProps('li',{children:['· ',issue]}).children.join('');
const verdict=renderProps('p',{children:'Guilty on Theft; not guilty on Theft.'}).children;
const all=renderProps('p',{children:'Guilty on all counts.'}).children;
console.log(JSON.stringify([result,verdict,all]));
"""
  out=subprocess.run(['node','-'],input=js,capture_output=True,text=True,encoding='utf8',check=True)
  self.assertEqual(json.loads(out.stdout),['· 传闻证据异议涉及“问题？”，裁定成立；记录不支持。','盗窃有罪；盗窃无罪。','各项指控均有罪。'])

 @unittest.skipUnless(shutil.which('node'),'Node unavailable')
 def test_verdict_punctuation_follows_target_locale(self):
  script=r'''
const versusRules=new Map([['Guilty on {0}','guilty({0})'],['not guilty on {0}','not guilty({0})']]);
const versusExact=x=>x;const versusCharges=x=>x;
'''+versus_outcome.RENDERER+r'''
const assert=require('node:assert/strict');
const value='Guilty on Theft; not guilty on Theft.';
for (const locale of ['en-US','fr-FR','ja']) {
  localization.targetLocale=locale;
  assert.equal(versusOutcome(value),'guilty(Theft); not guilty(Theft).');
}
for (const locale of ['zh-CN','zh-TW']) {
  localization.targetLocale=locale;
  assert.equal(versusOutcome(value),'guilty(Theft)；not guilty(Theft)。');
}
'''
  out=subprocess.run(['node','-'],input='const localization={targetLocale:"zh-CN"};\n'+script,text=True,encoding='utf8',check=True)

if __name__=='__main__':unittest.main()
