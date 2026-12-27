"""Separate verified professional and financial meanings from shared labels."""
from dataclasses import replace
from collections import defaultdict
from functools import lru_cache
import re

from tree_sitter import Language, Parser
import tree_sitter_javascript


@lru_cache(maxsize=1)
def _language():
    return Language(tree_sitter_javascript.language())


def _parser():
    return Parser(_language())


def _walk(node):
    todo = [node]
    while todo:
        current = todo.pop()
        yield current
        todo.extend(reversed(current.named_children))


def _raw(data, node):
    return data[node.start_byte:node.end_byte]


def _openness_sites(root, data):
    sites = []
    for node in _walk(root):
        if node.type != 'pair':
            continue
        key = node.child_by_field_name('key')
        value = node.child_by_field_name('value')
        if key is None or value is None or _raw(data, key) != b'children':
            continue
        if value.type != 'call_expression':
            continue
        function = value.child_by_field_name('function')
        args = value.child_by_field_name('arguments')
        if function is None or function.type != 'identifier' or args is None or len(args.named_children) != 1:
            continue
        arg = args.named_children[0]
        if arg.type != 'identifier':
            continue
        obj = node.parent
        if obj is None or obj.type != 'object' or obj.named_children[-1].id != node.id:
            continue
        arguments = obj.parent
        if arguments is None or arguments.type != 'arguments':
            continue
        call = arguments.parent
        if call is None or call.type != 'call_expression':
            continue
        call_args = call.child_by_field_name('arguments')
        if call_args is None or len(call_args.named_children) != 3:
            continue
        if call_args.named_children[1].id != obj.id:
            continue
        third = call_args.named_children[2]
        if third.type != 'identifier' or _raw(data, third) != _raw(data, arg):
            continue
        sites.append((node, _raw(data, function), _raw(data, arg)))
    return sites

KEY = 'renderer/PracticeDashboard/license status'
TRUST_KEY = 'renderer/PracticeDashboard/trust account'
PROBATION_KEY = 'renderer/PracticeDashboard/bar probation'
DAY_NEXT_KEY = 'renderer/Main game/day report next heading'
FOUND_KEY = 'renderer/CaseWorkspaceView/kanban evidence discovered percentage'
OPEN_ACTION_KEY = 'renderer/CaseWorkspaceView/case need open action'
INTAKE_KEY = 'renderer/PracticeDashboard/intake decline action'
CALL_KEY = 'renderer/Main game/call decline action'
OPEN_TRAIT_KEY = 'renderer/TrialView/juror openness trait'
_NEW = ((OPEN_ACTION_KEY, 'Open'), (INTAKE_KEY, 'Decline'), (CALL_KEY, 'Decline'), (OPEN_TRAIT_KEY, 'Open'))

# Verify both the metric and its producer. Discovery elsewhere still names a procedural stage.
_FOUND_LABEL = re.compile(
    rb'\.jsx\("span",\{className:"kanban-card-metric-label",children:"Discovery"\}\),'
    rb'[\w$]+\.jsxs\("span",\{className:"kanban-card-metric-value",children:\[[\w$]+\.discoveryPercent,"%"\]\}\)')
_FOUND_RATIO = re.compile(
    rb'discoveryPercent:Math\.floor\(\(([\w$]+)\.evidence\?\.filter\(([\w$]+)=>\2\.discovered\)'
    rb'\.length\|\|0\)/Math\.max\(\1\.evidence\?\.length\|\|1,1\)\*100\)')


def collect_evidence_metric(screen, data, record, dest):
    if (screen == 'CaseWorkspaceView' and len(_FOUND_LABEL.findall(data)) == 1
            and len(_FOUND_RATIO.findall(data)) == 1):
        record(dest, 'Discovery', 'Case board • percentage of evidence items discovered, independent of disclosure to counsel',
               FOUND_KEY, (), 2)


    checks = (
        ('CaseWorkspaceView', rb'"data-testid":`case-need-action-\$\{([\w$]+)\.id\}`.{0,250}?"data-opens-case-tab":[^,]+,children:\1\.actionLabel\?\?"Open"', OPEN_ACTION_KEY, 'Open', 'Case need • open its case tab'),
        ('PracticeDashboard', rb'([\w$]+)=[\w$]+\?"Refer to conflicts panel":"Decline"', INTAKE_KEY, 'Decline', 'Intake queue • decline a client assignment'),
        ('Main game', rb'id:"reject",label:"Decline",description:"Send to voicemail"', CALL_KEY, 'Decline', 'Incoming call • send to voicemail'),
        ('TrialView', rb'openness:"Open",authorityLean:', OPEN_TRAIT_KEY, 'Open', 'Jury • openness personality trait'),
    )
    for expected, pattern, key, source, context in checks:
        if screen == expected and len(re.findall(pattern, data)) == 1:
            temp = {}
            record(temp, source, context, key, (), 2)
            for candidate in temp.values():
                dest[(source, key)] = candidate

