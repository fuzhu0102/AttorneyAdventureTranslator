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

    def test_navigation_requires_matching_existing_record_identifier(self):
        result, = self.hints('onClick:()=>N(g),"data-testid":`contact-open-${g}`,children:"Open case"')
        self.assertEqual(result, 'Navigation to an existing record or view. No new matter is created or started.')
        result, = self.hints('onClick:()=>show(rowId),"data-testid":`client-open-${rowId}`,children:"View"')
        self.assertIn('existing record', result)
        for props in (
            'onClick:()=>create(),"data-testid":`case-create-${id}`,children:"Open case"',
            'onClick:()=>startNegotiation(id),"data-testid":`offer-start-${id}`,children:"Open negotiation"',
            'onClick:()=>setStatus(id),"data-testid":`case-open-${id}`,children:"Open"',
            'onClick:()=>N(other),"data-testid":`contact-open-${id}`,children:"Open case"',
            'onClick:()=>N(id,true),"data-testid":`contact-open-${id}`,children:"Open case"',
            'children:e.caseNumber||e.title||"Open case"',
        ):
            self.assertFalse(self.hints(props), props)
