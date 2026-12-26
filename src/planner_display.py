"""Bounded display of generated planner actions and their case deadlines."""
import re

KEY = 'renderer/PracticeDashboard/planner deadline'
_TEMPLATES = ('{0} on {1} is due today.', '{0} on {1} is past due.',
              '{0} is due today.', '{0} is past due.')


def actions(screen, data):
    if screen != 'Main game' or b'plannerAction.replace(/_/g,' not in data:
        return set()
    tables = set()
    for body in re.findall(rb'\{([a-z_]+:\d+(?:,[a-z_]+:\d+){7,40})\}', data):
        pairs = re.findall(rb'(?:^|,)([a-z_]+):(\d+)(?=,|$)', body)
        names = {key.decode('ascii') for key, _ in pairs}
        if {'prepare_case','prepare_depositions','negotiate','investigate'} <= names and len(names) == len(pairs):
            tables.add(tuple(sorted(names)))
    if len(tables) != 1:
        return set()
    return {key.replace('_', ' ') for key in next(iter(tables))}



def collect(screen, data, record, dest):
    if screen == 'PracticeDashboard' and b' is due today.' in data and b' is past due.' in data:
        for source in _TEMPLATES:
            tokens = tuple('{%d}' % i for i in range(source.count('{')))
            record(dest, source, 'PracticeDashboard • planner deadline', KEY, tokens, 2, preserve_existing=True)


def finalize(dest, domain, record):
    for action in sorted(domain):
        same = [item for item in dest.values() if not item.expanded and item.source.casefold() == action.casefold()]
        if len(same) == 1 or any(item.source == action for item in same):
            continue
        record(dest, action, 'Main game • planner action', 'renderer/Main game/planner action', (), 2, preserve_existing=True)


def aliases(translated, domain):
    grouped = {}
    for item, value in translated:
        if not item.expanded:
            grouped.setdefault(item.source.casefold(), set()).add(value)
    aliases = []
    for action in sorted(domain):
        exact = {value for item, value in translated if not item.expanded and item.source == action}
        candidates = exact or grouped.get(action.casefold(), set())
        if len(candidates) == 1:
            aliases.append((action, next(iter(candidates))))
    return aliases


def deadline_rules(translated):
    return [(item.source, value) for item, value in translated if item.source in _TEMPLATES]


RENDERER = r'''
const plannerActions = new Map(localization.plannerActions || []);
const plannerDeadlines = new Map(localization.plannerDeadlines || []);
function plannerDisplay(value) {
  if (typeof value !== 'string') return undefined;
  const matchAction = s => plannerActions.get(s.toLowerCase());
  const format = (rule, parts) => rule.replace(/\{(\d+)\}/g, (m, n) => parts[+n] ?? m);
  const due = /^(.*?) is (due today|past due)\.$/.exec(value);
  if (due) {
    const linked = /^(.*?) on ([A-Z]{1,8}-\d{4}-\d+)$/.exec(due[1]);
    if (!linked && [...plannerActions.keys()].some(action => due[1].toLowerCase().startsWith(action + ' on '))) return value;
    const action = matchAction(linked ? linked[1] : due[1]);
    if (action !== undefined) {
      const key = linked ? `{0} on {1} is ${due[2]}.` : `{0} is ${due[2]}.`;
      const rule = plannerDeadlines.get(key);
      if (rule !== undefined) return format(rule, linked ? [action, linked[2]] : [action]);
      return value;
    }
  }
  const linked = /^(.*?)( — |, )([A-Z]{1,8}-\d{4}-\d+)$/.exec(value);
  if (linked) {
    const action = matchAction(linked[1]);
    if (action !== undefined) return action + linked[2] + linked[3];
  }
  return matchAction(value);
}
'''
