"""Recognize the verified next-court-date badge composition."""
import re


def collect(screen, root, data, walk, name, literal, record, dest):
    if screen != 'CaseWorkspaceView':
        return
    nodes = list(walk(root))
    structure = any(n.type == 'object' and {'label','dueDate','daysRemaining'} <= {
        name(p.child_by_field_name('key'), data) for p in n.named_children if p.type == 'pair'} for n in nodes)
    if not structure:
        return
    generators = []
    badges = []
    for node in nodes:
        if node.type != 'template_string':
            continue
        value = literal(node, data)
        if value is None:
            continue
        subs = [c.named_children[0] for c in node.named_children if c.type == 'template_substitution' and len(c.named_children) == 1]
        expressions = [data[x.start_byte:x.end_byte].decode('utf8') for x in subs]
        if value[0] == 'Next court date ({0})' and len(expressions) == 1 and expressions[0].endswith('.title'):
            if node.parent is not None and node.parent.type == 'arguments':
                generators.append(value[0])
        parent = node.parent
        while parent is not None and parent.type not in ('pair', 'statement_block', 'program'):
            parent = parent.parent
        if (parent is None or parent.type != 'pair' or name(parent.child_by_field_name('key'), data) != 'children'
                or parent.parent is None or parent.parent.type != 'object' or parent.parent.parent is None
                or parent.parent.parent.type != 'arguments' or parent.parent.parent.parent is None
                or parent.parent.parent.parent.type != 'call_expression'
                or not name(parent.parent.parent.parent.child_by_field_name('function'), data).endswith(('.jsx', '.jsxs'))):
            continue
        if not expressions or not re.fullmatch(r'[\w$]+\.label', expressions[0]):
            continue
        base = expressions[0][:-6]
        if expressions == [base+'.label', base+'.daysRemaining', base+'.dueDate'] and value[0] == '{0} {1}d ({2})':
            badges.append('Next court date ({0}) {1}d ({2})')
        elif expressions == [base+'.label'] and value[0] == '{0} overdue':
            badges.append('Next court date ({0}) overdue')
        elif expressions == [base+'.label', base+'.dueDate'] and value[0] == '{0} {1}':
            badges.append('Next court date ({0}) {1}')
    if len(set(generators)) != 1 or len(set(badges)) != 3:
        return
    for source in set(badges):
        tokens = tuple('{%d}' % i for i in range(source.count('{')))
        record(dest, source, 'CaseWorkspaceView • next court date • title, days and date',
               'renderer/CaseWorkspaceView/court deadline', tokens, 2, preserve_existing=True)
