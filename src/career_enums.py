"""Collect enum labels only from proven career structures and display sites."""
import re

_FIELDS = frozenset({'category', 'priority', 'standardOfReview', 'personality', 'taskType', 'mitigation', 'tab', 'investigation', 'chainOfCustody'})
_PATTERN = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,79}\Z')


def collect(screen, root, data, walk, name, literal, domains, sites):
    if screen not in {'Main game', 'CaseWorkspaceView', 'PracticeDashboard', 'TrialView', 'ExhibitArtView'}:
        return
    if screen == 'CaseWorkspaceView':
        if b'task-item-category' in data and b'task-item-priority' in data and re.search(rb'\.category\.replace\(/_/g,\s*["\x27] ["\x27]\)', data):
            sites.update(('category', 'priority'))
        if re.search(rb'\.standardOfReview\.replace\(/_/g,\s*["\x27] ["\x27]\)', data):
            sites.add('standardOfReview')
    if screen == 'CaseWorkspaceView':
        if b'data-case-tab' in data and b'pretrial motions' in data and b'plea authority' in data and b'victim contact' in data:
            sites.add('tab')
        if b'investigation-panel' in data and b'witness_followup' in data and b'digital_forensics' in data:
            sites.add('investigation')
    if screen == 'ExhibitArtView' and b'CHAIN: ' in data and b'.chainOfCustody' in data and b'.toUpperCase()' in data:
        sites.add('chainOfCustody')
    if screen == 'PracticeDashboard':
        for field in ('personality', 'taskType', 'mitigation'):
            if re.search(rb'\.' + field.encode() + rb'\.replace\(/_/g,\s*["\x27] ["\x27]\)', data):
                sites.add(field)
    if screen == 'Main game':
        generated = re.search(rb'(?P<target>[\w$]+)=(?P<roll>[\w$]+)<\.08?[?]"broken":(?P=roll)<\.24?[?]"questionable":"intact";[\w$]+\.push\(\{[^}]{0,500}chainOfCustody:(?P=target)[,}]', data)
        if generated:
            domains.setdefault('chainOfCustody', set()).update(('broken', 'questionable', 'intact'))
    for node in walk(root):
        if node.type != 'object':
            continue
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                  for p in node.named_children if p.type == 'pair' and p.child_by_field_name('key') is not None}
        keys = fields.keys()
        if screen == 'CaseWorkspaceView' and 'tab' in sites and {'label', 'tabs'} <= keys and fields['tabs'].type == 'array':
            label = literal(fields['label'], data) if fields['label'].type == 'string' else None
            if label and label[0] in {'Case Preparation', 'Evidence & Discovery', 'Strategy & Resolution'}:
                for item in fields['tabs'].named_children:
                    val = literal(item, data) if item.type == 'string' else None
                    if val and not val[1] and _PATTERN.fullmatch(val[0]):
                        domains.setdefault('tab', set()).add(val[0])
        if screen == 'CaseWorkspaceView' and 'investigation' in sites and {'id', 'label', 'actions'} <= keys and fields['actions'].type == 'array':
            ident = literal(fields['id'], data) if fields['id'].type == 'string' else None
            if ident and ident[0] in {'foundation', 'core', 'strategic', 'premium'}:
                for item in fields['actions'].named_children:
                    val = literal(item, data) if item.type == 'string' else None
                    if val and not val[1] and _PATTERN.fullmatch(val[0]):
                        domains.setdefault('investigation', set()).add(val[0])
        if screen == 'Main game' and {'id', 'title', 'description', 'type', 'chainOfCustody'} <= keys:
            val = literal(fields['chainOfCustody'], data) if fields['chainOfCustody'].type == 'string' else None
            if val and val[0] in {'broken', 'questionable', 'intact'}:
                domains.setdefault('chainOfCustody', set()).add(val[0])
        task = {'category', 'priority', 'title'} <= keys and bool({'checklist', 'checklistItems', 'checklistTemplate', 'stepNumber'} & keys)
        appeal = {'category', 'id', 'summary', 'preserved', 'standardOfReview', 'meritStrength'} <= keys
        judge = {'id', 'name', 'courtroom', 'personality'} <= keys and bool({'tier', 'yearsOnBench'} & keys)
        planner = {'taskType', 'plannedHours'} <= keys and bool({'label', 'plannerAction'} & keys)
        temptation = {'id', 'type', 'description', 'pressureScore', 'severity', 'mitigation'} <= keys
        accepted = set()
        if task: accepted.update(('category', 'priority'))
        if appeal: accepted.add('standardOfReview')
        if judge: accepted.add('personality')
        if planner: accepted.add('taskType')
        if temptation: accepted.add('mitigation')
        # This mapping turns calendar types into task categories.
        if screen == 'CaseWorkspaceView' and {'discovery', 'motion', 'status_conference', 'trial', 'sentencing', 'appeal', 'custom'} <= keys:
            for key in ('discovery', 'motion', 'status_conference', 'trial', 'sentencing', 'appeal', 'custom'):
                value = literal(fields[key], data)
                if value and not value[1] and _PATTERN.fullmatch(value[0]):
                    domains.setdefault('category', set()).add(value[0])
        for key in accepted:
            value_node = fields.get(key)
            value = literal(value_node, data) if value_node is not None and value_node.type == 'string' else None
            if value and not value[1] and _PATTERN.fullmatch(value[0]):
                domains.setdefault(key, set()).add(value[0])


def candidates(domains, sites):
    for field in sorted(_FIELDS & sites):
        for value in sorted(domains.get(field, ())):
            displayed = value.replace('_', ' ')
            if field == 'tab' and value == 'motions':
                displayed = 'pretrial motions'
            if field == 'chainOfCustody':
                yield field, value.upper()
            if field == 'mitigation':
                displayed = displayed.lower()
            yield field, displayed
