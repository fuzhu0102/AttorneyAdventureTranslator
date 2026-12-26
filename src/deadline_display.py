"""Scoped labels for case-board and statutory deadline displays."""
import re

KEY = 'renderer/CaseWorkspaceView/deadline label'
TYPES = ('discovery', 'motion', 'status conference', 'trial', 'sentencing', 'appeal', 'custom')
DESCRIPTIONS = ('Discovery deadline', 'Pre-trial motions due', 'Status conference', 'Trial date scheduled')
_SITES = (b'kanban-card-deadline-text', b'Statutory Deadlines')


def collect(screen, data, record, dest):
    if screen != 'CaseWorkspaceView' or not all(s in data for s in _SITES):
        return
    for source in TYPES + DESCRIPTIONS:
        record(dest, source, 'CaseWorkspaceView • deadline label', KEY, (), 2, preserve_existing=True)


def aliases(translated):
    # Prefer the game data descriptions used by these deadline records. Other
    # occurrences (notably the kanban discovery percentage) have another sense.
    groups = {}
    allowed = set(TYPES + tuple(x.casefold() for x in DESCRIPTIONS))
    for item, value in translated:
        if not isinstance(value, str):
            continue
        source = item.source.casefold()
        key = getattr(item, 'key', '')
        if source in allowed and not getattr(item, 'expanded', ()):
            priority = (0 if key == 'renderer/Main game/game data/description' else
                        1 if key == KEY else
                        2 if key in ('renderer/CaseWorkspaceView/component/children',
                                     'renderer/CaseWorkspaceView/game data/label',
                                     'renderer/career/visible enum/tab') else 9)
            if priority < 9:
                groups.setdefault(source, []).append((priority, value))
        elif item.source in ('{0} in {1}d', '{0} overdue'):
            if all(value.count(slot) == 1 for slot in (('{0}', '{1}') if '{1}' in item.source else ('{0}',))):
                groups.setdefault(item.source, []).append((0, value))
    result = []
    for source, rows in groups.items():
        best = min(rank for rank, _ in rows)
        values = {value for rank, value in rows if rank == best}
        if len(values) == 1:
            result.append((source, next(iter(values))))
    return result


def patch(data, name):
    if not re.search(r'(?:^|/)CaseWorkspaceView-[\w-]+\.js$', name) or not all(s in data for s in _SITES):
        return data
    board = list(re.finditer(rb'(className:"kanban-card-deadline-text",children:\[)([\w$]+\.nextDeadline\.type\.replace\(/_/g," "\))(?=," in ")', data))
    badge = list(re.finditer(rb'children:typeof (?P<v>[\w$]+)\.daysRemaining=="number"\?(?P=v)\.daysRemaining<0\?`\$\{(?P=v)\.label\} overdue`:`\$\{(?P=v)\.label\} \$\{(?P=v)\.daysRemaining\}d \(\$\{(?P=v)\.dueDate\}\)`:`\$\{(?P=v)\.label\} \$\{(?P=v)\.dueDate\}`', data))
    if len(board) != 1 or len(badge) != 1:
        return data
    edits = [(board[0].start(2), board[0].end(2), b'__aatDeadlineLabel(' + board[0].group(2) + b')')]
    m = badge[0]
    var = m.group('v')
    new = b'children:__aatDeadlineBadge(' + var + b'.label,' + var + b'.daysRemaining,' + var + b'.dueDate)'
    edits.append((m.start(), m.end(), new))
    for start, end, replacement in sorted(edits, reverse=True):
        data = data[:start] + replacement + data[end:]
    return b'import {deadlineLabel as __aatDeadlineLabel, deadlineBadge as __aatDeadlineBadge} from "./attorney-adventure-localization.js";\n' + data


RENDERER = r'''
const deadlineLabels = new Map(localization.deadlineLabels || []);
const deadlineBadgeKeys = new Set(['discovery','motion','status conference','trial','sentencing','appeal','custom',
  'discovery deadline','pre-trial motions due','trial date scheduled']);
function deadlineLabel(value) {
  if (typeof value !== 'string') return value;
  return deadlineLabels.get(value.toLowerCase()) ?? value;
}
function deadlineBadge(label, daysRemaining, dueDate) {
  const raw = typeof daysRemaining === 'number' ? daysRemaining < 0 ? `${label} overdue`
    : `${label} ${daysRemaining}d (${dueDate})` : `${label} ${dueDate}`;
  if (typeof label !== 'string' || !deadlineBadgeKeys.has(label.toLowerCase())) return raw;
  const existing = localize(raw);
  if (existing !== raw && daysRemaining >= 0) return existing;
  const translated = deadlineLabel(label);
  if (translated === label) return existing;
  if (typeof daysRemaining !== 'number') return `${translated} ${dueDate}`;
  const key = daysRemaining < 0 ? '{0} overdue' : '{0} in {1}d';
  const pattern = deadlineLabels.get(key);
  if (typeof pattern !== 'string') return raw;
  const result = pattern.replace('{0}', () => translated).replace('{1}', () => String(daysRemaining));
  return daysRemaining < 0 ? result : `${result} (${dueDate})`;
}
'''
