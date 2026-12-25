import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import game
import plurals


def nodes(source, kind):
    data = source.encode()
    tree = game._parse(data, "plural test")
    return data, [node for node in game._walk(tree.root_node) if node.type == kind]


class PluralTests(unittest.TestCase):
    def test_conditional_words_and_suffix(self):
        source = '`${n} ${n===1?"suspect is":"suspects are"} in custody.`'
        data, templates = nodes(source, "template_string")
        self.assertEqual(plurals.template_variants(templates[0], data, game._literal, game._decode_segment), [
            ("{0} suspect is in custody.", ("{0}",)), ("{0} suspects are in custody.", ("{0}",))])
        source = '`${n} gram${n===1?"":"s"}`'
        data, templates = nodes(source, "template_string")
        self.assertEqual([v[0] for v in plurals.template_variants(templates[0], data, game._literal, game._decode_segment)], ["{0} gram", "{0} grams"])

    def test_react_sequence_and_non_plural_condition(self):
        data, arrays = nodes('["Read the evidence (",n," item",n===1?"":"s",")"]', "array")
        self.assertEqual([x[0] for x in plurals.sequence_variants(arrays[0].named_children, data, game._literal)],
                         ["Read the evidence ({0} item)", "Read the evidence ({0} items)"])
        data, templates = nodes('`${n} ${ready?"yes":"no"}`', "template_string")
        self.assertEqual(plurals.template_variants(templates[0], data, game._literal, game._decode_segment), [])

    def test_repeated_count_branches_are_correlated(self):
        data, templates = nodes('`${n} item${n===1?"":"s"} ${n!==1?"were":"was"} found`', "template_string")
        values = [v[0] for v in plurals.template_variants(templates[0], data, game._literal, game._decode_segment)]
        self.assertEqual(values, ["{0} item was found", "{0} items were found"])

    def test_same_count_different_comparisons_are_correlated(self):
        data, templates = nodes('`${n} ${n===1?"single":"other"} ${n>1?"many":"not many"}`', "template_string")
        values = [v[0] for v in plurals.template_variants(templates[0], data, game._literal, game._decode_segment)]
        self.assertNotIn("{0} single many", values)
        self.assertIn("{0} single not many", values)
        self.assertIn("{0} other many", values)

    def test_no_empty_static_variant(self):
        data, templates = nodes('`${n}${n===1?"":""}`', "template_string")
        self.assertEqual(plurals.template_variants(templates[0], data, game._literal, game._decode_segment), [])

    def test_real_greater_than_one_count(self):
        data, templates = nodes('`${r} discovery dispute${r>1?"s":""} unresolved`', "template_string")
        self.assertEqual([v[0] for v in plurals.template_variants(templates[0], data, game._literal, game._decode_segment)],
                         ["{0} discovery disputes unresolved", "{0} discovery dispute unresolved"])

    def test_zero_branch_with_display_words(self):
        data, templates = nodes('`Status: ${n===0?"none":"some"}`', "template_string")
        self.assertEqual([v[0] for v in plurals.template_variants(templates[0], data, game._literal, game._decode_segment)],
                         ["Status: none", "Status: some"])

    def test_nested_template_is_discoverable(self):
        data, templates = nodes('`${(n=>`${n} gram${n===1?"":"s"}`)(weight)}`', "template_string")
        expanded = [pair[0] for template in templates for pair in plurals.template_variants(template, data, game._literal, game._decode_segment)]
        self.assertEqual(expanded, ["{0} gram", "{0} grams"])

    def test_new_singular_template_beats_old_on_equal_fixed_length(self):
        candidates = [
            (game._Candidate("{0} day{1} left", "test", "old", ("{0}", "{1}"), 2, 1), "OLD {0} {1}"),
            (game._Candidate("{0} day left", "test", "new", ("{0}",), 2, 1), "NEW {0}"),
        ]
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "package.json").write_text('{"type":"module"}', encoding="utf8")
            (folder / "vendor.js").write_text('export const j={};', encoding="utf8")
            (folder / "facade.js").write_bytes(game._localization('./vendor.js', candidates))
            (folder / "check.js").write_text('import {localize} from "./facade.js"; console.log(localize("1 day left"));', encoding="utf8")
            result = subprocess.run(["node", str(folder / "check.js")], capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), "NEW 1")

    def test_node_rendering(self):
        variants = [("{0} suspect is in custody.", "ONE {0}"), ("{0} suspects are in custody.", "MANY {0}"),
                    ("Read the evidence ({0} item)", "READ {0}"), ("Read the evidence ({0} items)", "READ {0}")]
        candidates = [(game._Candidate(source, "test", "test", ("{0}",), 2, 3), translated)
                      for source, translated in variants]
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / 'package.json').write_text('{"type":"module"}', encoding='utf8')
            (folder / 'vendor.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};', encoding='utf8')
            (folder / 'facade.js').write_bytes(game._localization('./vendor.js', candidates))
            (folder / 'check.js').write_text('''import {localize,j} from './facade.js';
const result=[localize(`${1} ${1===1?"suspect is":"suspects are"} in custody.`),
localize(`${2} ${2===1?"suspect is":"suspects are"} in custody.`),
j.jsxs("span",{children:["Read the evidence (",4," item",4===1?"":"s",")"]}).children.join("")];
console.log(JSON.stringify(result));''', encoding='utf8')
            result = subprocess.run(['node', str(folder / 'check.js')], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), ['ONE 1', 'MANY 2', 'READ 4'])

if __name__ == '__main__':
    unittest.main()
