"""Fictional place names verified in the game text."""

import re
from collections import Counter

# Curated from complete street addresses in the original game.  Protect the
# street, not its house number, so a translation may reorder the address.
STREET_NAMES = (
    'Kestrel Street', 'Union Ave', 'Quarry Road', 'Elm Street',
    'Willow Bend Drive', 'Harbor Street', 'Halloran Way',
    'Palmer Court', 'Maple Drive',
)
_NAMES = ('Ambicity', 'Blorshington', 'Calder', 'Tolliver', 'Westmere') + STREET_NAMES
MATCH_EXPRESSION = r'(?i:(?<![A-Za-z0-9_])(?:' + '|'.join(map(re.escape, _NAMES)) + r')(?![A-Za-z0-9_]))'
_PATTERN = re.compile(MATCH_EXPRESSION)
_ADDRESS = re.compile(r'(?<![A-Za-z0-9_:/\.\-０-９])([0-9０-９]{1,6})[ \t]+(?i:(?:'
                      + '|'.join(map(re.escape, STREET_NAMES)) + r'))(?![A-Za-z0-9_])')
_DIGITS = str.maketrans('０１２３４５６７８９', '0123456789')
_NUMBER = re.compile(r'(?<![0-9])[0-9]+(?![0-9])')


def missing_street_numbers(source, translation):
    """Require literal house numbers without imposing an address word order."""
    expected = Counter(m.group(1).translate(_DIGITS) for m in _ADDRESS.finditer(source))
    if not expected:
        return []
    actual = Counter(_NUMBER.findall(translation.translate(_DIGITS)))
    return list((expected - actual).elements())

def find_names(text):
    """Return every occurrence in source order, preserving original spelling."""
    return [match.group() for match in _PATTERN.finditer(text)]

def name_count_difference(source, translation):
    """Return missing and extra occurrences, with exact case."""
    expected = Counter(find_names(source))
    if not expected:
        return [], []
    actual = Counter(find_names(translation))
    return list((expected - actual).elements()), list((actual - expected).elements())


class _MaskPlan(dict):
    """Mapping serialized to the model, with local-only address metadata."""
    def __init__(self, values, address_numbers):
        super().__init__(values)
        self.address_numbers = address_numbers


def mask_plan(entry):
    """Build reproducible markers that cannot collide with input material."""
    source = entry['source']
    names = find_names(source)
    if not names:
        return {}
    text = '\n'.join(str(entry.get(k, '')) for k in ('source', 'translation', 'current', 'previous', 'draft', 'placeholders'))
    prefix = 'LOC'
    while '[' + prefix in text.upper():
        prefix += 'X'
    matches = list(_PATTERN.finditer(source))
    addresses = {match.end(): match.group(1) for match in _ADDRESS.finditer(source)}
    markers = {f'[{prefix}{i}]': match.group() for i, match in enumerate(matches, 1)}
    numbers = {f'[{prefix}{i}]': addresses[match.end()] for i, match in enumerate(matches, 1)
               if match.end() in addresses}
    return _MaskPlan(markers, numbers)


def mask_source(source, plan):
    markers = iter(plan)
    return _PATTERN.sub(lambda match: next(markers), source) if plan else source


def restore(text, plan):
    if not plan:
        return text
    prefix = next(iter(plan)).split('1]')[0]
    marker_pattern = re.compile(re.escape(prefix) + r'[^\]]*\]', re.I)
    def replace(match):
        token = match.group()
        if token not in plan:
            raise ValueError('invalid place marker')
        number = getattr(plan, 'address_numbers', {}).get(token)
        if number and match.start() >= len(number) and text[match.start()-len(number):match.start()] == number:
            before = match.start()-len(number)
            if before == 0 or not re.match(r'[A-Za-z0-9_０-９:/\.\-]', text[before-1]):
                return ' ' + plan[token]
        return plan[token]
    text = marker_pattern.sub(replace, text)
    if prefix.casefold() in text.casefold():
        raise ValueError('invalid place marker')
    return text


def mask_matching_text(text, plan):
    """Mask an existing translation only when its name counts match."""
    if Counter(find_names(text)) != Counter(plan.values()):
        return text
    remaining = {}
    for marker, name in plan.items():
        remaining.setdefault(name, []).append(marker)
    return _PATTERN.sub(lambda m: remaining[m.group()].pop(0), text)
