import json
import shutil
import subprocess
import unittest

import case_values
import career_schedule
import game


class CaseValuesTests(unittest.TestCase):
    def test_extract_dynamic_alternatives(self):
        source = b'const x = `${(n=>n===1?"A small baggie":"Two small baggies")(v)} of powder`;'
        tree = game._parse(source, 'test')
        template = next(n for n in game._walk(tree.root_node) if n.type == 'template_string')
        self.assertEqual([v for v, _ in case_values.alternatives(template, source, game._decode_segment)],
                         ['A small baggie', 'Two small baggies'])

    def test_ignores_conditions_and_call_arguments(self):
        source = b'const x = `${check("not displayed") ? "Visible" : "Hidden"} ${format("private argument")}`;'
        tree = game._parse(source, 'test')
        template = next(n for n in game._walk(tree.root_node) if n.type == 'template_string')
        self.assertEqual([v for v, _ in case_values.alternatives(template, source, game._decode_segment)],
                         ['Visible', 'Hidden'])

    def test_reject_fragments_and_legal_identifiers(self):
        for value in ('ies are', 's are', 'y is', 's carry', 'CrR 3.3(c)(2)(i)',
                      'CrRLJ 3.3', ', today', '. Run now', 'icon.active'):
            self.assertFalse(case_values._standalone(value), value)
        for value in ('Cocaine', 'Clear', 'A small baggie', 'Two small baggies'):
            self.assertTrue(case_values._standalone(value), value)

    @unittest.skipUnless(shutil.which('node'), 'node not available')
    def test_nested_rush_and_base(self):
        base = 'State crime lab analysis of the seized substance: methamphetamine, '
        suffix = ' net weight. The analyst is available to testify on notice.'
        rush = ' Run on a rush request for an in-custody filing.'
        rules = [([base, suffix], ['实验室：', 0, '。'], 1, 0),
                 (['', rush], [0, ' 加急。'], 1, 1)]
        js = 'const localization=' + json.dumps({'whole': [], 'templates': rules}) + ';\n'
        js += career_schedule.RENDERER + game._RENDERER.replace('export function localize', 'function localize').split('export const j =')[0]
        js += '\nconsole.log(JSON.stringify([localize(' + json.dumps(base + '1.5 grams' + suffix) + '),localize(' + json.dumps(base + '1.5 grams' + suffix + rush) + ')]));'
        result = subprocess.run(['node', '-'], input=js, capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(result.stdout), ['实验室：1.5 grams。', '实验室：1.5 grams。 加急。'])

if __name__ == '__main__':
    unittest.main()
