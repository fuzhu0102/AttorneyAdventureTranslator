import json, shutil, subprocess, unittest
import game, relationship_display as r

class RelationshipDisplayTests(unittest.TestCase):
    def fixture(self):
        return b'''const proof='className:"relationship-tracker" .relationships?.prosecutorRapport .relationships?.judgeOpinion "Witness on record" source:"Case record" checkedBy:"Practice system" className:"relationship-list-item-meta"';e.jsxs("span",{className:"relationship-meta-item",children:["Strength: ",v.strength,"/100"]});'''
    def test_collect_patch_are_scoped_and_verified(self):
        data=self.fixture();found={};r.collect('CaseWorkspaceView',data,game._record,found)
        self.assertEqual(len(found),11)
        self.assertIn(b'data-aat-relationship',r.patch(data,'assets/CaseWorkspaceView-x.js'))
        self.assertEqual(r.patch(data,'assets/Other-x.js'),data)
        self.assertEqual(r.patch(data.replace(b'checkedBy:',b'otherBy:'),'assets/CaseWorkspaceView-x.js'),data.replace(b'checkedBy:',b'otherBy:'))
        found={};r.collect('Other',data,game._record,found);self.assertEqual(found,{})
    @unittest.skipUnless(shutil.which('node'),'node required')
    def test_scoped_render_preserves_names_and_unrelated_text(self):
        payload=[['JUDGE','ROLE'],['Strength: ','SCORE: '],['Source: ','ORIGIN: '],['Case record','RECORD'],['By: ','BY: '],['Practice system','SYSTEM']]
        script='const localization={relationshipDisplay:'+json.dumps(payload)+'};'+r.RENDERER+'''
const a=require('node:assert/strict'),m={'data-aat-relationship':true};
a.deepEqual(relationshipDisplay('span',{...m,className:'relationship-list-item-type',children:['icon',' ','JUDGE']}),['icon',' ','ROLE']);
a.deepEqual(relationshipDisplay('span',{...m,className:'relationship-meta-item',children:['Strength: ',50,'/100']}),['SCORE: ',50,'/100']);
a.deepEqual(relationshipDisplay('span',{...m,className:'relationship-meta-item',children:['Source: ','Case record']}),['ORIGIN: ','RECORD']);
a.deepEqual(relationshipDisplay('span',{...m,className:'conflict-meta-item',children:['By: ','Practice system']}),['BY: ','SYSTEM']);
a.equal(relationshipDisplay('span',{className:'relationship-meta-item',children:['Strength: ',50,'/100']}),undefined);
a.equal(relationshipDisplay('span',{...m,className:'relationship-party-name',children:'JUDGE'}),undefined);
a.equal(relationshipDisplay('span',{...m,className:'relationship-meta-item',children:['By: ','JUDGE']}),undefined);
'''
        subprocess.run(['node','-'],input=script,text=True,encoding='utf8',check=True)
