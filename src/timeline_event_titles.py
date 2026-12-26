"""Labels of case-timeline event types verified against their render map."""
import re

KEY = 'renderer/CaseWorkspaceView/timeline event title'
_TABLE = re.compile(rb'(?P<table>[\w$]+)=\{(?P<entries>[^{}]{1,5000}planner_blocked:["\']OTHER["\'][^{}]*)\},(?P<excluded>[\w$]+)=new Set\(\[(?P<skip>[^\]]*)\]\)')
_PAIR = re.compile(rb'(?:^|,)([a-z][a-z0-9_]*):["\']([A-Z_]+)["\'](?=,|$)')


def collect(screen, data):
    if screen != 'CaseWorkspaceView':
        return set(), set()
    matches = list(_TABLE.finditer(data))
    if len(matches) != 1:
        return set(), set()
    m = matches[0]
    tail = data[m.end():m.end()+2500]
    table, excluded = re.escape(m.group('table')), re.escape(m.group('excluded'))
    if not (re.search(excluded+rb'\.has\([\w$]+\.type\)',tail) and
            re.search(rb'type:'+table+rb'\[[\w$]+\.type\]',tail) and
            b'.startsWith("planner_")' in tail and b'.slice(8)' in tail and
            b'.replace(/_/g," ")' in tail and b'.toUpperCase()' in tail and b'Planner: ' in tail and b'title:' in tail):
        return set(), set()
    pairs = _PAIR.findall(m.group('entries'))
    if not pairs or len(pairs) != len(m.group('entries').split(b',')):
        return set(), set()
    skips = set(re.findall(rb'["\']([a-z][a-z0-9_]*)["\']',m.group('skip')))
    planner, events = set(), set()
    for raw, _ in pairs:
        if raw in skips:
            continue
        value = raw.decode('ascii')
        target = planner if value.startswith('planner_') else events
        if value.startswith('planner_'):
            value = value[8:]
        target.add(' '.join(part[:1].upper()+part[1:] for part in value.split('_')))
    return planner, events
