"""Identify static people-panel descriptions without reading player data."""

def extract(root, data, walk, name, literal):
    groups = []
    for node in walk(root):
        if node.type != 'variable_declarator':
            continue
        value = node.child_by_field_name('value')
        if value is None or value.type != 'object':
            continue
        pairs = [p for p in value.named_children if p.type == 'pair']
        keys = {name(p.child_by_field_name('key'), data) for p in pairs}
        roles = {'client', 'defendant', 'judge', 'prosecutor', 'defense_counsel', 'supervisor', 'office', 'detective'}
        profiles = {'proc_jones', 'proc_halstead', 'proc_vega', 'proc_harrow', 'pd_attorney_sallis', 'pd_director_whitlock', 'supervisor-chen', 'pao_elected_ostrander'}
        if keys not in (roles, profiles):
            continue
        values = []
        for pair in pairs:
            item = pair.child_by_field_name('value')
            value = literal(item, data) if item is not None else None
            if value is None or value[1] or item.type != 'string':
                values = []
                break
            values.append(value[0])
        if values:
            groups.append(values)
    return groups
