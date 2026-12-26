"""Connect tutorial navigation to the visible dashboard labels in this project."""
import re

_TAB = re.compile(r'\b(?:Desk|Caseload|Intake|Practice|Analytics|Finances|Career|Contacts)\b(?! strip| Management)')
_OFFICE_NAV = re.compile(r'\b(?:click|open|go to|back to|return to)\s+(?:(?:the|your)\s+)?["“]?Office\b["”]?(?![\w\s]*\b(?:of|for)\b)', re.I)
_DECLINE_PAIR = re.compile(r'\bdecline (?:it|the referral)\b', re.I)
_SEND_BACK = re.compile(r'\bsend (?:it |the (?:referral|packet) )?back for (?:more|further) investigation\b', re.I)
_FILE_OR_DECLINE = re.compile(r'\bfile an information or decline the referral\b', re.I)
_QUOTED_NAV = re.compile(r'\b(?:submit\s+(?:it|the\s+\w+)\s+with|by\s+clicking|under|in|on|click|open|select|choose|press|visit|go to|switch to)\s+(?:the\s+)?[\"“]([^\"”\n]{1,80})[\"”]', re.I)
_UI_KEY = re.compile(r'^renderer/(?!TutorialManager/)[^/]+/(?:h[1-6]|button|component [^/]*(?:btn|button)|section [^/]+)/(?:(?:children)|(?:aria-label))$')
_STRONG_QUOTED_NAV = re.compile(r'\b(?:click|open|select|choose|press|by\s+clicking|submit\s+(?:it|the\s+\w+)\s+with)\s+(?:the\s+)?[\"“]([^\"”\n]{1,45})[\"”]', re.I)
_COMPONENT_KEY = re.compile(r'^renderer/(?!TutorialManager/)[^/]+/component [^/]+/children$')
_PLAIN_NAV = re.compile(r'^(?:Click|Press|Select) ([A-Za-z][A-Za-z0-9 &\'’:-]{1,43}[A-Za-z0-9])\.$')
_PLAIN_BUTTON = re.compile(r'^renderer/(?!TutorialManager/)[^/]+/(?:button|component(?: [^/]+)?)/children$')
_NAV = re.compile(r'\b(?:tabs?|view|click|open|switch|go to|back to|along the top|one tab over)\b', re.I)


def build(entries, pending):
    guides = [e for e in pending if str(e.get('key', '')).startswith('renderer/TutorialManager/')
              and isinstance(e.get('source'), str) and _NAV.search(e['source']) and _TAB.search(e['source'])]
    office_guides = [e for e in pending if str(e.get('key', '')).startswith('renderer/TutorialManager/')
                     and isinstance(e.get('source'), str) and _OFFICE_NAV.search(e['source'])]
    referral_guides = [e for e in pending if str(e.get('key', '')).startswith('renderer/PracticeDashboard/')
                       and isinstance(e.get('source'), str) and ((_DECLINE_PAIR.search(e['source'])
                       and _SEND_BACK.search(e['source'])) or _FILE_OR_DECLINE.search(e['source']))]
    quoted_guides = [e for e in pending if str(e.get('key', '')).startswith('renderer/TutorialManager/')
                     and isinstance(e.get('source'), str) and _QUOTED_NAV.search(e['source'])]
    plain_guides = [e for e in pending if str(e.get('key', '')).startswith('renderer/TutorialManager/')
                    and isinstance(e.get('source'), str) and _PLAIN_NAV.fullmatch(e['source'])
                    and len(_PLAIN_NAV.fullmatch(e['source']).group(1).split()) >= 2]
    if not (guides or office_guides or referral_guides or quoted_guides or plain_guides):
        return {}
    labels = {}
    for e in entries:
        title, text = e.get('source'), e.get('translation')
        if not isinstance(title, str) or not (_TAB.fullmatch(title) or title == 'Office'):
            continue
        if not str(e.get('key', '')).startswith('renderer/PracticeDashboard/'):
            continue
        if isinstance(text, str) and re.fullmatch(r"[\w '’·&-]{1,45}", text) and text.strip():
            labels.setdefault(title, set()).add(text.strip())
    unique = {k: next(iter(v)) for k, v in labels.items() if len(v) == 1}
    result = {}
    for e in guides:
        matches = {s: unique[s] for s in _TAB.findall(e['source']) if s in unique}
        if matches:
            result[e['id']] = matches
    if 'Office' in unique:
        for e in office_guides:
            result.setdefault(e['id'], {})['Office'] = unique['Office']
    quoted_sources = {m.group(1) for e in quoted_guides for m in _QUOTED_NAV.finditer(e['source'])}
    strong_sources = {m.group(1) for e in quoted_guides for m in _STRONG_QUOTED_NAV.finditer(e['source'])}
    quoted_labels = {}
    for e in entries or ():
        source, translation = e.get('source'), e.get('translation')
        if (source in quoted_sources and (_UI_KEY.fullmatch(str(e.get('key', '')))
                or (source in strong_sources and _COMPONENT_KEY.fullmatch(str(e.get('key', '')))
                    and re.fullmatch(r"[A-Za-z][A-Za-z0-9 '’:&-]{0,44}", source)))
                and isinstance(translation, str) and translation.strip()):
            quoted_labels.setdefault(source, set()).add(translation.strip())
    for e in quoted_guides:
        for m in _QUOTED_NAV.finditer(e['source']):
            choices = quoted_labels.get(m.group(1), set())
            if m.group(1) in strong_sources and not _STRONG_QUOTED_NAV.search(m.group(0)):
                choices = {e['translation'].strip() for e in entries or () if e.get('source') == m.group(1)
                           and _UI_KEY.fullmatch(str(e.get('key', ''))) and isinstance(e.get('translation'), str) and e['translation'].strip()}
            if len(choices) == 1:
                result.setdefault(e['id'], {})[m.group(1)] = next(iter(choices))
    for e in plain_guides:
        title = _PLAIN_NAV.fullmatch(e['source']).group(1)
        choices = {item['translation'].strip() for item in entries or ()
                   if item.get('source') == title and _PLAIN_BUTTON.fullmatch(str(item.get('key', '')))
                   and isinstance(item.get('translation'), str) and item['translation'].strip()}
        if len(choices) == 1:
            result.setdefault(e['id'], {})[title] = next(iter(choices))
    decline = {e['translation'].strip() for e in entries
               if e.get('key') == 'renderer/PracticeDashboard/component referral-decline-btn/children'
               and e.get('source') == 'Decline' and isinstance(e.get('translation'), str)
               and re.fullmatch(r"[\w '’·&-]{1,45}", e['translation']) and e['translation'].strip()}
    if len(decline) == 1:
        for e in referral_guides:
            result.setdefault(e['id'], {})['Decline'] = next(iter(decline))
    return result
