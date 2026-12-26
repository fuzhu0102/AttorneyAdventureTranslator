import shutil,subprocess,tempfile,unittest
from pathlib import Path
import game,sentence_display

@unittest.skipUnless(shutil.which('node'),'Node required')
class SentenceFacadeIntegrationTests(unittest.TestCase):
    def test_components_and_verified_outer_slot(self):
        def c(source,key,tokens=()):return game._Candidate(source,'test',key,tokens,2,1)
        translated=[(c('Case {0} finalized. Sentence: {1}','old/event',('{0}','{1}')),'案件 {0} 已结案。量刑：{1}'),
                    (c('{0} days jail, all suspended',sentence_display.KEY,('{0}',)),'监禁{0}天，全部暂缓'),
                    (c('{0} months probation',sentence_display.KEY,('{0}',)),'缓刑{0}个月')]
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js',translated))
            (p/'t.mjs').write_text('''import assert from 'node:assert/strict';import {j,localize} from './f.js';
const summary='364 days jail, all suspended, 12 months probation';
assert.equal(localize(' '+summary),' 监禁364天，全部暂缓, 缓刑12个月');
assert.equal(localize('Case CR-2026-072 finalized. Sentence: '+summary),'案件 CR-2026-072 已结案。量刑：监禁364天，全部暂缓, 缓刑12个月');
assert.equal(localize(' 案件 CR-2026-072 已结案。量刑：'+summary),' 案件 CR-2026-072 已结案。量刑：监禁364天，全部暂缓, 缓刑12个月');
assert.equal(localize('案件 Not-A-Case 已结案。量刑：'+summary),'案件 Not-A-Case 已结案。量刑：'+summary);
assert.equal(localize('Private notes: '+summary),'Private notes: '+summary);
const input=j.jsx('textarea',{value:summary});assert.equal(input.value,summary);
const editable=j.jsx('p',{contentEditable:true,children:summary});assert.equal(editable.children,summary);
''',encoding='utf8');subprocess.run(['node',str(p/'t.mjs')],check=True)

if __name__=='__main__':unittest.main()
