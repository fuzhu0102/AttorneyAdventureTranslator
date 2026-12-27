import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
import game, sentence_display as mod

class SentenceDisplayTests(unittest.TestCase):
    def test_collection_is_structurally_guarded(self):
        data=b'''const fmt=e=>{const a=e.jailDays,b=e.suspendedJailDays,c=e.communityCustodyMonths,d=e.probationLength,f=e.communityService,g=e.fines,h=e.restitution;if(e.notes){};return ["all suspended","more suspended"].join(", ");};'''
        rows={};mod.collect('Main game',game._parse(data,'x').root_node,data,game._walk,game._name,game._literal,game._decode_segment,game._record,rows)
        self.assertEqual({x.source for x in rows.values()},set(mod.SOURCES))
        absent={};mod.collect('Other',game._parse(data,'x').root_node,data,game._walk,game._name,game._literal,game._decode_segment,game._record,absent);self.assertFalse(absent)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_currency_units_do_not_repeat_and_unmarked_keeps_dollar(self):
        rules=[('${0} fine','罚款 {0} 美元'),('${0} restitution','赔偿 {0} 美金')]
        script='const localization={sentenceRules:'+json.dumps(rules,ensure_ascii=False)+'};const exact=new Map();'+mod.RENDERER+'''
const assert=require('assert');
assert.equal(sentenceDisplay('$12,345 fine, $5,000 restitution'),'罚款 12,345 美元, 赔偿 5,000 美金');
sentenceRules.set('${0} fine','罚款 {0} USD');
assert.equal(sentenceDisplay('$1,000 fine'),'罚款 1,000 USD');
sentenceRules.set('${0} fine','罚款 ＄{0}');
assert.equal(sentenceDisplay('$1,000 fine'),'罚款 ＄1,000');
sentenceRules.set('${0} fine','罚款 {0}');
assert.equal(sentenceDisplay('$1,000 fine'),'罚款 $1,000');
'''
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'run.cjs';p.write_text(script,encoding='utf8');subprocess.run(['node',str(p)],check=True)

    def test_hearing_candidates_require_verified_formatter(self):
        data=b'''const text="sentencing-hearing";const g=x=>`${x.maxDays} days jail, ${x.suspended} suspended (${x.served} to serve)`;const extra="Conditions: concurrent";'''
        rows={};mod.collect('ExhibitArtView',game._parse(data,'x').root_node,data,game._walk,game._name,game._literal,game._decode_segment,game._record,rows)
        self.assertEqual({x.source for x in rows.values()},set(mod.HEARING_SOURCES))
        missing={};mod.collect('ExhibitArtView',game._parse(b'const s="conditions";','x').root_node,b'const s="conditions";',game._walk,game._name,game._literal,game._decode_segment,game._record,missing);self.assertFalse(missing)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_numeric_pieces_order_notes_and_whitespace(self):
        rules=[('{0} days jail, all suspended','监禁{0}天，全部暂缓'),('{0} day jail','监禁{0}天'),
               ('{0} days jail ({1} more suspended)','监禁{0}天（另缓期{1}天）'),('{0} months confinement','监禁{0}个月'),
               ('{0}m community custody','社区监管{0}个月'),('{0} months probation','缓刑{0}个月'),
               ('{0} hours community service','社区服务{0}小时'),('${0} fine','罚金${0}'),('${0} restitution','赔偿${0}'),('{0}: {1} days jail, {2} suspended ({3} to serve)','{0}：监禁{1}天，暂缓{2}天（实服{3}天）'),('concurrent','并行'),('Conditions: {0}.','条件：{0}。'),('domestic violence intervention treatment','干预治疗'),('no contact with the victim (RCW 10.99.050)','禁止接触（RCW 10.99.050）'),('no firearms, with notice to surrender any (RCW 9.41.040, 9.41.047)','不得持枪（RCW 9.41.040, 9.41.047）')]
        script='const localization={sentenceRules:'+json.dumps(rules,ensure_ascii=False)+',sentenceEnvelopeRules:[["Case {0} finalized. Sentence: {1}","案件 {0} 已结案。量刑：{1}"]]};const exact=new Map([["Theft","盗窃"]]);'+mod.RENDERER+'''
const assert=require('assert');
assert.equal(sentenceDisplay(' 364 days jail, all suspended, 12 months probation'),' 监禁364天，全部暂缓, 缓刑12个月');
assert.equal(sentenceDisplay('1 day jail, 12 months probation, unknown note'),'监禁1天, 缓刑12个月, unknown note');
assert.equal(sentenceDisplay('30 days jail (12 more suspended), 18m community custody, 24 months probation, 40 hours community service, $12,345 fine, $5,000 restitution, note, keep'),'监禁30天（另缓期12天）, 社区监管18个月, 缓刑24个月, 社区服务40小时, 罚金$12,345, 赔偿$5,000, note, keep');
assert.equal(sentenceDisplay('24 months confinement, 12 months probation'),'监禁24个月, 缓刑12个月');
assert.equal(sentenceDisplay('Theft: 364 days jail, 300 suspended (64 to serve); Fraud: 90 days jail, 45 suspended (45 to serve), concurrent. Conditions: 12 months probation, domestic violence intervention treatment, no firearms, with notice to surrender any (RCW 9.41.040, 9.41.047).'),'盗窃：监禁364天，暂缓300天（实服64天）; Fraud：监禁90天，暂缓45天（实服45天）, 并行. 条件：缓刑12个月, 干预治疗, 不得持枪（RCW 9.41.040, 9.41.047）。');
assert.equal(sentenceEnvelope(' 案件 CR-2026-072 已结案。量刑：364 days jail, all suspended, 12 months probation'),' 案件 CR-2026-072 已结案。量刑：监禁364天，全部暂缓, 缓刑12个月');
assert.equal(sentenceEnvelope('案件 Ana Santos 已结案。量刑：364 days jail, all suspended'),undefined);
assert.equal(sentenceDisplay('Names 364 days jail, all suspended'),undefined);
assert.equal(sentenceDisplay('364 days jail, all suspended, $12,34 fine'),'监禁364天，全部暂缓, $12,34 fine');
assert.equal(sentenceDisplay(' 1 day jail, 1 day jail'),' 监禁1天, 1 day jail');
'''
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'run.cjs';p.write_text(script,encoding='utf8');subprocess.run(['node',str(p)],check=True)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_attended_envelope_without_case_number_translates_sentence(self):
        rules=[('{0} days jail, all suspended','监禁{0}天，全部暂缓')]
        envelope=[('Attended {0}. The court pronounced: {1}.','出席了{0}。法庭宣判：{1}。')]
        script='const localization={sentenceRules:'+json.dumps(rules,ensure_ascii=False)+',sentenceEnvelopeRules:'+json.dumps(envelope,ensure_ascii=False)+'};const exact=new Map([["Sentencing Hearing","量刑听证"]]);'+mod.RENDERER+r'''
const assert=require('assert');
assert.equal(sentenceEnvelope('出席了量刑听证。法庭宣判：364 days jail, all suspended。'),'出席了量刑听证。法庭宣判：监禁364天，全部暂缓。');
assert.equal(sentenceEnvelope('Attended Sentencing Hearing. The court pronounced: 364 days jail, all suspended.'),'出席了量刑听证。法庭宣判：监禁364天，全部暂缓。');
assert.equal(sentenceEnvelope('Attended Sentencing Hearing. The court pronounced: unknown text.'),undefined);
'''
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'run.cjs';p.write_text(script,encoding='utf8');subprocess.run(['node',str(p)],check=True)
