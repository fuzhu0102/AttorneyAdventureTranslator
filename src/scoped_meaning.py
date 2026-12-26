"""Separate verified professional and financial meanings from shared labels."""
from dataclasses import replace
from collections import defaultdict
import re

KEY = 'renderer/PracticeDashboard/license status'
TRUST_KEY = 'renderer/PracticeDashboard/trust account'
PROBATION_KEY = 'renderer/PracticeDashboard/bar probation'

# source, main site, additional site, new key, additional context
_SPECS = (
    ('Suspended', 'renderer/VersusApp/', 'renderer/PracticeDashboard/game data/label', KEY, 'PracticeDashboard • professional license status'),
    ('Trust', 'renderer/CaseWorkspaceView/', 'renderer/PracticeDashboard/game data trust/label', TRUST_KEY, 'PracticeDashboard • client trust account'),
    ('Probation', 'renderer/PracticeDashboard/', 'renderer/PracticeDashboard/span/children', PROBATION_KEY, 'PracticeDashboard • professional discipline probation'),
)

def split(entries, selected, groups):
    result = []
    sites = [item for group, items in groups.items()
             if isinstance(group, tuple) and group and '/PracticeDashboard-' in str(group[0])
             for item in items]
    for source, primary, site_key, key, context in _SPECS:
        matches = [entry for entry in entries if entry.get('source') == source
                   and entry.get('key', '').startswith(primary)]
        if len(matches) != 1:
            continue
        current = selected.get(matches[0]['id'])
        if current is None or current.expanded or current.source != source:
            continue
        candidates = [item for item in sites if item.source == source and not item.expanded and item.key == site_key]
        if len(candidates) == 1:
            result.append(replace(candidates[0], key=key, context=context))
    return result


def rules(translated):
    grouped = defaultdict(set)
    for item, value in translated:
        for source, _, _, key, _ in _SPECS:
            if item.key == key and item.source == source:
                grouped[(source if key == KEY else key)].add(value)
    return [(source, next(iter(values))) for source, values in grouped.items() if len(values) == 1]


_PROBATION = re.compile(rb'(\b[A-Za-z_$][\w$]*\.jsx\("span",\{)(children:"Probation"\}\),\s*[A-Za-z_$][\w$]*\.jsxs\("span",\{className:"text-amber-300","aria-label":"Probation: Active")')

def patch(data, name):
    if '/PracticeDashboard-' not in name.replace('\\', '/'):
        return data
    matches = list(_PROBATION.finditer(data))
    if len(matches) != 1:
        return data
    return _PROBATION.sub(rb'\1"data-aat-bar-probation":true,\2', data, count=1)


RENDERER = r'''
const scopedMeanings = new Map(localization.scopedMeanings || []);
function scopedMeaning(tag, props) {
  if (!props) return;
  if (tag === 'p' && props.className === 'text-sm font-semibold text-red-500' && props.children === 'Suspended')
    return scopedMeanings.get('Suspended');
  if (tag === 'span' && props['data-aat-bar-probation'] === true && props.children === 'Probation')
    return scopedMeanings.get('renderer/PracticeDashboard/bar probation');
  if (tag === undefined && props['data-testid'] === 'financial-tab-trust' && Array.isArray(props.children)
      && props.children.length === 2 && props.children[1] === 'Trust') {
    const value = scopedMeanings.get('renderer/PracticeDashboard/trust account');
    if (value !== undefined) return [props.children[0], value];
  }
}
'''
