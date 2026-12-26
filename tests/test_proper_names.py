import json
import unittest

import engine
import proper_names


def response(key, rows):
    return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({key: rows})}}]}


class ProperNameTests(unittest.TestCase):
    def test_restore_only_matching_masked_street_address_spacing(self):
        entry={'id':'a','source':'Visit 1200 Quarry Road and 4116 Palmer Court.'}
        plan=proper_names.mask_plan(entry)
        self.assertEqual(json.loads(json.dumps(plan)), {'[LOC1]':'Quarry Road','[LOC2]':'Palmer Court'})
        self.assertEqual(proper_names.restore('前往1200[LOC1]及4116[LOC2]。',plan),
                         '前往1200 Quarry Road及4116 Palmer Court。')
        self.assertEqual(engine._validated_translation(entry,'前往1200[LOC1]及4116[LOC2]。',1),
                         '前往1200 Quarry Road及4116 Palmer Court。')
        for bad in ('前往1201[LOC1]及4116[LOC2]。', '前往1200[LOC2]及4116[LOC1]。',
                    '前往1200Quarry Road及4116 Palmer Court。'):
            with self.subTest(bad=bad), self.assertRaises(engine.TranslationError):
                engine._validated_translation(entry,bad,1)
        plan=proper_names.mask_plan({'source':'The Quarry Road location.'})
        self.assertEqual(proper_names.restore('1200[LOC1]',plan),'1200Quarry Road')
        plan=proper_names.mask_plan({'source':'1200 Quarry Road'})
        self.assertEqual(proper_names.restore('91200[LOC1]',plan),'91200Quarry Road')

    def test_street_house_number_is_preserved_without_fixed_order(self):
        source='Visit 4116 Palmer Court and 445 Maple Drive; then return to 4116 Palmer Court.'
        good='前往Palmer Court４１１６号、Maple Drive 445号，再回Palmer Court 4116号。'
        self.assertEqual(proper_names.missing_street_numbers(source,good),[])
        self.assertEqual(proper_names.missing_street_numbers(source,'Palmer Court 4116号、Maple Drive 445号，再回Palmer Court。'),['4116'])
        entry={'id':'a','source':'Visit 4116 Palmer Court.','translation':'前往Palmer Court。'}
        with self.assertRaisesRegex(engine.TranslationError,'门牌号.*4116'):
            engine._validated_translation(entry,'前往Palmer Court。',1)
        with self.assertRaisesRegex(engine.TranslationError,'门牌号'):
            engine._review_row(entry,{'status':'keep','translation':'','reason':''},1)
        self.assertEqual(engine._review_row(entry,{'status':'revise','translation':'Palmer Court ４１１６号','reason':'补门牌'},1)['translation'],'Palmer Court ４１１６号')
        self.assertEqual(entry['translation'],'前往Palmer Court。')

    def test_street_number_detection_does_not_grab_unrelated_numbers(self):
        for source in ('10:30 Palmer Court', '2026-04 Palmer Court', '2026/04 Palmer Court',
                       '4116\nPalmer Court', 'Officer 4116, Palmer Court',
                       '4116 Palmer Courthouse', '4116 Calder', '4116 Other Street'):
            with self.subTest(source=source):
                self.assertEqual(proper_names.missing_street_numbers(source,''),[])
        self.assertEqual(proper_names.missing_street_numbers('4116 Palmer Court','Palmer Court 14116号'),['4116'])

    def test_verified_street_names_keep_number_separate(self):
        addresses = [
            ('1140 Kestrel Street', 'Kestrel Street'), ('1188 Union Ave', 'Union Ave'),
            ('1200 Quarry Road', 'Quarry Road'), ('1242 Elm Street', 'Elm Street'),
            ('1420 Willow Bend Drive', 'Willow Bend Drive'), ('214 Harbor Street', 'Harbor Street'),
            ('400 Halloran Way', 'Halloran Way'), ('4116 Palmer Court', 'Palmer Court'),
            ('445 Maple Drive', 'Maple Drive'),
        ]
        for address, street in addresses:
            with self.subTest(address=address):
                entry = {'id': 'a', 'source': 'Visit ' + address + '.'}
                plan = proper_names.mask_plan(entry)
                self.assertEqual(list(plan.values()), [street])
                self.assertIn(address.split()[0], proper_names.mask_source(entry['source'], plan))
                translation = street + ' ' + address.split()[0] + '号'
                self.assertEqual(proper_names.name_count_difference(entry['source'], translation), ([], []))
                self.assertEqual(engine._validated_translation(entry, translation, 1), translation)
        self.assertEqual(proper_names.find_names('The Court and 071\n\nThe Court'), [])
        self.assertEqual(proper_names.find_names('Maple\nDrive; Halloran Wayward; Palmer; Tech Park Inc.'), [])
        self.assertEqual(proper_names.find_names('445 MAPLE DRIVE and 445 MAPLE DRIVE'), ['MAPLE DRIVE', 'MAPLE DRIVE'])
        self.assertEqual(proper_names.find_names('on Willow Bend Drive'), ['Willow Bend Drive'])

    def test_existing_import_check_keeps_old_translation_compatible(self):
        import backend
        import game
        from types import SimpleNamespace
        entry = {'id': 'a', 'source': 'Visit 445 Maple Drive.'}
        backend._check(entry, '前往枫树大道445号。')
        candidate = game._Candidate(entry['source'], 'test', 'renderer/Main game/span/children', (), 2, 1)
        prepared = game._prepare_translations(SimpleNamespace(_candidates={'a': candidate}),
                                              {'a': '前往枫树大道445号。'})
        self.assertEqual(prepared, [(candidate, '前往枫树大道445号。')])
        with self.assertRaises(engine.TranslationError):
            engine._validated_translation(entry, '前往枫树大道445号。', 1)
        self.assertEqual(engine._validated_translation(entry, '前往Maple Drive 445号。', 1),
                         '前往Maple Drive 445号。')

    def test_boundaries_and_case(self):
        text = "中Ambicity县 AMBICITY Blorshington Calder Calderon xCalder Calder_2 Tolliver Westmere"
        self.assertEqual(proper_names.find_names(text), ["Ambicity", "AMBICITY", "Blorshington", "Calder", "Tolliver", "Westmere"])

    def test_rows_and_custom_template(self):
        entries = [{"id": "a", "source": "Ambicity Ambicity", "action_context": "点击"},
                   {"id": "b", "source": "Court", "action_context": ""}]
        text = engine._llm_text(entries, {"prompt": "{text}"}, "zh-CN", "quick")
        rows = json.loads(text[text.index("["):])
        self.assertEqual(rows[0]["preserve_names"], ["Ambicity", "Ambicity"])
        self.assertEqual(rows[0]["action_context"], "点击")
        self.assertNotIn("preserve_names", rows[1])
        self.assertNotIn("action_context", rows[1])

    def test_custom_prompt_name_instruction_and_plain_unchanged(self):
        entry = {"id": "a", "source": "Ambicity court", "translation": "Ambicity法院"}
        plain = {"id": "b", "source": "Court", "translation": "法院"}
        for mode, setting in (("quick", "prompt"), ("suggestions", "review_prompt")):
            for language, expected in (("zh-CN", "地名占位符必须原样保留且次数不变，周围通名照常翻译。"),
                                       ("en", "Copy each protected place-name placeholder unchanged as often as listed. Translate surrounding generic terms.")):
                config = {setting: "CUSTOM {text}", "ui_language": language}
                self.assertIn(expected, engine._llm_text([entry], config, "zh-CN", mode))
                without = engine._llm_text([plain], config, "zh-CN", mode)
                self.assertNotIn(expected, without)
                self.assertEqual(config[setting], "CUSTOM {text}")

    def test_mask_review_collision_and_restore(self):
        entry = {"id": "a", "source": "State of Blorshington v. {0} [LOC1]", "translation": "州诉{0} [LOC1]"}
        plan = proper_names.mask_plan(entry)
        self.assertEqual(plan, {"[LOCX1]": "Blorshington"})
        text = engine._llm_text([entry], {"review_prompt": "{text}"}, "zh-CN", "suggestions")
        self.assertIn('"source": "State of [LOCX1] v. {0} [LOC1]"', text)
        self.assertIn('"current": "州诉{0} [LOC1]"', text)
        self.assertIn('current violates this rule', text)
        row = {"status": "revise", "translation": "[LOCX1]州诉{0} [LOC1]", "reason": "补地名"}
        self.assertEqual(engine._review_row(entry, row, 1)['translation'], 'Blorshington州诉{0} [LOC1]')
        self.assertEqual(entry['translation'], '州诉{0} [LOC1]')
        with self.assertRaises(engine.TranslationError):
            engine._review_row(entry, dict(row, translation='[LOCX99]州诉{0} [LOC1]'), 1)
        good = dict(entry, translation='Blorshington州诉{0} [LOC1]')
        self.assertIn('[LOCX1]州诉{0} [LOC1]', engine._llm_text([good], {'review_prompt': '{text}'}, 'zh-CN', 'suggestions'))

    def test_keep_and_revise_match_name_counts(self):
        entry = {"id": "a", "source": "Ambicity Ambicity", "translation": "Ambicity Ambicity"}
        self.assertEqual(engine._review_row(entry, {"status": "keep", "translation": "", "reason": ""}, 1)["translation"], "")
        with self.assertRaises(engine.TranslationError):
            engine._review_row(entry, {"status": "revise", "translation": "Ambicity", "reason": "修订"}, 1)
        plain = {"id": "b", "source": "Court", "translation": "Ambicity法院"}
        engine._review_row(plain, {"status": "keep", "translation": "", "reason": ""}, 1)

    def test_counts_and_exact_case(self):
        entry = {"id": "a", "source": "Ambicity Ambicity {x}", "placeholders": ["{x}"]}
        self.assertEqual(engine._validated_translation(entry, "Ambicity县Ambicity市{x}", 1), "Ambicity县Ambicity市{x}")
        for value in ("Ambicity {x}", "Ambicity Ambicity Ambicity {x}", "ambicity Ambicity {x}", "Ambicity Ambicity"):
            with self.subTest(value=value), self.assertRaises(engine.TranslationError):
                engine._validated_translation(entry, value, 1)

    def test_partial_retry(self):
        entries = [{"id": "a", "source": "Ambicity"}, {"id": "b", "source": "Calder"}]
        validate = lambda entry, row, ordinal: engine._validated_translation(entry, row.get("translation"), ordinal)
        result = engine._partial_llm_result("OpenAI", response("translations", [{"id": "a", "translation": "Ambicity县"}, {"id": "b", "translation": "县"}]), entries, "translations", validate)
        self.assertEqual(result.accepted, {"a": "Ambicity县"})
        self.assertIn("地名", result.rejected["b"])
        retry = engine._llm_text(entries[1:], {"retry_feedback": result.rejected, "prompt": "{text}"}, "zh-CN", "quick")
        self.assertIn("retry_feedback", retry)
        self.assertIn("Calder", retry)
        fixed = engine._partial_llm_result("OpenAI", response("translations", [{"id": "b", "translation": "Calder县"}]), entries[1:], "translations", validate)
        self.assertEqual(fixed.accepted, {"b": "Calder县"})

    def test_review_keep_and_revise(self):
        entry = {"id": "a", "source": "Ambicity", "translation": "安比城"}
        with self.assertRaises(engine.TranslationError):
            engine._review_row(entry, {"status": "keep", "translation": "", "reason": ""}, 1)
        result = engine._review_row(entry, {"status": "revise", "translation": "Ambicity市", "reason": "保留地名"}, 1)
        self.assertEqual(result["translation"], "Ambicity市")
        self.assertEqual(entry["translation"], "安比城")

    def test_traditional_markers_xml_and_html(self):
        entry = {"id": "a", "source": "AMBC Calder Ambicity Ambicity {x}", "placeholders": ["{x}"]}
        for xml in (True, False):
            with self.subTest(xml=xml):
                encoded, markers = engine._encode_markers(entry, xml)
                self.assertEqual(markers, ["Calder", "Ambicity", "Ambicity", "{x}"])
                self.assertEqual(engine._decode_markers(encoded, markers, xml), entry["source"])


if __name__ == "__main__":
    unittest.main()