# source, main site, additional site, new key, additional context
_SPECS = (
    ('Suspended', 'renderer/VersusApp/', 'renderer/PracticeDashboard/game data/label', KEY, 'PracticeDashboard • professional license status'),
    ('Trust', 'renderer/CaseWorkspaceView/', 'renderer/PracticeDashboard/game data trust/label', TRUST_KEY, 'PracticeDashboard • client trust account'),
    ('Probation', 'renderer/PracticeDashboard/', 'renderer/PracticeDashboard/span/children', PROBATION_KEY, 'PracticeDashboard • professional discipline probation'),
)

# These entries have a meaning limited to a verified display site. They must
# never become whole-string translations for every occurrence of the source.
SCOPED_KEYS = frozenset(spec[3] for spec in _SPECS) | frozenset({
    DAY_NEXT_KEY, FOUND_KEY, *(key for key, _ in _NEW),
    'renderer/PracticeDashboard/referral cases charged',
    'renderer/PracticeDashboard/referral cases declined',
})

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
    day_sites = [item for group, items in groups.items()
                 if isinstance(group, tuple) and group and '/index-' in str(group[0])
                 for item in items if item.source == 'Next' and not item.expanded
                 and item.key == 'renderer/Main game/h3/children']
    if len(day_sites) == 1:
        result.append(replace(day_sites[0], key=DAY_NEXT_KEY,
                              context='Day report • heading for next task and blockers'))
    return result


def rules(translated):
    grouped = defaultdict(set)
    for item, value in translated:
        for source, _, _, key, _ in _SPECS:
            if item.key == key and item.source == source:
                grouped[(source if key == KEY else key)].add(value)
    for item, value in translated:
        if (item.key, item.source) in {('renderer/PracticeDashboard/referral cases charged', 'Charged'), ('renderer/PracticeDashboard/referral cases declined', 'Declined')}:
            grouped[item.key].add(value)
        if (item.key, item.source) == (DAY_NEXT_KEY, 'Next'):
            grouped[DAY_NEXT_KEY].add(value)
        if (item.key, item.source) == (FOUND_KEY, 'Discovery'):
            grouped[FOUND_KEY].add(value)
    for item, value in translated:
        if (item.key, item.source) in _NEW:
            grouped[item.key].add(value)
    return [(source, next(iter(values))) for source, values in grouped.items() if len(values) == 1]


_PROBATION = re.compile(rb'(\b[A-Za-z_$][\w$]*\.jsx\("span",\{)(children:"Probation"\}\),\s*[A-Za-z_$][\w$]*\.jsxs\("span",\{className:"text-amber-300","aria-label":"Probation: Active")')

