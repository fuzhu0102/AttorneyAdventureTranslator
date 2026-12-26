"""Collect static messages flowing into four verified visible UI lists."""
import re

_SITES = {
    'PracticeDashboard': {'warnings': 'Wellness warnings'},
    'TrialView': {'reasons': 'Testimony advice'},
    'VersusApp': {'errors': 'Closing argument errors', 'courtRemarks': 'Discovery court remarks'},
}
_FUNCTIONS = {'arrow_function', 'function_declaration', 'function_expression', 'method_definition'}


def collect(screen, root, data, walk, name, literal, record, dest):
    fields = _SITES.get(screen, {})
    if not fields:
        return
    nodes = list(walk(root))
    def owner(node):
        node = node.parent
        while node is not None and node.type not in _FUNCTIONS:
            node = node.parent
        return node
    for field, context in fields.items():
        if not re.search(rb'\.' + field.encode() + rb'\.map\(', data):
            continue
        for pair in nodes:
            if pair.type != 'pair' or name(pair.child_by_field_name('key'), data) != field:
                continue
            value = pair.child_by_field_name('value')
            if value is None or value.type != 'identifier':
                continue
            symbol = name(value, data)
            scope = owner(pair)
            if not scope or not symbol:
                continue
            scoped = list(walk(scope))
            decls = [n for n in scoped if n.type == 'variable_declarator'
                     and name(n.child_by_field_name('name'), data) == symbol]
            if len(decls) != 1:
                continue
            initial = decls[0].child_by_field_name('value')
            if initial is None or initial.type != 'array' or initial.named_children:
                continue
            if any(n.type in ('assignment_expression', 'augmented_assignment_expression', 'update_expression')
                   and name(n.child_by_field_name('left') or n.child_by_field_name('argument'), data) == symbol for n in scoped):
                continue
            for call in scoped:
                if call.type != 'call_expression':
                    continue
                fn = call.child_by_field_name('function'); args = call.child_by_field_name('arguments')
                if fn is None or fn.type != 'member_expression' or args is None:
                    continue
                if name(fn.child_by_field_name('object'), data) != symbol or name(fn.child_by_field_name('property'), data) != 'push':
                    continue
                if len(args.named_children) != 1:
                    continue
                arg = args.named_children[0]
                if arg.type != 'string':
                    continue
                parsed = literal(arg, data)
                if not parsed or parsed[1] or not 10 <= len(parsed[0]) <= 400:
                    continue
                record(dest, parsed[0], context, 'renderer/career/report display', (), 2, preserve_existing=True)
