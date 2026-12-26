"""Read only locally bound strings feeding verified career display objects."""


def collect(screen, root, data, walk, name, literal, scope, record, dest):
    if screen not in {'ArraignmentOverlay', 'CaseWorkspaceView'}:
        return
    nodes = list(walk(root))
    bindings = {}
    for node in nodes:
        if node.type != 'variable_declarator':
            continue
        key, value = node.child_by_field_name('name'), node.child_by_field_name('value')
        if key is not None and key.type == 'identifier' and value is not None:
            bindings.setdefault((scope(node).id, name(key, data)), []).append(value)

    def resolve(node):
        if node is None or node.type != 'identifier':
            return node
        current = scope(node)
        while current is not None:
            matches = bindings.get((current.id, name(node, data)), [])
            params = current.child_by_field_name('parameters') or current.child_by_field_name('parameter')
            if matches:
                return matches[0] if len(matches) == 1 else None
            if params is not None and any(x.type == 'identifier' and name(x, data) == name(node, data) for x in walk(params)):
                return None
            current = scope(current.parent) if current.parent is not None else None
        return None

    def collect_value(node, context, key, depth=0, seen=frozenset()):
        if node is None or depth > 8 or node.id in seen:
            return
        seen = seen | {node.id}
        if node.type == 'identifier':
            bound = resolve(node)
            if bound is not node:
                collect_value(bound, context, key, depth + 1, seen)
            return
        if node.type == 'member_expression':
            obj, prop = node.child_by_field_name('object'), node.child_by_field_name('property')
            value = resolve(obj)
            if value is not None and value.type == 'object' and prop is not None:
                selected = [pair.child_by_field_name('value') for pair in value.named_children if pair.type == 'pair'
                            and name(pair.child_by_field_name('key'), data) == name(prop, data)]
                if len(selected) == 1:
                    collect_value(selected[0], context, key, depth + 1, seen)
            return
        value = literal(node, data)
        if value is not None:
            record(dest, value[0], context, key, value[1], 2, preserve_existing=True)
            return
        if node.type == 'ternary_expression':
            for field in ('consequence', 'alternative'):
                collect_value(node.child_by_field_name(field), context, key, depth + 1, seen)

    for obj in nodes:
        if obj.type != 'object':
            continue
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                  for p in obj.named_children if p.type == 'pair' and p.child_by_field_name('key') is not None}
        if screen == 'ArraignmentOverlay' and {'id','text','result'} <= fields.keys():
            collect_value(fields['result'], 'ArraignmentOverlay • recorded hearing outcome',
                          'renderer/ArraignmentOverlay/recorded hearing outcome')
        if screen == 'ArraignmentOverlay' and {'appearanceType','appearanceDate','notes','title'} <= fields.keys():
            collect_value(fields['title'], 'ArraignmentOverlay • recorded appearance title',
                          'renderer/ArraignmentOverlay/recorded appearance title')
        if screen == 'CaseWorkspaceView' and obj.parent is not None and obj.parent.type == 'return_statement' and {
                'court','caseNumber','caption','charges','custody','prosecutor','offer','summary','milestones','needs'} <= fields.keys():
            for field in ('offer', 'custody', 'prosecutor'):
                collect_value(fields[field], 'CaseWorkspaceView • case overview • ' + field,
                              'renderer/CaseWorkspaceView/case overview ' + field)
