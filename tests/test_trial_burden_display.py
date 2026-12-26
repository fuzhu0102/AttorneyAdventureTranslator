import json
import subprocess
import tempfile
import unittest
from pathlib import Path
import game
import trial_burden_display as burden

class TrialBurdenTests(unittest.TestCase):
    def test_collect_verified_and_reject_unrelated(self):
        template='The law begins with a presumption: {0} proves every element {1}.'
        text=template.replace('{0}','${p}').replace('{1}','${h}')
        data=('function f(E){const p=E?"the plaintiff":"the state",h=E?"a preponderance of the evidence":"beyond a reasonable doubt";return `'+text+'`}').encode()
        root=game._parse(data,'TrialView.js').root_node
        dest={};burden.collect('TrialView',root,data,game._walk,game._name,game._literal,game._record,dest)
        self.assertEqual({c.source for c in dest.values()},set().union(*burden.DOMAINS))
        self.assertEqual(burden.sites(game._parse(data.replace(b"proves every element",b"bears burden"),'x').root_node,data.replace(b"proves every element",b"bears burden"),game._walk,game._name,game._literal),[])

    def test_localize_saved_english_and_isolation(self):
        source='The law begins with a presumption: {0} proves every element {1}.'
        rows=[(game._Candidate(source,'test','renderer/TrialView/game data presumption/text',('{0}','{1}'),2,1),'无罪，除非{0}以{1}证明。')]
        second='The defendant is presumed innocent. {0} proves every element of {1} {2}. {3} bears that burden.'
        rows.append((game._Candidate(second,'test','renderer/TrialView/game data/body',('{0}','{1}','{2}','{3}'),2,1),'{0}就{1}以{2}证明。{3}负担举证责任。'))
        for a,b in [('the state','州方'),('the plaintiff','原告'),('a preponderance of the evidence','优势证据'),('beyond a reasonable doubt','排除合理怀疑')]:
            rows.append((game._Candidate(a,'test',burden.KEY,(),2,1),b))
        with tempfile.TemporaryDirectory() as f:
            p=Path(f);(p/'package.json').write_text('{"type":"module"}')
            (p/'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'facade.js').write_bytes(game._localization('./vendor.js',rows))
            (p/'check.js').write_text("""import assert from 'node:assert/strict';import {localize} from './facade.js';
assert.equal(localize('The law begins with a presumption: the state proves every element beyond a reasonable doubt.'),'无罪，除非州方以排除合理怀疑证明。');
assert.equal(localize('The law begins with a presumption: the plaintiff proves every element a preponderance of the evidence.'),'无罪，除非原告以优势证据证明。');
assert.equal(localize('The defendant is presumed innocent. the State proves every element of assault beyond a reasonable doubt. The State bears that burden.'),'州方就assault以排除合理怀疑证明。州方负担举证责任。');
assert.equal(localize('Unrelated the state sentence.'),'Unrelated the state sentence.');
""",encoding='utf8')
            subprocess.run(['node',str(p/'check.js')],check=True)
