import copy
import json
import unittest

import engine
import field_usage
import messages
import prompt_profiles


class FieldUsageTests(unittest.TestCase):
    def test_field_and_source_are_both_scoped(self):
        prefix = 'renderer/VersusApp/'
        cases = [
            ('visible data/display property', 'Produced', 'Discovery status'),
            ('visible data/display property', 'Not produced', 'Discovery status'),
            ('visible enum/role', 'lay', 'Witness capacity'),
            ('visible enum/role', 'officer', 'Witness capacity'),
            ('visible data/juror occupation', 'Line cook', "juror's day job"),
            ('visible data/display lookup', 'The State', 'prosecuting party'),
        ]
        for field, source, expected in cases:
            with self.subTest(field=field, source=source):
                self.assertIn(expected, field_usage.describe({'key': prefix + field, 'source': source}))
                self.assertIsNone(field_usage.describe({'key': 'renderer/Other/' + field, 'source': source}))
        self.assertIsNone(field_usage.describe({'key': prefix + 'visible data/display property', 'source': 'Other'}))
        self.assertIsNone(field_usage.describe({'key': prefix + 'visible data/display lookup', 'source': 'Other'}))
        self.assertIsNone(field_usage.describe({'source': 'Produced'}))

    def test_usage_is_per_entry_across_request_modes(self):
        rows = [dict(id='a', source='Produced', key='renderer/VersusApp/visible data/display property', translation='old'),
                dict(id='b', source='Produced', key='renderer/Other/visible data/display property', translation='old')]
        for mode in ('quick', 'context', 'suggestions'):
            with self.subTest(mode=mode):
                text = engine._llm_text(rows, {'prompt': '{text}', 'review_prompt': '{text}'}, 'zh-CN', mode)
                self.assertEqual(text.count('Discovery status of an exhibit'), 1)
                self.assertIn('"id": "a"', text)
                self.assertIn('"id": "b"', text)

    def test_builtin_migration_and_custom_preservation(self):
        for prompt, review in ((engine.V016_PROMPT, engine.V016_REVIEW_PROMPT),
                               (messages.V016_PROMPT_EN, messages.V016_REVIEW_PROMPT_EN),
                               (engine.LEGACY_DEFAULT_PROMPT, engine.LEGACY_DEFAULT_REVIEW_PROMPT),
                               (messages.LEGACY_DEFAULT_PROMPT_EN, messages.LEGACY_DEFAULT_REVIEW_PROMPT_EN)):
            with self.subTest(prompt=prompt[:20]):
                original = {'active_profile': 'model', 'profiles': {'model': {'prompt': prompt, 'review_prompt': review, 'protected_key': 'opaque'}}}
                before = copy.deepcopy(original)
                migrated = prompt_profiles.migrate(original)
                selected = migrated['prompt_profiles'][migrated['active_prompt_profile']]
                self.assertEqual(selected['prompt'], engine.DEFAULT_PROMPT)
                self.assertEqual(selected['review_prompt'], engine.DEFAULT_REVIEW_PROMPT)
                self.assertEqual(original, before)
                self.assertEqual(migrated['profiles']['model']['protected_key'], 'opaque')
                self.assertEqual(prompt_profiles.migrate(migrated), migrated)
        custom = engine.V016_PROMPT + '\nCustom instruction.'
        result = prompt_profiles.migrate({'profiles': {'m': {'prompt': custom, 'review_prompt': 'custom review'}}})
        profile = result['prompt_profiles'][result['active_prompt_profile']]
        self.assertEqual(profile['prompt'], custom)
        self.assertEqual(profile['review_prompt'], 'custom review')

    def test_async_submission_carries_only_matching_field_usage(self):
        from threading import Event
        from unittest.mock import patch
        import tempfile
        import batch_jobs
        from test_batch_jobs import FakeAPI, FakeProject
        for mode in ('quick', 'context'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as root, patch.object(batch_jobs, 'BatchAPI', FakeAPI):
                project = FakeProject(root)
                project.entries[0].update(source='Produced', key='renderer/VersusApp/visible data/display property')
                project.entries[1].update(source='Produced', key='renderer/Other/visible data/display property')
                config = {'provider': 'Custom', 'base_url': 'https://example.com/v1', 'model': 'test', 'batch_size': 2, 'mode': mode, 'context_depth': 0}
                batch_jobs.run(project, config, False, Event(), lambda *args: None)
                contents = [r['body']['messages'][1]['content'] for r in FakeAPI.requests]
                self.assertEqual(sum(c.count('Discovery status of an exhibit') for c in contents), 1)
