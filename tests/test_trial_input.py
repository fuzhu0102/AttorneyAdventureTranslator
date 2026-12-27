import re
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

# Matches the compressed 0.7.3 TrialView function shape, whose regex literals
# are long patterns and whose regex variables are identified by their labels.
REAL_FIXTURE = r'''const Ls=/(stand|put yourselves?|step) in (his|her|their|the|my client'?s?) shoes|put yourselves? in|imagine (you|if (it|that) were you)|if (it|that) (was|were) (you|your)|how would you feel/,zs=/\bi (personally )?(believe|think|know|promise|assure you|guarantee)\b|\btrust me\b|\bi'?m (telling|sure)\b|\bi'?ve been doing this\b/,Fs=/\b(feel sorry|have mercy|sympathy|pity|think of (his|her|their) (family|children|kids)|(his|her|their) (poor )?(family|children|kids) (need|will))\b/,Ws=/(did ?n['o]?t|never|would ?n'?t|refused to) (testif(y|ied)|t(ake|ook) the stand|t(ell|old) (you|us) (his|her|their) side)/,Xr=/(?:the defense|defendant) (?:did ?n['o]?t|never) (?:call|testify)/;
function Ms(x,a,b){return Math.max(a,Math.min(b,x))}
function Zr(b,h){let x=60,i=[],o=[],r="Analogy",s="";if(r==="Analogy"&&(x+=b.includes(" like ")||b.includes(" as ")?6:2),r==="Rhetorical Questions"&&(x+=b.includes("?")?6:1),r==="Rule of Three"){const L=/first.*second.*third/.test(b);x+=L?6:2}Ls.test(b)&&(i.push("Golden Rule"),x-=12),zs.test(b)&&(i.push("Vouching"),x-=10),Fs.test(b)&&(i.push("Appeal to sympathy"),x-=8),h&&b.includes("prove")&&b.includes("innocent")&&(i.push("Burden Shift"),x-=8),h&&Ws.test(b)&&(i.push("Comment on silence"),x-=14),x=Ms(x,0,100);return {x,i}}
function rebut(t){const s=t.trim().toLowerCase(),a=[];Ws.test(s)?a.push("Comment on the defendant’s right not to testify"):Xr.test(s)&&a.push("Shifts the burden to the defense"),zs.test(s)&&a.push("Vouching"),Ls.test(s)&&a.push("Golden Rule"),Fs.test(s)&&a.push("Appeal to sympathy");let r=50;/\b(doubt|reasonable|defense|counsel)\b/.test(s)&&(r+=15),/\b(evidence|exhibit|testif\w*|witness\w*|heard|told you|saw)\b/.test(s)&&(r+=10);return {x:r,i:a}}
'''

REAL_ASSERTIONS = r'''
const assert=require('node:assert/strict');
assert.equal(Zr('好比',false).x,Zr(' like ',false).x);
assert.equal(Zr('首先其次最后',false).x,Zr('first second third',false).x);
assert.equal(rebut('合理怀疑和证据').x,rebut('合理懷疑和證據').x);
assert.equal(rebut('合理怀疑和证据').x,rebut('reasonable evidence').x);
assert.equal(Zr('设想你是被害人',false).i[0],'Golden Rule');
assert.equal(Zr('我向你保证证人说的都是真的',false).i[0],'Vouching');
assert.equal(Zr('请同情被害人的家人',false).i[0],'Appeal to sympathy');
assert.equal(Zr('被告拒绝作证说明他有罪',true).i[0],'Comment on silence');
assert.ok(Zr('被告必须证明自己无罪',true).i.includes('Burden Shift'));
for (const text of ['不需要证明无罪','不得因被告未作证而推定有罪','我认为证据不足','有人说被告必须证明自己无罪，但我不同意','“被告必须证明自己无罪”是错误的']) assert.deepEqual(Zr(text,true).i,[],text);
assert.deepEqual(rebut('不得因被告未作证而推定有罪').i,[]);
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

    def _run_real_fixture(self, source):
        result=trial_input.patch(source.encode(),'TrialView-B5Gsk3Tg.js','zh-CN')
        self.assertNotEqual(result,source.encode())
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'test.cjs';path.write_text(result.decode()+REAL_ASSERTIONS,encoding='utf8')
            subprocess.run(['node',str(path)],check=True)

    def test_real_073_compressed_regex_declarations_match_and_run(self):
        self.assertNotEqual(trial_input.patch(REAL_FIXTURE.encode(),'TrialView-B5Gsk3Tg.js','zh-CN'),REAL_FIXTURE.encode())
        self._run_real_fixture(REAL_FIXTURE)

    def test_real_073_compressed_identifiers_renamed_still_match_and_run(self):
        renamed=REAL_FIXTURE
        for old,new in (('Ls','rx1'),('zs','fn9'),('Fs','fn8'),('Ws','fn7'),
                        ('b','rx2'),('s','rx3'),('h','rx4'),('r','rx5')):
            renamed=re.sub(r'(?<![\\\w$])'+old+r'(?![\w$])',new,renamed)
        self.assertNotIn('Ls.test',renamed)
        self.assertNotIn('zs.test',renamed)
        self._run_real_fixture(renamed)

    def test_renamed_compressed_identifiers_still_match_and_run(self):
        renamed=FIXTURE
        for old,new in (('Ls','rx1'),('zs','fn9'),('Fs','fn8'),('Ws','fn7'),
                        ('b','rx2'),('s','rx3'),('h','rx4')):
            renamed=re.sub(r'(?<![\\\w$])'+old+r'(?![\w$])',new,renamed)
        self.assertNotIn('Ls.test',renamed)
        result=trial_input.patch(renamed.encode(),'TrialView-test.js','zh-CN')
        self.assertNotEqual(result,renamed.encode())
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
