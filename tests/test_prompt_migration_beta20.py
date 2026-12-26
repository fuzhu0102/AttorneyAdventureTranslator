import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import engine
import prompt_legacy_v018b20 as legacy
import prompt_profiles


class Beta20MigrationTests(unittest.TestCase):
    def test_builtins_and_presets_migrate_exactly(self):
        for prompt, review, index in (
            (legacy.DEFAULT_PROMPT, legacy.DEFAULT_REVIEW_PROMPT, 0),
            (legacy.DEFAULT_PROMPT_EN, legacy.DEFAULT_REVIEW_PROMPT_EN, 1),
        ):
            for zh, en in prompt_profiles._PRESET_SUFFIXES:
                suffix = (zh, en)[index]
                with self.subTest(language=index, suffix=suffix):
                    profile = prompt_profiles.normalize({'prompt': prompt + suffix,
                        'review_prompt': review, 'glossary': '自定义术语 \n'})
                    self.assertEqual(profile['prompt'], engine.DEFAULT_PROMPT + zh)
                    self.assertEqual(profile['review_prompt'], engine.DEFAULT_REVIEW_PROMPT)
                    self.assertEqual(profile['glossary'], '自定义术语 \n')

    def test_changed_character_or_whitespace_is_preserved(self):
        for original in (legacy.DEFAULT_PROMPT, legacy.DEFAULT_PROMPT_EN):
            for suffix in (' ', '\n', 'x'):
                custom = original + suffix
                self.assertEqual(prompt_profiles.normalize({'prompt': custom})['prompt'], custom)
        for original in (legacy.DEFAULT_REVIEW_PROMPT, legacy.DEFAULT_REVIEW_PROMPT_EN):
            custom = original + ' '
            self.assertEqual(prompt_profiles.normalize({'review_prompt': custom})['review_prompt'], custom)


if __name__ == '__main__':
    unittest.main()
