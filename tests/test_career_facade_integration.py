import shutil,subprocess,tempfile,unittest
from pathlib import Path
import game,career_display

@unittest.skipUnless(shutil.which('node'),'Node required')
class CareerFacadeTests(unittest.TestCase):
    def test_career_after_generic_and_input_exclusion(self):
        def c(source,key,tokens=()):return game._Candidate(source,'test',key,tokens,2,1)
        translated=[(c('Theft','old'),'盗窃'),(c('felony','old'),'重罪'),(c(career_display.CAPTION_SOURCE,career_display.CAPTION_KEY,('{0}',)),'布州诉{0}')]
        catalog=[{'id':'theft','name':'Theft','aliases':[]}]
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js',translated,catalog=catalog,target='zh-CN'))
            (p/'t.mjs').write_text('''import assert from 'node:assert/strict';import {j,localize} from './f.js';
const a=j.jsx('dd',{'data-aat-career-display':'charges',children:'Theft, Unknown',title:'Theft'});
assert.equal(a.children,'盗窃、Unknown');assert.equal(a.title,'盗窃');assert.equal(a['data-aat-career-display'],undefined);
assert.equal(localize('State of Blorshington v. Jane Doe'),'布州诉 Jane Doe');
assert.equal(localize('State of Blorshington v. Doe, Jane'),'布州诉 Doe, Jane');
assert.equal(localize('State v. Smith, 123 Wn.2d 456'),'State v. Smith, 123 Wn.2d 456');
assert.equal(j.jsx('input',{'data-aat-career-display':'charges',value:'Theft'}).value,'Theft');''',encoding='utf8')
            subprocess.run(['node',str(p/'t.mjs')],check=True)

if __name__=='__main__':unittest.main()
