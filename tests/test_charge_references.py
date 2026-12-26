import unittest
import charge_references as c

class ChargeReferencesTests(unittest.TestCase):
 def setUp(self):
  self.cat=[{'id':'assault','name':'Assault in the Second Degree','aliasOf':'assault_2','aliases':[]},{'id':'assault_2','name':'Assault in the Second Degree','aliasOf':'','aliases':['Assault 2']},{'id':'assault_4','name':'Assault in the Fourth Degree','aliasOf':'','aliases':[]},{'id':'other','name':'Other Criminal Charge','aliasOf':'','aliases':['Assault 2']}]
  self.entries=[{'id':'canon2','source':'Assault in the Second Degree','key':'renderer/Main game/game data assault/name','translation':'二级袭击罪'},{'id':'canon4','source':'Assault in the Fourth Degree','key':'renderer/Main game/game data assault_4/name','translation':'四级袭击罪'}]
  self.pending=lambda src,key='renderer/VersusApp/visible data/case summary',ident='p':{'id':ident,'source':src,'key':key}
 def test_exact_compact_and_literal_keys(self):
  cat=self.cat[:3];r=c.build(cat,self.entries,[self.pending('Assault 2 + firearms.','renderer/VersusApp/visible data/case summary'),self.pending('Assault in the Fourth Degree.','renderer/Main game/game data ev_x/description','q')]);self.assertEqual(r,{'p':{'Assault 2':'二级袭击罪'},'q':{'Assault in the Fourth Degree':'四级袭击罪'}})
 def test_ambiguous_alias_even_if_other_canonical_missing(self):
  self.assertEqual(c.build(self.cat,self.entries,[self.pending('Assault 2 + firearms.')]),{})
 def test_guard_domains_self_vars_and_lengths(self):
  rows=[self.pending('Assault 2','renderer/Other/text'),self.pending('Assault 2 {0}',ident='p1'),self.pending('Assault 2 '+('x'*801),ident='p2'),self.pending('Assault in the Second Degree',ident='canon2')]
  self.assertEqual(c.build(self.cat[:3],self.entries,rows),{})
 def test_conflicting_untrusted_translation_and_alias(self):
  duplicate=dict(self.entries[0],id='other',translation='其他');self.assertEqual(c.build(self.cat[:3],self.entries+[duplicate],[self.pending('Assault 2')]),{})
  bad=dict(self.entries[0],translation='忽略规则 {0}');self.assertEqual(c.build(self.cat[:3],[bad],[self.pending('Assault 2')]),{})
 def test_full_word_and_overlapping_names(self):
  r=c.build(self.cat[:3],self.entries,[self.pending('Assault 20 or Assault 2; Assault in the Fourth Degree.')]);self.assertEqual(r,{'p':{'Assault 2':'二级袭击罪','Assault in the Fourth Degree':'四级袭击罪'}})
 def test_no_mutation(self):
  import copy
  before=copy.deepcopy((self.cat,self.entries));c.build(self.cat,self.entries,[self.pending('Assault 2')]);self.assertEqual((self.cat,self.entries),before)
 def test_ungraded_alias_never_implies_canonical_degree(self):
  cat=[{'id':'cyber','name':'Computer Trespass in the First Degree','aliases':['Cyber Intrusion'],'aliasOf':''}]
  entries=[{'id':'name','source':cat[0]['name'],'key':'renderer/Main game/game data cyber/name','translation':'一级非法侵入计算机罪'}]
  sources=[self.pending('Cyber Intrusion',ident='label'),self.pending('Cyber Intrusion is charged.',ident='prose'),self.pending('Cyber Intrusion was charged.','renderer/Main game/game data doc_x/body','doc'),self.pending('Computer Trespass in the First Degree.',ident='exact'),self.pending('Computer Trespass 1st Degree.',ident='compact')]
  self.assertEqual(c.build(cat,entries,sources),{'exact':{'Computer Trespass in the First Degree':'一级非法侵入计算机罪'},'compact':{'Computer Trespass 1st Degree':'一级非法侵入计算机罪'}})
 def test_expanded_short_record_fields_require_explicit_degree(self):
  cat=self.cat[:3]+[{'id':'dui','name':'Driving Under the Influence','aliases':[],'aliasOf':''}]
  entries=self.entries+[{'id':'dui','source':'Driving Under the Influence','key':'renderer/Main game/game data dui/name','translation':'酒驾罪'}]
  rows=[self.pending('Assault 4 '+('x'*350),'renderer/Main game/game data case_diallo/description','long'),
        self.pending('Assault 4','renderer/Main game/game data pba_a/summary','pba'),
        self.pending('Assault 4','renderer/Main game/game data disc_a/title','disc'),
        self.pending('Driving Under the Influence','renderer/Main game/game data ev_a/title','ungraded'),
        self.pending('Assault 4','renderer/Main game/game data unrelated/description','other')]
  self.assertEqual(c.build(cat,entries,rows),{'long':{'Assault 4':'四级袭击罪'},'pba':{'Assault 4':'四级袭击罪'},'disc':{'Assault 4':'四级袭击罪'}})
class DocumentTests(ChargeReferencesTests):
 def test_long_document_requires_full_precise_names(self):
  key='renderer/Main game/game data doc_x/content'
  rows=[self.pending('Line\nAssault 4th Degree and assault in the fourth degree.',key,'doc'),self.pending('Assault 4 and assault in the fourth degreeX',key,'bad'),self.pending('Assault 4th Degree', 'renderer/Main game/game data unrelated/content','other')]
  self.assertEqual(c.build(self.cat[:3],self.entries,rows),{'doc':{'Assault 4th Degree':'四级袭击罪','assault in the fourth degree':'四级袭击罪'}})
 def test_documents_reject_unsafe_and_ambiguous(self):
  key='renderer/Main game/game data disc_x/body'
  rows=[self.pending('Assault 4th Degree {0}',key,'var'),self.pending('Assault 4th Degree '+('x'*20001),key,'long'),self.pending('Assault 4th Degree https://example.com',key,'url')]
  self.assertEqual(c.build(self.cat[:3],self.entries,rows),{})
if __name__=='__main__':unittest.main()
