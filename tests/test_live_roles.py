import unittest
import game
import live_roles

class LiveRolesTests(unittest.TestCase):
    def test_exact_static_role_dictionary_only(self):
        keys=['client','defendant','judge','prosecutor','defense_counsel','supervisor','office','detective']
        body=','.join(key+':"A clear description for the visible role."' for key in keys)
        source=('const roles={'+body+'};const unrelated={judge:"Private"};').encode()
        groups=live_roles.extract(game._parse(source,'test').root_node,source,game._walk,game._name,game._literal)
        self.assertEqual(len(groups),1)
        self.assertEqual(len(groups[0]),8)
        self.assertNotIn('Private',groups[0])

    def test_dynamic_role_value_is_not_collected(self):
        keys=['client','defendant','judge','prosecutor','defense_counsel','supervisor','office','detective']
        body=','.join(key+(':dynamicValue' if key=='judge' else ':"Visible role description."') for key in keys)
        source=('const roles={'+body+'};').encode()
        self.assertEqual(live_roles.extract(game._parse(source,'test').root_node,source,game._walk,game._name,game._literal),[])

if __name__=='__main__':unittest.main()
