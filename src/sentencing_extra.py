"""Visible versus-sentencing labels and court record templates."""
import re


def collect(screen, root, data, walk, name, literal, record, dest):
    if screen != 'VersusApp' or b'.departure.toLowerCase()' not in data:
        return
    for node in walk(root):
        if node.type == 'template_string':
            found = literal(node, data)
            if found and found == ('Standard range on this conviction is {0} to {1} months.', ('{0}', '{1}')):
                record(dest, found[0], 'VersusApp • sentencing court record',
                       'renderer/VersusApp/sentencing record', found[1], 2, preserve_existing=True)
        if node.type != 'variable_declarator':
            continue
        identifier, value = node.child_by_field_name('name'), node.child_by_field_name('value')
        if identifier is None or identifier.type != 'identifier' or value is None or literal(value, data) != ('STANDARD RANGE', ()):
            continue
        parent = node.parent
        while parent is not None and parent.type not in {'function_declaration', 'function_expression', 'arrow_function'}:
            parent = parent.parent
        if parent is None:
            continue
        ident = name(identifier, data)
        statuses = {'STANDARD RANGE'}
        for candidate in walk(parent):
            if candidate.type != 'assignment_expression':
                continue
            left, right = candidate.child_by_field_name('left'), candidate.child_by_field_name('right')
            found = literal(right, data) if right is not None else None
            if name(left, data) == ident and found and not found[1] and re.fullmatch(r'[A-Z]+ DEPARTURE', found[0]):
                statuses.add(found[0])
        for status in sorted(statuses):
            record(dest, status.lower(), 'VersusApp • sentencing outcome',
                   'renderer/VersusApp/sentencing outcome', (), 2, preserve_existing=True)
