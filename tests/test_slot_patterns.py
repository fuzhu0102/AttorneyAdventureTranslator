import unittest

import engine
import slot_patterns
import slot_semantics


def meanings(source, **kwargs):
    return slot_semantics.describe(dict(source=source, **kwargs), {})


class SlotPatternTests(unittest.TestCase):
    def test_units_transfer_to_synthetic_templates_without_weakening_conflict_guard(self):
        source = 'Time {0} of {1} hours, fee $' + '{2}'
        self.assertEqual(meanings(source), {
            '{0}': 'number of hours out of the stated total',
            '{1}': 'number of hours', '{2}': 'amount in dollars'})
        self.assertEqual(slot_semantics.describe({'source':source}, {
            source: {(None, None, 'balance'), (None, 'hours worked', 'balance')}
        }), {'{2}':'balance'})
        self.assertEqual(meanings('Payment {0} of {1} or {0}%'), {})
        self.assertEqual(meanings('Value {1}d'), {})

    def test_units_need_boundaries_and_context(self):
        self.assertEqual(meanings('Within {0} months, {1} min'), {
            '{0}': 'number of months', '{1}': 'number of minutes'})
        self.assertIn('rule', meanings('Hearing under {0} 4.1(a)')['{0}'])
        for source in ('Filed in case {0}.', '{0} daily', '{0} manager',
                       '{0} 3.5', 'Court received {0} 3.5 grams', '{0} / {1}', '{0} / 1000'):
            with self.subTest(source=source):
                self.assertFalse(meanings(source))

    def test_progress_position_not_total(self):
        self.assertEqual(meanings('Witness {0} of {1}'), {
            '{0}': 'current witness number', '{1}': 'total number of witnesses'})
        self.assertEqual(meanings('{0}/{1} reviewed')['{1}'], 'total count')
        self.assertEqual(meanings('Day {0} of the month'), {})

    def test_ambiguous_units_do_not_override_measured_quantities(self):
        self.assertEqual(meanings('Limit {0} / {1} min'), {})
        self.assertEqual(meanings('Time {0}/{1} minutes')['{1}'], 'number of minutes')
        self.assertEqual(meanings('Input {0}/{1} chars')['{0}'], 'current character count')
        self.assertEqual(meanings('Input {0}/80 characters')['{0}'], 'character count')
        self.assertEqual(meanings('Input {0}/80 characterizations'), {})
        explicit = {'{0}':'character count', '{1}':'minimum required character count'}
        self.assertEqual(slot_patterns.enrich({'source':'Length {0}/{1} min'}, explicit), explicit)

    def test_display_and_calendar_roles_do_not_cross_boundaries(self):
        key = 'renderer/PracticeDashboard/calendar accessibility'
        self.assertEqual(meanings('{0} {1}, {2} events', key=key), {
            '{0}': 'weekday', '{1}': 'day of month', '{2}': 'number of scheduled events'})
        self.assertEqual(meanings('Day {0}', key=key, context_kind='shared'), {})
        self.assertEqual(meanings('Day {0}', key='renderer/Other/calendar accessibility'), {})
        self.assertEqual(meanings('{0} / {1}', display_slots=['opaque','title']), {'{1}':'exhibit title'})
        self.assertEqual(meanings('{0} / {1}', display_slots=['title']), {})
        self.assertEqual(meanings('Window {0}d ({1})'), {'{0}':'number of days'})
        self.assertEqual(meanings('Window {0}d ({1})', action_context='Countdown showing days remaining and a date.'),
                         {'{0}':'number of days remaining', '{1}':'deadline date'})

    def test_booking_expansion_and_both_prompt_paths(self):
        entry = dict(id='x', source='Meeting with {0} scheduled for {1} at {2}.',
                     key='renderer/career/report display', translation='旧译')
        bound = slot_patterns.enrich(entry, {})
        self.assertEqual(bound['{2}'], 'time of day')
        self.assertNotIn('{2}', slot_patterns.enrich(dict(entry, key='renderer/Other/meeting'), {}))
        for mode in ('context', 'suggestions'):
            prompt = engine._llm_text([dict(entry, slot_meanings=bound)], {}, 'zh-CN', mode)
            self.assertIn('time of day', prompt)
            self.assertIn('appointment date', prompt)
