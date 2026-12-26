from collections import defaultdict
import unittest

import control_usage
import game


class ControlUsageTests(unittest.TestCase):
    def hints(self, props):
        data = ('import {j} from "./react-vendor-12345678.js";'
                'const View=()=>j.jsx("button",{' + props + '});').encode()
        path = 'release/build/assets/View-Abcdef12.js'
        groups = defaultdict(dict)
        game._script_candidates(data, path, {}, groups)
        root = game._parse(data, path).root_node
        aliases, _ = game._jsx_imports(root, data)
        return list(control_usage.collect(path, root, data, aliases, groups,
                                          game._name, game._jsx_parts).values())

    def test_action_disambiguates_short_label_without_sending_code(self):
        result, = self.hints('onClick:()=>hidePanel(null),children:"dismiss"')
        self.assertIn("message", result)
        self.assertNotIn("hidePanel", result)
        self.assertFalse(self.hints('onClick:()=>dismissCase(caseId),children:"dismiss"'))
        self.assertFalse(self.hints('children:"dismiss"'))

    def test_action_target(self):
        result, = self.hints('onClick:()=>send({offerId:item.offerId}),children:"Withdraw"')
        self.assertIn("plea offer", result)
        self.assertFalse(self.hints('onClick:()=>send({caseId:item.caseId}),children:"Withdraw"'))
