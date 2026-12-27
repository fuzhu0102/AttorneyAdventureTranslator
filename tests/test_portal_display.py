import json, shutil, subprocess, unittest
from types import SimpleNamespace
import game
import portal_display as p

class PortalDisplayTests(unittest.TestCase):
    def test_patch_guard(self):
        data=b'Official Court Record; text:s.content||""; children:o.status, children:r.type, s.author||"PRO SE"'
        self.assertIn(b'__aatPortalContent(s.content||"")',p.patch(data,'MasterDocumentViewer-abc.js'))
        self.assertEqual(p.patch(data,'Other-abc.js'),data)
        self.assertEqual(p.patch(data+data,'MasterDocumentViewer-abc.js'),data+data)
        renamed=data.replace(b's.content',b'$doc.content').replace(b's.author',b'$doc.author').replace(b'o.status',b'case2.status').replace(b'r.type',b'item9.type')
        self.assertIn(b'__aatPortalAuthor($doc)',p.patch(renamed,'MasterDocumentViewer-abc.js'))
        mismatch=renamed.replace(b'$doc.author',b'other.author')
        self.assertEqual(p.patch(mismatch,'MasterDocumentViewer-abc.js'),mismatch)
        wrong_type=renamed.replace(b'item9.type',b'item9.typeLabel')
        self.assertEqual(p.patch(wrong_type,'MasterDocumentViewer-abc.js'),wrong_type)
        self.assertIsNone(p._sites(mismatch))
        self.assertIsNotNone(p._sites(renamed))

    def test_collect_rekeys_categories_and_preserves_existing(self):
        data = b'Official Court Record; text:s.content||""; children:o.status, children:r.type, s.author||"PRO SE"'
        sentinel = object()
        dest = {(p.STATUSES[0], p.STATUS_KEY): sentinel}
        p.collect('MasterDocumentViewer', data, game._record, dest)
        self.assertIs(dest[(p.STATUSES[0], p.STATUS_KEY)], sentinel)
        for source in p.STATUSES[1:]:
            self.assertEqual(dest[(source, p.STATUS_KEY)].key, p.STATUS_KEY)
        for source in p.TYPES:
            self.assertEqual(dest[(source, p.TYPE_KEY)].key, p.TYPE_KEY)
        self.assertIn(('pretrial', p.STATUS_KEY), dest)
        self.assertIn(('charging', p.TYPE_KEY), dest)

    def test_aliases_are_scoped_and_validate_slots(self):
        def e(source,key):return SimpleNamespace(source=source,key=key)
        rows=[(e('charging',p.TYPE_KEY),'T'),(e('charging',p.STATUS_KEY),'wrong'),
              (e(p.HEADER,p.KEY),'bad {0}'),(e('pretrial',p.STATUS_KEY),'S')]
        self.assertEqual(p.aliases(rows),[['type','charging','T'],['status','pretrial','S']])

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_render_generated_and_fail_closed(self):
        labels=[['template',p.HEADER,'H {0}|{1}|{2}|{3}'],['template',p.COUNT,'C {0}|{1}'],
                ['template',p.STATUTE,'S {0}|{1}|{2}'],['template',p.CLOSE,'E {0}'],
                ['template',p.CLOSE_NO_STATUTE,'N {0}'],['agency',p.STATE,'STATE'],
                ['agency','Blorshington Gambling Commission','AGENCY'],['template','Agent {0}','AG {0}'],['status','pretrial','ST'],['type','charging','TY']]
        js='const localization={portalDisplay:'+json.dumps(labels)+'};const chargeCatalog=[{name:"Professional Gambling in the Third Degree",translation:"三级职业赌博罪"}];const exact=new Map();'+p.RENDERER+'''
const assert=require('assert');
const h='State of Blorshington charges Logan Yoon, arising from incident INC-260201-6086 referred by the Blorshington Gambling Commission:';
const end='Contrary to the statutes cited and against the peace and dignity of the State of Blorshington.';
const raw=h+'\\nCount 1: Professional Gambling in the Third Degree, contrary to RCW 9.46.222.\\n'+end;
assert.equal(portalContent(raw),'H STATE|Logan Yoon|INC-260201-6086|AGENCY\\nS 1|三级职业赌博罪|RCW 9.46.222\\nE STATE');
const mixed=h+'\\nCount 1: Unknown.\\nCount 2: Professional Gambling in the Third Degree, contrary to RCW 9.46.222.\\nAgainst the peace and dignity of the State of Blorshington.';
assert.equal(portalContent(mixed),'H STATE|Logan Yoon|INC-260201-6086|AGENCY\\nC 1|Unknown\\nS 2|三级职业赌博罪|RCW 9.46.222\\nN STATE');
assert.equal(portalContent(raw.replace('Count 1:', 'Count 2:')),raw.replace('Count 1:', 'Count 2:'));
assert.equal(portalAuthor({id:'doc-12-referral',type:'affidavit',author:'Agent Logan'}),'AG Logan');assert.equal(portalAuthor({id:'x',type:'affidavit',author:'Agent Logan'}),'Agent Logan');
assert.equal(portalContent(raw.replace('RCW 9.46.222','RCW 69.50.401(1) and (2)(a)')).includes('RCW 69.50.401(1) and (2)(a)'),true);
assert.equal(portalContent('unchanged'), 'unchanged');assert.equal(portalEnum('status','PRETRIAL'),'ST');assert.equal(portalEnum('type','AFFIDAVIT'),'AFFIDAVIT');
'''
        subprocess.run(['node','-e',js],check=True)
if __name__=='__main__':unittest.main()
