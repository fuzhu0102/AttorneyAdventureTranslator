import json
import shutil
import subprocess
import unittest

import career_display


class CareerDisplayTests(unittest.TestCase):
    def test_patches_only_verified_sites(self):
        source = ('e.jsx("dd",{className:"text-slate-200",children:i.charges.join(" · ")||"None filed"});'
                  'e.jsx("input",{value:i.charges.join(" · ")});').encode()
        result = career_display.patch(source, 'CaseWorkspaceView-test.js')
        self.assertEqual(result.count(b'data-aat-career-display'), 1)
        self.assertIn(b'e.jsx("input",{value:i.charges.join', result)
        self.assertEqual(career_display.patch(source, 'Unrelated-test.js'), source)

    def test_index_severity_patch_with_renamed_helper(self):
        import game
        source = ('e.jsx("div",{className:"text-xs text-[var(--color-text-secondary)]",'
                  'children:_v($item.charges,$item.severity)});'
                  'e.jsx("div",{children:_v($item.charges,$item.severity)});').encode()
        path = 'index-abcdefgh.js'
        result = career_display.patch(source, path)
        self.assertEqual(result.count(b'"data-aat-career-display":"severity",'), 1)
        self.assertIn(b'children:_v($item.charges,$item.severity)', result)
        game._parse(result, 'fixture')
        self.assertEqual(career_display.patch(source + source, path), source + source)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_caption_spacing_only_at_verified_site(self):
        script = r'''const exact=new Map(); const chargeCatalog=[];
const localization={targetLocale:'zh-CN',careerCaptionRules:['Blorshington州诉{0}']};
''' + career_display.RENDERER + r'''
const assert=require('assert');
const run=v=>careerDisplayProps('div',{'data-aat-career-display':'caption',children:v}).children;
assert.equal(run('State of Blorshington v. Cameron Lexington'),'Blorshington 州诉 Cameron Lexington');
assert.equal(run('State of Blorshington v. 王明'),'Blorshington 州诉王明');
localization.careerCaptionRules=['Blorshington 州诉 {0}'];
assert.equal(run('State of Blorshington v. Cameron Lexington'),'Blorshington 州诉 Cameron Lexington');
localization.careerCaptionRules=['Blorshington州诉{0}']; localization.targetLocale='en-US';
assert.equal(run('State of Blorshington v. Cameron Lexington'),'Blorshington州诉Cameron Lexington');
assert.equal(run('Unrelated v. Cameron Lexington'),'Unrelated v. Cameron Lexington');
'''
        subprocess.run(['node','-e',script],check=True)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_display_replay_and_unknowns(self):
        script = r'''
const exact=new Map([['felony','重罪'],['Teacher','教师'],['State of Blorshington','布洛辛顿州'],['v.','诉']]);
const localization={careerCaptionRules:['布洛辛顿州 诉 {0}']};
const chargeCatalog=[{name:'Theft',translation:'盗窃',aliases:[]},{name:'Assault, Second Degree',translation:'二级袭击',aliases:[]},
{name:'Theft in the Second Degree',translation:'二级盗窃罪',aliases:[]},{name:'Criminal Trespass in the First Degree',translation:'一级非法侵入罪',aliases:[]},
{name:'Ambiguous',translation:'甲',aliases:[]},{name:'Ambiguous',translation:'乙',aliases:[]}];
''' + career_display.RENDERER + r'''
const run=(kind,children,tag='div')=>careerDisplayProps(tag,{'data-aat-career-display':kind,children});
const first={type:'span',props:{children:'Juror 2'}};
console.log(JSON.stringify({list:run('charges','Assault, Second Degree, Mystery, Theft').children,
  unknown:run('charges','Ambiguous · Theft').children,
  severity:run('severity','Theft, Unknown · felony').children,
  history:careerDisplayText('Gray — Theft in the Second Degree, Criminal Trespass in the First Degree · felony'),
  precedent:careerDisplayText('City v. Tran'),
  caption:run('caption','State of Blorshington v. Unknown Name').children,
  jury:run('juror',[first,' — ','Unknown Name',', ','Teacher'],'li').children,
  other:run('juror',[first,' — ','Unknown Name',', ','Unknown Job'],'li').children,
  untouched:careerDisplayProps('input',{children:'Theft'})}));
'''
        result = json.loads(subprocess.run(['node', '-e', script], check=True, capture_output=True, text=True, encoding='utf-8').stdout)
        self.assertEqual(result['list'], '二级袭击, Mystery, 盗窃')
        self.assertEqual(result['unknown'], 'Ambiguous · 盗窃')
        self.assertEqual(result['severity'], '盗窃, Unknown · 重罪')
        self.assertEqual(result['history'], 'Gray — 二级盗窃罪, 一级非法侵入罪 · 重罪')
        self.assertNotIn('precedent', result)
        self.assertEqual(result['caption'], '布洛辛顿州 诉 Unknown Name')
        self.assertEqual(result['jury'][2:], ['Unknown Name', ', ', '教师'])
        self.assertEqual(result['other'][2:], ['Unknown Name', ', ', 'Unknown Job'])
        self.assertNotIn('untouched', result)


if __name__ == '__main__':
    unittest.main()
