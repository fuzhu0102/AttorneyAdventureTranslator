import json
import shutil
import subprocess
import unittest
import charge_ui


@unittest.skipUnless(shutil.which('node'), 'Node required')
class ChargeUiTests(unittest.TestCase):
    def test_interactions(self):
        catalog = [dict(id='dui', name='Driving Under the Influence', translation='酒后驾驶', aliases=['DUI'], aliasOf=''),
                   dict(id='theft', name='Theft', translation='盗窃', aliases=[], aliasOf='')]
        script = charge_ui.javascript(catalog, 'zh-CN').replace('export function ', 'function ')
        script += r'''
const h=(type,props)=>({type,props}); const rt={jsx:h,jsxs:h}; const originalRuntime=rt;
let value='酒后驾驶，unknown';
function draw(){return chargeField(rt,{value,onChange:e=>value=e.target.value},['Theft'])}
function find(n,p){if(!n||typeof n!=='object')return null;if(p(n))return n;let c=n.props?.children;for(const x of Array.isArray(c)?c:[c]){const v=find(x,p);if(v)return v}return null}
let tree=draw();const box=find(tree,n=>n.type==='input' && n.props.type==='checkbox' && !n.props.checked); box.props.onChange();
const selected=value;tree=draw();const search=find(tree,n=>n.type==='input' && n.props.type==='search');
const nodes=[{dataset:{chargeSearch:'theft 盗窃'},hidden:false,style:{}},{dataset:{chargeSearch:'driving 酒后驾驶'},hidden:false,style:{}}];
search.props.onInput({currentTarget:{value:'盗窃',parentElement:{querySelectorAll:()=>nodes}}});
console.log(JSON.stringify({normalized:normalizeCharges('酒驾；Attempted theft、unknown'),selected,hidden:nodes.map(n=>n.hidden),buttons:!!find(tree,n=>n.type==='button' && n.props.type==='button')}));
'''
        result = subprocess.run(['node','-e',script],capture_output=True,text=True,encoding='utf-8',check=True)
        data=json.loads(result.stdout)
        self.assertEqual(data['normalized'],'Driving Under the Influence, Attempted Theft, unknown')
        self.assertEqual(data['selected'],'酒后驾驶, unknown, Theft')
        self.assertEqual(data['hidden'],[False,True])
        self.assertTrue(data['buttons'])

    def test_police_repetition_compact_but_errors_visible(self):
        catalog=[dict(id='theft',name='Theft',translation='盗窃',aliases=[],aliasOf='')]
        script=charge_ui.javascript(catalog,'zh-CN').replace('export function ','function ')
        script+=r"""
const h=(type,props)=>({type,props});const originalRuntime={jsx:h,jsxs:h};
const render=value=>JSON.stringify(chargeField(originalRuntime,{value,onChange:()=>{}},['Theft']));
console.log(JSON.stringify({same:render('Theft'),translated:render('盗窃'),unknown:render('Theft, unknown')}));
"""
        out=subprocess.run(['node','-e',script],capture_output=True,text=True,encoding='utf-8',check=True)
        result=json.loads(out.stdout)
        self.assertIn('警方建议',result['same'])
        self.assertIn('恢复建议',result['same'])
        self.assertNotIn('已识别',result['same'])
        self.assertIn('已识别',result['translated'])
        self.assertIn('未识别罪名',result['unknown'])

    def test_ambiguity_and_privacy(self):
        catalog = [dict(id='a', name='Theft', translation='共同译名', aliases=[], aliasOf=''),
                   dict(id='b', name='Fraud', translation='共同译名', aliases=[], aliasOf='')]
        script = charge_ui.javascript(catalog, 'zh-CN').replace('export function ', 'function ')
        script += r"""
let calls=0;const h=(type,props)=>({type,props});const originalRuntime={jsx:h,jsxs:h};
const wrapped={jsx:()=>{calls++;throw Error('private input leaked')},jsxs:()=>{calls++;throw Error('private input leaked')}};
const tree=chargeField(wrapped,{value:'共同译名',placeholder:'Input',onChange:()=>{}},['Theft']);
console.log(JSON.stringify({ambiguous:normalizeCharges('共同译名'),english:normalizeCharges('theft'),calls,tree}));
"""
        out=subprocess.run(['node','-e',script],capture_output=True,text=True,encoding='utf-8',check=True)
        result=json.loads(out.stdout)
        self.assertEqual(result['ambiguous'],'共同译名')
        self.assertEqual(result['english'],'Theft')
        self.assertEqual(result['calls'],0)
        self.assertIn('存在歧义',out.stdout)

    def test_commas_and_search_display(self):
        catalog=[dict(id='x',name='Assault, Second Degree',translation='二级、袭击',aliases=['Assault, 2nd'],aliasOf='')]
        script=charge_ui.javascript(catalog,'zh-CN').replace('export function ','function ')
        script+=r"""
const h=(type,props)=>({type,props});const originalRuntime={jsx:h,jsxs:h};
let value='';const tree=chargeField(originalRuntime,{value,onChange:e=>value=e.target.value},null);
function find(n,p){if(!n||typeof n!=='object')return null;if(p(n))return n;for(const c of (Array.isArray(n.props?.children)?n.props.children:[n.props?.children])){const x=find(c,p);if(x)return x}return null}
const search=find(tree,n=>n.type==='input'&&n.props.type==='search');const nodes=[{dataset:{chargeSearch:'assault 二级'},style:{},hidden:false},{dataset:{chargeSearch:'fraud'},style:{},hidden:false}];
search.props.onInput({currentTarget:{value:'二级',parentElement:{querySelectorAll:()=>nodes}}});
console.log(JSON.stringify({normalized:normalizeCharges('Assault, 2nd; 未遂二级、袭击'),styles:nodes.map(x=>x.style.display),hidden:nodes.map(x=>x.hidden)}));
"""
        out=subprocess.run(['node','-e',script],capture_output=True,text=True,encoding='utf-8',check=True)
        result=json.loads(out.stdout)
        self.assertEqual(result['normalized'],'Assault, Second Degree, Attempted Assault, Second Degree')
        self.assertEqual(result['styles'],['flex','none'])
        self.assertEqual(result['hidden'],[False,True])

    def test_stable_details_and_ambiguity_choice(self):
        catalog=[dict(id='a',name='Theft',translation='同名',aliases=[],aliasOf=''),dict(id='b',name='Fraud',translation='同名',aliases=[],aliasOf='')]
        script=charge_ui.javascript(catalog,'zh-CN').replace('export function ','function ')
        script+=r"""
const h=(type,props,key)=>({type,props,key});const originalRuntime={jsx:h,jsxs:h};let value='同名';
const draw=()=>chargeField(originalRuntime,{value,onChange:e=>value=e.target.value},null);
const find=(tree,p)=>{if(!tree||typeof tree!=='object')return null;if(p(tree))return tree;for(const x of (Array.isArray(tree.props?.children)?tree.props.children:[tree.props?.children])){const y=find(x,p);if(y)return y}return null};
let before=draw();const key1=find(before,x=>x.type==='details').key;
const choice=find(before,x=>x.type==='button'&&x.props.children.includes('Theft'));choice.props.onClick();
const after=draw();const key2=find(after,x=>x.type==='details').key;
console.log(JSON.stringify({key1,key2,value,normalized:normalizeCharges(value)}));
"""
        out=subprocess.run(['node','-e',script],capture_output=True,text=True,encoding='utf-8',check=True)
        result=json.loads(out.stdout)
        self.assertEqual(result['key1'],result['key2'])
        self.assertEqual(result['key1'],'charge-picker-details')
        self.assertEqual(result['value'],'Theft')
        self.assertEqual(result['normalized'],'Theft')

    def test_traditional_and_non_chinese_locale_labels(self):
        catalog=[dict(id='theft',name='Theft',translation='盗窃',aliases=[],aliasOf='')]
        def render(locale, value, police):
            script=charge_ui.javascript(catalog,locale).replace('export function ','function ')
            script+=r"""
const h=(type,props)=>({type,props});const originalRuntime={jsx:h,jsxs:h};
console.log(JSON.stringify(chargeField(originalRuntime,{value:VALUE,onChange:()=>{}},POLICE)));
""".replace('VALUE',json.dumps(value)).replace('POLICE',json.dumps(police))
            return subprocess.run(['node','-e',script],capture_output=True,text=True,encoding='utf-8',check=True).stdout
        unknown=render('zh-TW','Theft, unknown',['Theft'])
        self.assertIn('警方建議：',unknown)
        self.assertIn('恢復建議',unknown)
        self.assertIn('已識別：',unknown)
        self.assertIn('未識別罪名，提交後可能被判為證據不支持：',unknown)
        self.assertIn('選擇罪名',unknown)
        self.assertIn('搜尋中文、英文或別名',unknown)
        self.assertNotIn('警方建议',unknown)
        self.assertNotIn('未识别罪名',unknown)
        for locale in ('ja','fr-FR'):
            output=render(locale,'Theft, unknown',['Theft'])
            self.assertIn('Police suggestions: ',output)
            self.assertIn('Restore suggestions',output)
            self.assertIn('Recognized: ',output)
            self.assertIn('Unrecognized charge; evidence may not support it: ',output)
            self.assertIn('Choose charges',output)
            self.assertIn('Search charges',output)
            for chinese in ('警方建議：','警方建议：','選擇罪名','选择罪名','未識別罪名','未识别罪名'):
                self.assertNotIn(chinese,output)

if __name__ == '__main__': unittest.main()
