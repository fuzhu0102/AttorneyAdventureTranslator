"""Bounded display of generated planner actions and their case deadlines."""
import re

KEY = 'renderer/PracticeDashboard/planner deadline'
MINUTES_KEY = 'renderer/PracticeDashboard/planner suggestion minutes'
MINUTES_SOURCE = '{0} min'
_MINUTES = re.compile(rb'(className:"available-options__tag available-options__tag--hours",children:)\[Math\.round\((?P<fn>[\w$]+)\((?P<row>[\w$]+)\.action\)\*60\),"m"\]')
_TEMPLATES = ('{0} on {1} is due today.', '{0} on {1} is past due.',
              '{0} is due today.', '{0} is past due.')


def actions(screen, data, root=None):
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
    values = set(next(iter(tables)))
    import game
    if root is None:
        root = game._parse(data, 'planner-actions.js').root_node
    groups = {}
    for node in game._walk(root):
        if node.type != 'object' or node.parent is None or node.parent.type != 'arguments':
            continue
        call = node.parent.parent
        function = call.child_by_field_name('function') if call and call.type == 'call_expression' else None
        if function is None or function.type != 'member_expression' or game._name(function.child_by_field_name('property'), data) != 'push':
            continue
        fields = {game._name(pair.child_by_field_name('key'), data): pair.child_by_field_name('value') for pair in node.named_children if pair.type == 'pair'}
        if not {'id', 'title', 'detail', 'action', 'consequence'} <= fields.keys():
            continue
        node_value = fields['action']
        literal = game._literal(node_value, data) if node_value is not None and node_value.type == 'string' else None
        if not literal or literal[1] or not re.fullmatch(r'[a-z]+(?:_[a-z]+)*', literal[0]):
            continue
        scope = node.parent
        receiver = game._raw(function.child_by_field_name('object'), data)
        while scope is not None:
            if scope.type in ('arrow_function', 'function_declaration', 'function_expression') and scope.end_byte - scope.start_byte <= 30000:
                groups.setdefault((scope.start_byte, scope.end_byte, receiver), set()).add(literal[0])
            scope = scope.parent
    for found in groups.values():
        if len(found) >= 2 and found & values:
            values.update(found)
    return {key.replace('_', ' ') for key in values}



def collect(screen, data, record, dest):
    if screen == 'PracticeDashboard' and len(list(_MINUTES.finditer(data))) == 1:
        record(dest, MINUTES_SOURCE, 'PracticeDashboard • planner suggestion duration in minutes', MINUTES_KEY, ('{0}',), 2, preserve_existing=True)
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


def minute_rules(translated):
    values = {value for item, value in translated if item.source == MINUTES_SOURCE and item.expanded == ('{0}',)}
    return [(MINUTES_SOURCE, next(iter(values)))] if len(values) == 1 else []


def patch(data, name):
    if not re.search(r'(?:^|/)PracticeDashboard-[\w-]+\.js$', name): return data
    edits = []
    matches = list(_MINUTES.finditer(data))
    if len(matches) == 1:
        match = matches[0]
        arg = b'Math.round(' + match.group('fn') + b'(' + match.group('row') + b'.action)*60)'
        edits.append((match.start(), match.end(), match.group(1) + b'__aatPlannerMinutes(' + arg + b')'))
    detail = list(re.finditer(rb'className:"available-options__detail",children:(?P<row>[\w$]+)\.detail(?=[,}])', data))
    if len(detail) == 1:
        match = detail[0]
        start = match.end() - len(match.group('row')) - len(b'.detail')
        edits.append((start, match.end(), b'__aatPlannerWitnessDetail(' + match.group('row') + b')'))
    if not edits: return data
    for start, end, replacement in sorted(edits, reverse=True):
        data = data[:start] + replacement + data[end:]
    return b'import {plannerMinutes as __aatPlannerMinutes, plannerWitnessDetail as __aatPlannerWitnessDetail} from "./attorney-adventure-localization.js";\n' + data


RENDERER = r'''
const plannerMinuteRules = new Map(localization.plannerMinutes || []);
function plannerWitnessDetail(row) {
  if (!row || row.action !== 'schedule_witness_interviews' || typeof row.detail !== 'string') return row?.detail;
  const value = row.detail;
  const m = /^(\d+ of \d+ witness interviews booked on .+? — )(\d+ still to book)(\. Each planned action books one more, so this stays on the list until they are all booked\.)$/.exec(value);
  if (!m) return value;
  const inner = template(m[2] + '.', 1);
  if (typeof inner !== 'string' || inner === m[2] + '.' || !/[.。]$/.test(inner)) return value;
  const nested = m[1] + inner.slice(0, -1) + m[3];
  const result = localize(nested);
  return result === nested ? value : result;
}
function plannerMinutes(value) {
  const rule = plannerMinuteRules.get('{0} min');
  return typeof value === 'number' && Number.isFinite(value) && typeof rule === 'string' && (rule.match(/\{0\}/g)||[]).length === 1 ? rule.replace('{0}', () => String(value)) : `${value}m`;
}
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
