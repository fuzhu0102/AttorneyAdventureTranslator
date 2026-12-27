import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import backend
import engine
import messages
import prompt_profiles
import prompt_legacy_v013
import prompt_legacy_v015
import prompt_legacy_v017


class PromptProfileTests(unittest.TestCase):
    def test_legacy_custom_groups_and_active_profile_are_preserved(self):
        custom='自定义\r\n第二行\u00a0保留'
        settings={'active_profile':'B','profiles':{
            'A':{'provider':'Custom','prompt':'自定义\n第二行 保留','review_prompt':'复核','glossary':'术语'},
            'B':{'provider':'Custom','prompt':custom,'review_prompt':'复核','glossary':'术语','protected_key':'encrypted'},
            'C':{'provider':'Ollama','prompt':'different','review_prompt':'复核','glossary':'术语'}}}
        before=copy.deepcopy(settings);result=prompt_profiles.migrate(settings)
        self.assertEqual(settings,before)
        self.assertEqual(len(result['prompt_profiles']),3)
        self.assertEqual(result['prompt_profiles'][result['active_prompt_profile']]['prompt'],custom)
        self.assertTrue(any(p['prompt']=='自定义\n第二行 保留' for p in result['prompt_profiles'].values()))
        self.assertEqual(result['profiles']['B']['protected_key'],'encrypted')
        self.assertFalse(any(k in result['profiles']['B'] for k in ('prompt','review_prompt','glossary')))
        self.assertEqual(prompt_profiles.migrate(result),result)

    def test_beta10_exact_defaults_upgrade_custom_edits_do_not(self):
        variants=((prompt_legacy_v017.DEFAULT_PROMPT,prompt_legacy_v017.DEFAULT_REVIEW_PROMPT),
                  (prompt_legacy_v017.DEFAULT_PROMPT_EN,prompt_legacy_v017.DEFAULT_REVIEW_PROMPT_EN),
                  (engine.V016_PROMPT,engine.V016_REVIEW_PROMPT),
                  (messages.V016_PROMPT_EN,messages.V016_REVIEW_PROMPT_EN))
        for prompt,review in variants:
            for zh,en in prompt_profiles._PRESET_SUFFIXES:
                suffix=en if prompt in (prompt_legacy_v017.DEFAULT_PROMPT_EN,messages.V016_PROMPT_EN) else zh
                with self.subTest(prompt=prompt[:10],suffix=suffix):
                    upgraded=prompt_profiles.normalize({'prompt':prompt+suffix,'review_prompt':review})
                    self.assertEqual(upgraded['prompt'],engine.DEFAULT_PROMPT+zh)
                    self.assertEqual(upgraded['review_prompt'],engine.DEFAULT_REVIEW_PROMPT)
                    for modified in (prompt+suffix+' ',(prompt+suffix).replace('\n','\r\n')):
                        self.assertEqual(prompt_profiles.normalize({'prompt':modified})['prompt'],modified)
                    self.assertEqual(prompt_profiles.normalize({'review_prompt':review+' '})['review_prompt'],review+' ')

    def test_existing_equal_new_profiles_are_not_merged(self):
        group={'prompt':'same','review_prompt':'','glossary':''}
        settings={'profiles':{'model':{'provider':'Custom'}},'prompt_profiles':{'first':group,'second':dict(group)},'active_prompt_profile':'second'}
        result=prompt_profiles.migrate(settings)
        self.assertEqual(list(result['prompt_profiles']),['first','second'])
        self.assertEqual(result['active_prompt_profile'],'second')
        self.assertEqual(prompt_profiles.migrate(result),result)

    def test_builtins_empty_and_legacy_defaults(self):
        settings={'active_profile':'en','profiles':{
            'zh':{'prompt':engine.DEFAULT_PROMPT,'review_prompt':engine.DEFAULT_REVIEW_PROMPT,'glossary':''},
            'en':{'prompt':messages.DEFAULT_PROMPT_EN,'review_prompt':messages.DEFAULT_REVIEW_PROMPT_EN,'glossary':''},
            'empty':{'prompt':'','review_prompt':'','glossary':''}}}
        result=prompt_profiles.migrate(settings)
        self.assertEqual(len(result['prompt_profiles']),2)
        self.assertEqual(result['prompt_profiles'][result['active_prompt_profile']]['prompt'],engine.DEFAULT_PROMPT)
        self.assertIn({'prompt':'','review_prompt':'','glossary':''},result['prompt_profiles'].values())

    def test_legacy_default_is_named_default_not_model_name(self):
        result=prompt_profiles.migrate({'active_profile':'xiaomi-mimo','profiles':{
            'xiaomi-mimo':{'prompt':engine.DEFAULT_PROMPT,'review_prompt':engine.DEFAULT_REVIEW_PROMPT,'glossary':''}}})
        self.assertEqual(list(result['prompt_profiles']),['默认'])
        self.assertEqual(result['active_prompt_profile'],'默认')
        self.assertEqual(prompt_profiles.migrate(result),result)

    def test_active_old_model_with_missing_fields_uses_defaults(self):
        result=prompt_profiles.migrate({'active_profile':'empty','profiles':{
            'custom':{'prompt':'自定义'}, 'empty':{'provider':'Custom'}}})
        self.assertEqual(result['active_prompt_profile'],'默认')
        self.assertEqual(result['prompt_profiles']['默认']['prompt'],engine.DEFAULT_PROMPT)
        self.assertTrue(any(x['prompt']=='自定义' for x in result['prompt_profiles'].values()))
        self.assertEqual(prompt_profiles.migrate(result),result)

    def test_protected_names_and_prompt_only_save_preserve_credentials(self):
        group={'prompt':'custom','review_prompt':'review','glossary':''}
        data={'active_profile':'api_key','profiles':{'api_key':{'provider':'Custom','remember':True,'api_key':'sensitive-value'}},
              'active_prompt_profile':'protected_key','prompt_profiles':{'protected_key':group,'api_key':dict(group),'key_decrypt_failed':dict(group)}}
        with tempfile.TemporaryDirectory() as tmp, patch.object(backend,'DATA',Path(tmp)), patch.object(backend,'LEGACY_DATA',Path(tmp)/'no-legacy'), patch.object(backend,'_protect',side_effect=lambda value,decrypt=False:value[::-1]):
            backend.save_settings(data)
            saved=backend.load_settings()
            self.assertEqual(saved['profiles']['api_key']['api_key'],'sensitive-value')
            self.assertEqual(set(saved['prompt_profiles']),{'protected_key','api_key','key_decrypt_failed'})
            saved['prompt_profiles']['api_key']['prompt']='updated prompt'
            backend.save_settings(saved)
            restored=backend.load_settings()
            self.assertEqual(restored['profiles']['api_key']['api_key'],'sensitive-value')
            self.assertEqual(restored['active_prompt_profile'],'protected_key')
            self.assertEqual(restored['prompt_profiles']['api_key']['prompt'],'updated prompt')
            self.assertNotIn('sensitive-value',(Path(tmp)/'config.json').read_text(encoding='utf8'))

    def test_malformed_prompt_profile_cannot_bypass_credential_cleaning(self):
        with self.assertRaises(ValueError):
            backend._credentials({'prompt_profiles':{'x':{'prompt':'x','review_prompt':'','glossary':'','api_key':'secret'}}},False)
        with self.assertRaises(ValueError):
            backend._merge_protected({'prompt_profiles':{'x':{'prompt':'x','review_prompt':'','glossary':{'api_key':'secret'}}}}, {})
        with self.assertRaises(ValueError):
            backend._credentials({'profiles':{'api_key':'secret'}},False)
        with self.assertRaises(ValueError):
            backend._merge_protected({'profiles':{'protected_key':'secret'}},{})

    def test_v013_and_v015_official_defaults_migrate_exactly(self):
        for prompt, index in ((prompt_legacy_v013.DEFAULT_PROMPT, 0),
                              (prompt_legacy_v013.DEFAULT_PROMPT_EN, 1)):
            for zh, en in prompt_profiles._PRESET_SUFFIXES:
                suffix = (zh, en)[index]
                with self.subTest(prompt=prompt[:16], suffix=suffix):
                    profile = prompt_profiles.normalize({'prompt': prompt + suffix})
                    self.assertEqual(profile['prompt'], engine.DEFAULT_PROMPT + zh)
                    custom = prompt + suffix + ' '
                    self.assertEqual(prompt_profiles.normalize({'prompt': custom})['prompt'], custom)
        for review in (prompt_legacy_v015.DEFAULT_REVIEW_PROMPT,
                       prompt_legacy_v015.DEFAULT_REVIEW_PROMPT_EN):
            self.assertEqual(prompt_profiles.normalize({'review_prompt': review})['review_prompt'],
                             engine.DEFAULT_REVIEW_PROMPT)
            self.assertEqual(prompt_profiles.normalize({'review_prompt': review + ' '})['review_prompt'],
                             review + ' ')

if __name__=='__main__':unittest.main()