def patch(data, name):
    path = name.replace('\\', '/')
    if '/TrialView-' in path and len(re.findall(rb'openness:"Open",authorityLean:', data)) == 1:
        original = data
        parser = _parser()
        root = parser.parse(data).root_node
        if not root.has_error:
            sites = _openness_sites(root, data)
            callees = {callee for _, callee, _ in sites}
            if len(sites) == 3 and len(callees) == 1:
                edits = [(pair.start_byte, pair.start_byte,
                          b'"data-aat-juror-openness":' + arg + b'==="openness",')
                         for pair, _, arg in sites]
                result = data
                for start, end, replacement in sorted(edits, reverse=True):
                    result = result[:start] + replacement + result[end:]
                if not parser.parse(result).root_node.has_error:
                    data = result
        else:
            data = original
    if '/index-' in path and len(re.findall(rb'id:"reject",label:"Decline",description:"Send to voicemail"', data)) == 1:
        pattern = rb'(className:"text-xl font-bold text-slate-100 group-hover:text-white mb-1",)(children:([\w$]+)\.label)(?=\})'
        matches = list(re.finditer(pattern, data))
        if len(matches) == 1:
            data = re.sub(pattern, rb'\1"data-aat-call-decline":\3.id==="reject"&&\3.description==="Send to voicemail",\2', data)
        return data
    if '/TrialView-' in path:
        return data
    if '/CharacterSelect-' in name.replace('\\', '/'):
        center = re.compile(rb'(\.jsx\("button",\{type:"button",onClick:\(\)=>[\w$]+\([\w$]+\),"aria-label":`\$\{[\w$]+\}, \$\{[\w$]+\([\w$]+\)\}`,)')
        tone = re.compile(rb'(\.jsx\("button",\{type:"button",title:[\w$]+\.label,"aria-label":`\$\{[\w$]+\}, \$\{[\w$]+\.label\}`,"aria-pressed":[\w$]+,"data-testid":`character-tone-)')
        if len(center.findall(data)) == len(tone.findall(data)) == 1:
            data = center.sub(rb'\1"data-aat-character-label":true,', data, count=1)
            data = tone.sub(rb'\1', data, count=1)  # The tone button has its own verified test ID.
        return data
    if '/PracticeDashboard-' not in name.replace('\\', '/'):
        return data
    matches = list(_PROBATION.finditer(data))
    if len(matches) != 1:
        return data
    return _PROBATION.sub(rb'\1"data-aat-bar-probation":true,\2', data, count=1)


RENDERER = r'''
const scopedMeanings = new Map(localization.scopedMeanings || []);
function characterAccessibility(tag, props, attr, original) {
  if (tag !== 'button' || attr !== 'aria-label' || typeof original !== 'string' ||
      !(props['data-aat-character-label'] === true || /^character-tone-[a-z0-9-]+$/i.test(props['data-testid'] || ''))) return;
  const parts = original.split(', ');
  if (parts.length !== 2 || !parts.every(x => x && exact.has(x))) return;
  return parts.map(x => exact.get(x)).join(', ');
}
function scopedMeaning(tag, props) {
  if (!props) return;
  if (typeof props['data-testid'] === 'string' && /^case-need-action-/.test(props['data-testid']) && props['data-opens-case-tab'] && props.children === 'Open')
    return scopedMeanings.get('renderer/CaseWorkspaceView/case need open action');
  if (props['data-testid'] === 'intake-decline-assignment-btn' && props.children === 'Decline')
    return scopedMeanings.get('renderer/PracticeDashboard/intake decline action');
  if (props['data-aat-call-decline'] === true && props.children === 'Decline')
    return scopedMeanings.get('renderer/Main game/call decline action');
  if (props['data-aat-juror-openness'] === true && props.children === 'Open')
    return scopedMeanings.get('renderer/TrialView/juror openness trait');
  if (tag === 'span' && props.className === 'kanban-card-metric-label' && props.children === 'Discovery')
    return scopedMeanings.get('renderer/CaseWorkspaceView/kanban evidence discovered percentage');
  if (tag === 'h3' && props.className === 'day-report__next-title' && props.children === 'Next')
    return scopedMeanings.get('renderer/Main game/day report next heading');
  if (tag === 'div' && props.className === 'mt-6 text-xs text-cyan-100/60 text-center font-mono tracking-tight'
      && Array.isArray(props.children) && props.children.length === 2 && props.children[0] === 'Version '
      && typeof props.children[1] === 'string') {
    const build = /^Build (\d+(?:\.\d+){1,4}(?:[-+][\w.-]+)?)$/.exec(props.children[1]);
    if (build) {
      const outer = localize('Version ').trim();
      const inner = template(props.children[1], 1);
      if (outer && outer !== 'Version' && inner !== props.children[1] && inner.includes(outer) && inner.includes(build[1]))
        return inner;
    }
  }
  if (tag === 'p' && props['data-aat-cases-declined'] === true && props.children === 'Declined')
    return scopedMeanings.get('renderer/PracticeDashboard/referral cases declined');
  if (tag === 'p' && props['data-aat-cases-charged'] === true && props.children === 'Charged')
    return scopedMeanings.get('renderer/PracticeDashboard/referral cases charged');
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
