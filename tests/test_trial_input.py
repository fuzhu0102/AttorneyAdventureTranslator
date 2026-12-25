import subprocess
import tempfile
from pathlib import Path
import unittest
import trial_input

# Minimal self-contained fixture keeps the same scoring checks as the game.
FIXTURE = r'''const Ls=/golden/,zs=/vouch/,Fs=/sympathy/,Ws=/silence/;
function Zr(b,h){let x=0,i=[];const r="Analogy",s="";
if(r==="Analogy"&&(x+=b.includes(" like ")||b.includes(" as ")?6:2),b.includes("?")&&(x+=1),/first.*second.*third/.test(b)&&(x+=6),Ls.test(b)&&i.push("golden"),zs.test(b)&&i.push("vouch"),Fs.test(b)&&i.push("sympathy"),Ws.test(b)&&i.push("silence"),h&&b.includes("prove")&&b.includes("innocent")&&i.push("burden"),false){} return {x,i};}
function rebut(s){let x=50,i=[];Ws.test(s)&&i.push("silence"),Ls.test(s)&&i.push("golden"),zs.test(s)&&i.push("vouch"),Fs.test(s)&&i.push("sympathy");/\b(doubt|reasonable|defense|counsel)\b/.test(s)&&(x+=15),/\b(evidence|exhibit|testif\w*|witness\w*|heard|told you|saw)\b/.test(s)&&(x+=10);return {x,i}}
'''

class TrialInputTests(unittest.TestCase):
    def test_safe_fallback(self):
        self.assertEqual(trial_input.patch(b'not recognized','TrialView-test.js','zh-CN'),b'not recognized')
        self.assertEqual(trial_input.patch(FIXTURE.encode(),'TrialView-test.js','en'),FIXTURE.encode())

    def test_chinese_and_english_scoring_and_negation(self):
        result=trial_input.patch(FIXTURE.encode(),'TrialView-test.js','zh-CN')
        self.assertNotEqual(result,FIXTURE.encode())
        code=result.decode()+r'''
const assert=require('node:assert/strict');
assert.equal(Zr('好比',false).x,Zr(' like ',false).x);
assert.equal(Zr('首先其次最后',false).x,Zr('first second third',false).x);
assert.equal(rebut('合理怀疑和证据').x,rebut('合理懷疑和證據').x);
assert.equal(rebut('合理怀疑和证据').x,rebut('reasonable evidence').x);
assert.ok(Zr('被告必须证明自己无罪',true).i.includes('burden'));
for (const text of ['不需要证明无罪','不得因被告未作证而推定有罪','我认为证据不足','有人说被告必须证明自己无罪，但我不同意','“被告必须证明自己无罪”是错误的']) assert.deepEqual(Zr(text,true).i,[],text);
assert.deepEqual(rebut('不得因被告未作证而推定有罪').i,[]);
'''
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'test.cjs';path.write_text(code,encoding='utf8');subprocess.run(['node',str(path)],check=True)
