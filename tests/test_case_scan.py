import unittest
import game


class CaseScanTests(unittest.TestCase):
    def test_notes_dataflow_and_description_extension(self):
        data = (b'function referral(kind,rng){const notes={drugs:['
                b'"Field test at booking was presumptive positive; the crime lab confirmed it.",'
                b'"The jacket was on the seat between the suspect and a passenger."],'
                b'dui:["Breath test administered after the stop."]}[kind]??["Fallback note."];'
                b'const selected=pick(rng,notes,"helper argument is not a note");'
                b'const unrelated={state:["internal-code"]};'
                b'item.description=`${item.description} Run on a rush request for an in-custody filing.`;'
                b'return {investigatorNotes:selected, description:"Existing description."}}')
        found = {}
        game._script_candidates(data, 'release/build/assets/index-abcdef01.js', found, {})
        by_source = {c.source: c for c in found.values()}
        for value in ['Field test at booking was presumptive positive; the crime lab confirmed it.',
                      'The jacket was on the seat between the suspect and a passenger.',
                      'Breath test administered after the stop.', 'Fallback note.',
                      '{0} Run on a rush request for an in-custody filing.']:
            self.assertIn(value, by_source)
        self.assertNotIn('internal-code', by_source)
        self.assertNotIn('helper argument is not a note', by_source)
        self.assertEqual(by_source['Existing description.'].entry()['id'],
            game._sha(game._json_bytes(['renderer/Main game/game data/description',
                                        'Existing description.', ()]))[:32])

    def test_nested_template_only_collects_immediate_return(self):
        data = (b'const evidence={description:`Weight ${(n=>`${n} gram${n===1?"":"s"}`)(value)}.'
                b' ${format(`Internal ${id} secret`)} done.`};')
        found = {}
        game._script_candidates(data, 'release/build/assets/index-abcdef01.js', found, {})
        sources = {item.source for item in found.values()}
        self.assertIn('{0} gram', sources)
        self.assertIn('{0} grams', sources)
        self.assertNotIn('Internal {0} secret', sources)

    def test_sentence_arrays_keep_identifiers_out(self):
        data = (b'const document=["The defendant has the right to a public trial.",'
                b'"The attorney explained every condition of this plea.",'
                b'"internal_identifier", "short label"];'
                b'const commands=["className: something with plenty of words and text.",'
                b'"https://example.com/this/is/not/a/translation."];')
        found, groups = {}, {}
        game._script_candidates(data, 'release/build/assets/index-abcdef01.js', found, groups)
        sources = {item.source for item in found.values()}
        self.assertIn('The defendant has the right to a public trial.', sources)
        self.assertIn('The attorney explained every condition of this plea.', sources)
        self.assertNotIn('internal_identifier', sources)
        self.assertNotIn('className: something with plenty of words and text.', sources)
        self.assertNotIn('https://example.com/this/is/not/a/translation.', sources)

    def test_legal_comparison_court_result_and_trial_arrays(self):
        found = {}
        game._script_candidates(b'const law={id:"law",citation:"CrR 3",title:"Law",'
            b'washington:"Washington law requires a hearing.",general:"Other states may differ."};'
            b'const config={general:"internal-setting"};',
            'release/build/assets/index-abcdef01.js', found, {})
        game._script_candidates(b'const choices=[{id:"mute",text:"Stand mute",'
            b'result:"The court enters a plea of not guilty."}];'
            b'const speech=["Members of the jury, the evidence will show what happened",'
            b'"The defense asks you to consider all of the evidence"];'
            b'const classes=["flex-1 py-2 px-3 rounded text-center text-xs font-bold",'
            b'"bg-slate-900 border-2 px-4 py-2 text-white rounded shadow"];',
            'release/build/assets/TrialView-abcdef01.js', found, {})
        sources = {item.source for item in found.values()}
        for source in ('Washington law requires a hearing.', 'Other states may differ.',
                       'The court enters a plea of not guilty.',
                       'Members of the jury, the evidence will show what happened'):
            self.assertIn(source, sources)
        self.assertNotIn('internal-setting', sources)
        self.assertNotIn('flex-1 py-2 px-3 rounded text-center text-xs font-bold', sources)


if __name__ == '__main__':
    unittest.main()
