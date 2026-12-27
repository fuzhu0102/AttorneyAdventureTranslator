"""Pure migration of prompt settings out of model profiles."""
from copy import deepcopy

import engine
import messages
import prompt_legacy_v013
import prompt_legacy_v015
import prompt_legacy_v017
import prompt_legacy_v018b1
import prompt_legacy_v018b3
import prompt_legacy_v018b7
import prompt_legacy_v018b20

_KEYS = ('prompt', 'review_prompt', 'glossary')
REVIEW_PROMPT_BUILTINS = (
    engine.LEGACY_DEFAULT_REVIEW_PROMPT,
    messages.LEGACY_DEFAULT_REVIEW_PROMPT_EN,
    engine.V016_REVIEW_PROMPT,
    messages.V016_REVIEW_PROMPT_EN,
    prompt_legacy_v017.DEFAULT_REVIEW_PROMPT,
    prompt_legacy_v017.DEFAULT_REVIEW_PROMPT_EN,
    prompt_legacy_v018b1.DEFAULT_REVIEW_PROMPT,
    prompt_legacy_v018b1.DEFAULT_REVIEW_PROMPT_EN,
    prompt_legacy_v018b3.DEFAULT_REVIEW_PROMPT,
    prompt_legacy_v018b3.DEFAULT_REVIEW_PROMPT_EN,
    prompt_legacy_v018b7.DEFAULT_REVIEW_PROMPT,
    prompt_legacy_v018b7.DEFAULT_REVIEW_PROMPT_EN,
    prompt_legacy_v018b20.DEFAULT_REVIEW_PROMPT,
    prompt_legacy_v018b20.DEFAULT_REVIEW_PROMPT_EN,
    prompt_legacy_v015.DEFAULT_REVIEW_PROMPT,
    prompt_legacy_v015.DEFAULT_REVIEW_PROMPT_EN,
)
_PRESET_SUFFIXES = (
    ('', ''),
    ('\n庭审用语要准确，证词与反驳要清晰。保留人物之间的语气差异及对白节奏。',
     '\nUse accurate courtroom terms and keep testimony and rebuttals clear. Preserve each character’s tone and the pace of dialogue.'),
    ('\n界面文案尽量简短自然，按钮使用清晰的动词，同一功能的名称始终一致。',
     '\nKeep interface text short and natural. Use clear verbs on buttons and consistent labels for the same feature.'),
)


def _text(value, default=''):
    if not isinstance(value, str):
        return default
    return value


def _comparison(value):
    return value.replace('\r\n', '\n').replace('\r', '\n').replace('\u2028', '\n').replace('\u2029', '\n').replace('\u00a0', ' ')


def normalize(value):
    """Upgrade exact known built-ins without altering custom text."""
    value = value if isinstance(value, dict) else {}
    prompt = _text(value.get('prompt'), engine.DEFAULT_PROMPT)
    for zh, en in _PRESET_SUFFIXES:
        builtin = (prompt_legacy_v013.DEFAULT_PROMPT + zh, prompt_legacy_v013.DEFAULT_PROMPT_EN + en,
                   engine.V016_PROMPT + zh, messages.V016_PROMPT_EN + en,
                   prompt_legacy_v017.DEFAULT_PROMPT + zh, prompt_legacy_v017.DEFAULT_PROMPT_EN + en,
                   prompt_legacy_v018b1.DEFAULT_PROMPT + zh, prompt_legacy_v018b1.DEFAULT_PROMPT_EN + en,
                   prompt_legacy_v018b3.DEFAULT_PROMPT + zh, prompt_legacy_v018b3.DEFAULT_PROMPT_EN + en,
                   prompt_legacy_v018b20.DEFAULT_PROMPT + zh, prompt_legacy_v018b20.DEFAULT_PROMPT_EN + en,
                   engine.DEFAULT_PROMPT + zh, engine.LEGACY_DEFAULT_PROMPT + zh,
                   messages.DEFAULT_PROMPT_EN + en, messages.LEGACY_DEFAULT_PROMPT_EN + en)
        if prompt in builtin:
            prompt = engine.DEFAULT_PROMPT + zh
            break
    review = _text(value.get('review_prompt'), engine.DEFAULT_REVIEW_PROMPT)
    if review in REVIEW_PROMPT_BUILTINS or review == messages.DEFAULT_REVIEW_PROMPT_EN:
        review = engine.DEFAULT_REVIEW_PROMPT
    return {'prompt': prompt, 'review_prompt': review, 'glossary': _text(value.get('glossary'))}


def _base_name(name):
    return name if isinstance(name, str) else '默认'


def migrate(settings):
    """Return an isolated, idempotently migrated settings object."""
    if not isinstance(settings, dict):
        raise TypeError('设置必须是字典。')
    result = deepcopy(settings)
    old_prompt_profiles = result.get('prompt_profiles')
    if old_prompt_profiles is None:
        old_prompt_profiles = {}
    if not isinstance(old_prompt_profiles, dict):
        raise ValueError('提示词方案格式无效。')
    models = result.get('profiles')
    if not isinstance(models, dict):
        models = {}

    groups, signatures, aliases = {}, {}, {}
    default_signature = tuple(normalize({})[key] for key in _KEYS)
    def add(name, value, *, merge):
        text = normalize(value)
        signature = tuple(text[k] for k in _KEYS)
        if merge and signature in signatures:
            return signatures[signature]
        base = '默认' if merge and signature == default_signature else _base_name(name)
        candidate, n = base, 2
        while candidate in groups:
            candidate = f'{base} ({n})'
            n += 1
        groups[candidate] = text
        signatures.setdefault(signature, candidate)
        return candidate

    for name, value in old_prompt_profiles.items():
        if not isinstance(value, dict):
            raise ValueError('提示词方案格式无效。')
        aliases[name] = add(name, value, merge=False)

    model_aliases = {}
    model_items = list(models.items())
    model_items.sort(key=lambda pair: pair[0] != result.get('active_profile'))
    for name, model in model_items:
        if not isinstance(model, dict):
            continue
        if not old_prompt_profiles or any(key in model for key in _KEYS):
            model_aliases[name] = add(name, model, merge=True)
            for key in _KEYS:
                model.pop(key, None)

    if not groups:
        add('默认', {}, merge=True)
    current = aliases.get(result.get('active_prompt_profile'))
    if current is None:
        current = model_aliases.get(result.get('active_profile'))
    if current is None:
        current = next(iter(groups))
    result['prompt_profiles'] = groups
    result['active_prompt_profile'] = current
    return result
