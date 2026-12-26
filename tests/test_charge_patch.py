import unittest
import charge_patch
import game


class ChargePatchTests(unittest.TestCase):
    def test_severity_requires_complete_unambiguous_exact_name(self):
        rows = [dict(name='A', severity='MISDEMEANOR'), dict(name='A', severity='MISDEMEANOR'),
                dict(name='B', severity='FELONY'), dict(name='B', severity='MISDEMEANOR'),
                dict(name='C', severity='FELONY'), dict(name='C', severity=''),
                dict(name='D', severity='UNKNOWN'), dict(name='a', severity='FELONY')]
        self.assertEqual(charge_patch.severities(rows), {'A': 'MISDEMEANOR', 'a': 'FELONY'})
        row = {'id': 'abc', 'name': 'A', 'severity': 'MISDEMEANOR'}
        entry = {'source': 'A', 'key': 'renderer/Main game/game data abc/name'}
        self.assertEqual(charge_patch.severity_for_entry(entry, [row]), 'MISDEMEANOR')
        self.assertIsNone(charge_patch.severity_for_entry(dict(entry, key='renderer/Main game/game data other/name'), [row]))
        self.assertIsNone(charge_patch.severity_for_entry(dict(entry, source='B'), [row]))
        self.assertIsNone(charge_patch.severity_for_entry(entry, [row, dict(row, severity='FELONY')]))

    def test_extract_structured_catalog(self):
        entries = [f'x{i}:{{id:"x{i}",name:"Offense {i}"}}' for i in range(29)]
        entries += ['dui:{id:"dui",name:"Driving Under the Influence",altNames:["DUI"],severity:"MISDEMEANOR"}',
                    'drugs:{id:"possession_controlled_substance",name:"Possession of a Controlled Substance"}']
        data = ('const catalog={' + ','.join(entries) + '};').encode()
        rows = charge_patch.catalog(game._parse(data,'sample').root_node,data,game._walk,game._name,game._literal)
        self.assertEqual(len(rows),31)
        self.assertEqual(next(x for x in rows if x['id']=='dui')['aliases'],['DUI'])
        self.assertEqual(charge_patch.severities(rows)['Driving Under the Influence'], 'MISDEMEANOR')

    def test_referral_and_offer_patch_preserve_raw_state(self):
        samples = [
            ('PracticeDashboard-abcdefgh.js', b'import{j as e}from"./react-vendor-abcdefgh.js";const f=({referral:t})=>{const a=t.suggestedCharges.join(", ");const S=a.split(",").map(x=>x.trim());return e.jsx("input",{value:a,"data-tutorial-id":"referral-charges-input",onChange:x=>set(x.target.value)})}',1),
            ('CaseWorkspaceView-abcdefgh.js', b'import{j as e}from"./react-vendor-abcdefgh.js";const f=()=>{const i=state;const x=i.split(",");const P=()=>i.split(",");return e.jsxs("label",{children:["Offered charges",e.jsx("input",{value:i,placeholder:"Offered charge",onChange:x=>set(x.target.value)})]})}',2),
        ]
        for path,data,count in samples:
            with self.subTest(path=path):
                out=charge_patch.patch(data,path,game._parse,game._walk,game._name,game._raw,game._jsx_imports,game._jsx_parts,game._FACADE_NAME)
                game._parse(out,path)
                self.assertEqual(out.count(b'__attorneyNormalizeCharges('),count)
                self.assertEqual(out.count(b'__attorneyChargeField('),1)
                self.assertIn(b'x.target.value',out)
                if count == 1:self.assertIn(b't.suggestedCharges',out)
                else:self.assertIn(b'"aria-label":"Offered charges"',out)

    def test_unrelated_script_untouched(self):
        data=b'const x="unchanged";'
        self.assertEqual(charge_patch.patch(data,'Other-abcdefgh.js',game._parse,game._walk,game._name,game._raw,game._jsx_imports,game._jsx_parts,game._FACADE_NAME),data)


if __name__ == '__main__': unittest.main()
