"""Recover explicit units and roles after templates have been assembled.

The same grammar applies to JS templates, JSX siblings and synthetic display
templates. It cannot overrule conflicting or more precise producer evidence.
"""
import re


_SLOT = re.compile(r'\{\d+\}')
_UNITS = {
    'days': ('day', 'days', 'd'),
    'hours': ('hour', 'hours', 'hr', 'hrs', 'h'),
    'minutes': ('minute', 'minutes', 'min', 'mins'),
    'months': ('month', 'months', 'mo', 'mos'),
    'weeks': ('week', 'weeks', 'wk', 'wks'),
    'years': ('year', 'years', 'yr', 'yrs'),
    'seconds': ('seconds', 'sec', 'secs'),
}
_DURATION = {short: unit for unit, aliases in _UNITS.items() for short in aliases}
_SUFFIX = re.compile(r'\s*([a-z]+)\b')
_ID = re.compile(r'\b(case|incident)\s+(?:#\s*)?$', re.I)
_RULE = re.compile(r'\s+[1-9]\d?\.\d{1,2}\b(?!\.\d|\s*(?:%|(?:kg|mg|g|grams?|hours?|days?|years?|miles?)\b))', re.I)
_COUNTDOWN = re.compile(r'(\{\d+\})d\s*\((\{\d+\})\)')
_CITATION = re.compile(r'\b(?:court|rules?|trial|motions?|hearing|discovery|CrR|CrRLJ|pursuant|under)\b', re.I)
_POSITION = re.compile(r'\b(question|slide|stage|exhibit|witness|page|level|step|round)\s+$', re.I)
_PAIR = re.compile(r'(\{\d+\})(?:\s+of\s+|\s*/\s*)(\{\d+\})', re.I)
_TEXT_UNITS = re.compile(r'\s*(?:chars?|characters?)\b', re.I)
_TALLY = re.compile(r'\s+(?:[a-z]+ +)?(?:used|left|received|booked|called|reviewed|correct|closed|prepared|asked|agreed)\b', re.I)
_BOOKING = re.compile(r'\bwith\s+(\{\d+\})\s+(?:booked|scheduled|arranged)\s+for\s+(\{\d+\})\s+at\s+(\{\d+\})', re.I)
_CLOCK = re.compile(r'\b(?:today|tomorrow)\s+at\s+(\{\d+\})', re.I)
_DATE_TIME = re.compile(r'\b(?:set|scheduled|booked|arranged)\s+for\s+(\{\d+\})(?:\s+at\s+(\{\d+\}))?', re.I)

# Slot order is established by the display producers, independent of wording.
DISPLAY_TYPES = {'title': 'exhibit title', 'label': 'element of an offense',
                 'objection': 'ground for an objection'}
_LAYOUTS = {
    'renderer/PracticeDashboard/planner deadline': ('scheduled activity', 'case number'),
    'renderer/VersusApp/court introduction': ('defendant name', 'number of criminal charges'),
    'renderer/Main game/communication duration': ('complete contact report', 'number of hours'),
    'renderer/ArraignmentOverlay/recorded appearance title': ('person appearing in court',),
}


def booking(source):
    return _BOOKING.search(source)


def _layout(entry, slots):
    key, source = entry.get('key', ''), entry['source']
    if entry.get('context_kind') == 'shared':
        return {}
    if str(entry.get('action_context', '')).startswith('Countdown showing'):
        match = _COUNTDOWN.search(source)
        if match:
            return {match[1]: 'number of days remaining', match[2]: 'deadline date'}
    types = entry.get('display_slots')
    if types and len(types) == len(slots) and any(t in DISPLAY_TYPES for t in types):
        roles = [DISPLAY_TYPES.get(t) for t in types]
    elif key == 'renderer/PracticeDashboard/calendar accessibility':
        roles = ['day of month', 'number of scheduled events']
        if source.startswith('{'):
            roles.insert(0, 'weekday')
    elif key == 'renderer/CaseWorkspaceView/court deadline':
        roles = ['hearing title', 'hearing date']
        if len(slots) == 3:
            roles.insert(1, 'number of days remaining')
    elif key == 'renderer/career/report display':
        booked = booking(source)
        if booked:
            return dict(zip(booked.groups(), ('interview participant name', 'appointment date', 'time of day')))
        if 'first appearance' not in (entry.get('context') or '').lower():
            return {}
        result = {}
        for match in _DATE_TIME.finditer(source):
            result[match[1]] = 'hearing date'
            if match[2]:
                result[match[2]] = 'time of day'
        for match in _CLOCK.finditer(source):
            result[match[1]] = 'time of day'
        return result
    else:
        roles = _LAYOUTS.get(key, ())
    if len(slots) > len(roles):
        return {}
    return {slot[0]: role for slot, role in zip(slots, roles) if role}


def _local(left, right, source):
    if left.rstrip().endswith('$'):
        return 'amount in dollars'
    if right.lstrip().startswith('%'):
        return 'percentage'
    word = _SUFFIX.match(right)
    if word and word[1] == 'min' and re.search(r'(?:\{\d+\}|\d+)\s*/\s*$', left):
        # A ratio followed by "min" can denote a minimum. Require producer
        # evidence to pick a dimension, even if another row uses minutes.
        return None
    if word and word[1] in _DURATION:
        return 'number of ' + _DURATION[word[1]]
    if _TEXT_UNITS.match(right) or re.match(r'\s*/\s*\d+\s*(?:chars?|characters?)\b', right, re.I):
        return 'character count'
    if re.match(r'\s*/\s*100\b(?![./]\d)', right):
        return 'score on a 100-point scale'
    if _RULE.match(right) and _CITATION.search(source):
        return 'court rule abbreviation before the rule number'
    # Do not infer an identifier merely from e.g. "in case {0} happens".
    label = _ID.search(left)
    if label and not re.search(r'\bin case\s+$', left, re.I):
        if re.match(r'(?:$|[.,:;)\]!?]|\s+[—(])', right):
            return 'case number or case identifier' if label[1].lower() == 'case' else 'incident identifier'
    return None


def enrich(entry, inferred, blocked=()):
    source = entry.get('source', '')
    slots = list(_SLOT.finditer(source))
    if not slots or [m[0] for m in slots] != ['{%d}' % i for i in range(len(slots))]:
        return inferred
    result = dict(inferred)
    layout = _layout(entry, slots)
    for m in slots:
        if m[0] in blocked or m[0] in result:
            continue
        role = layout.get(m[0]) or _local(source[:m.start()], source[m.end():], source)
        if role:
            result[m[0]] = role
    for pair in _PAIR.finditer(source):
        first, total = pair.groups()
        if any(t in blocked or t in inferred for t in (first, total)):
            continue
        left, right = source[:pair.start()], source[pair.end():]
        position = _POSITION.search(left)
        if _TEXT_UNITS.match(right) and result.get(total) == 'character count':
            result.setdefault(first, 'current character count')
            result[total] = 'reference character count'
        elif position and first not in result and total not in result:
            noun = position[1].lower()
            result[first] = 'current ' + noun + ' number'
            result[total] = 'total number of ' + noun + ('es' if noun.endswith('s') else 's')
        elif first not in result and total in result and result[total].startswith('number of '):
            result[first] = result[total] + ' out of the stated total'
        elif _TALLY.match(right) and first not in result and total not in result:
            result[first] = 'count in the indicated subset'
            result[total] = 'total count'
    return result
