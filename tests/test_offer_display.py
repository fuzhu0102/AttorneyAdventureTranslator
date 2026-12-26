import json, shutil, subprocess, unittest
from types import SimpleNamespace
import game, offer_display as d

DATA = b'''"Plead to ";" recommended";"timeline-entry-description";`Offer sentence: ${d}.`;` / ${n}m supervision`;"task-note-item"'''

class OfferDisplayTests(unittest.TestCase):
    def test_collect_scoped(self):
        dest = {}; d.collect('CaseWorkspaceView', DATA, game._record, dest)
        self.assertEqual({item.source for item in dest.values()}, set(d.NEW_SOURCES))
        other = {}; d.collect('Other', DATA, game._record, other); self.assertFalse(other)
        missing = {}; d.collect('CaseWorkspaceView', DATA.replace(b'task-note-item', b'x'), game._record, missing); self.assertFalse(missing)

    def test_rules_unique_and_slots(self):
        def row(source, value): return (SimpleNamespace(source=source), value)
        self.assertEqual(d.rules([row('{0}m supervision','监管{0}月')]), [('{0}m supervision','监管{0}月')])
        self.assertEqual(d.rules([row('{0}m supervision','监管')]), [])
        self.assertEqual(d.rules([row('no custody','无拘禁'),row('no custody','无需监禁')]), [])

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_display_scope_and_sentence_parts(self):
        rules = [['no custody','无监禁'],['{0}m supervision','监管{0}月'],['{0} day confinement','监禁{0}天'],['{0} days confinement','监禁{0}天'],['{0} month confinement','监禁{0}月'],['{0} months confinement','监禁{0}月'],['Plead to {0} · {1} recommended','就{0}答辩 · 建议{1}'],['Offer sentence: {0}.','建议刑期：{0}。']]
        js = 'const localization={offerRules:'+json.dumps(rules,ensure_ascii=False)+'};const localize=x=>({"Charge A":"罪名甲","Charge B":"罪名乙"}[x]??x);'+d.RENDERER+'''
const assert=require('assert');
const date={type:'div',props:{children:'Made date'}};
assert.deepEqual(offerChildren('div',{className:'text-sm text-slate-200',children:['Plead to ','Charge A, Charge B',' · ','no custody',' recommended',date]}),['就罪名甲, 罪名乙答辩 · 建议无监禁',date]);
assert.equal(offerChildren('p',{className:'timeline-entry-description',children:'Charge A - no custody custody / 12m supervision'}),'罪名甲 - 无监禁 / 监管12月');
assert.equal(offerChildren('p',{className:'timeline-entry-description',children:'1 day custody'}),'监禁1天');
assert.equal(offerChildren('p',{className:'timeline-entry-description',children:'Charge B - 2 months custody'}),'罪名乙 - 监禁2月');
assert.equal(offerChildren('li',{className:'task-note-item',children:'Offer sentence: 12 months custody / 3m supervision.'}),'建议刑期：监禁12月 / 监管3月。');
assert.equal(offerChildren('li',{className:'other',children:'Offer sentence: no custody custody.'}),undefined);
assert.equal(offerChildren('p',{className:'timeline-entry-description',children:'Unknown description'}),undefined);
assert.equal(offerChildren('li',{className:'task-note-item',children:'Offer sentence: 2 years custody.'}),undefined);
'''
        subprocess.run(['node','-e',js],check=True)
