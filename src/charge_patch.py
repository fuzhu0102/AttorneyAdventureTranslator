"""Extract the game's charge table and patch the two charge-entry controls."""
import json
import re


def catalog(root, data, walk, name, literal):
    tables = []
    for node in walk(root):
        if node.type != 'variable_declarator':
            continue
        obj = node.child_by_field_name('value')
        if obj is None or obj.type != 'object':
            continue
        result = []
        for pair in obj.named_children:
            if pair.type != 'pair':
                continue
            value = pair.child_by_field_name('value')
            if value is None or value.type != 'object':
                continue
            fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                      for p in value.named_children if p.type == 'pair'}
            if not all(k in fields and fields[k].type == 'string' for k in ('id', 'name')):
                continue
            def string(key):
                value = fields.get(key)
                return literal(value, data)[0] if value is not None and value.type == 'string' else ''
            aliases = fields.get('altNames')
            result.append({'id': string('id'), 'name': string('name'),
                           'aliases': [literal(x, data)[0] for x in aliases.named_children if x.type == 'string'] if aliases is not None and aliases.type == 'array' else [],
                           'aliasOf': string('aliasOf'), 'severity': string('severity')})
        if len(result) >= 30 and any(x['id'] == 'dui' for x in result) and any(x['id'] == 'possession_controlled_substance' for x in result):
            tables.append(result)
    return tables[0] if len(tables) == 1 else []


def severities(catalog):
    """Return only exact names whose every record has the same recognized severity."""
    allowed = {'FELONY', 'MISDEMEANOR'}
    grouped = {}
    for item in catalog:
        name, severity = item.get('name'), item.get('severity')
        if isinstance(name, str) and name:
            grouped.setdefault(name, set()).add(severity if severity in allowed else None)
    return {name: next(iter(values)) for name, values in grouped.items()
            if len(values) == 1 and None not in values}


def severity_for_entry(entry, catalog, known=None):
    name, key = entry.get('source'), entry.get('key')
    known = severities(catalog) if known is None else known
    if name not in known:
        return None
    if key == 'renderer/charge catalog/name':
        return known[name]
    matches = [item for item in catalog if item.get('name') == name
               and key == 'renderer/Main game/game data ' + str(item.get('id', '')) + '/name']
    return known[name] if len(matches) == 1 else None


def patch(data, path, parse, walk, name, raw, jsx_imports, jsx_parts, facade):
    base = path.rsplit('/', 1)[-1]
    if not (re.fullmatch(r'PracticeDashboard-[\w-]+\.js', base) or re.fullmatch(r'CaseWorkspaceView-[\w-]+\.js', base)):
        return data
    root = parse(data, path).root_node
    aliases, _ = jsx_imports(root, data)
    candidate = []
    for node in walk(root):
        jsx = jsx_parts(node, data, aliases)
        if jsx is None or name(jsx[0], data) != 'input' or jsx[1].type != 'object':
            continue
        props = jsx[1]
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                  for p in props.named_children if p.type == 'pair'}
        marker = name(fields.get('data-tutorial-id'), data)
        text = raw(props, data)
        if marker == 'referral-charges-input':
            kind = 'referral'
        elif b'Offered charge' in text:
            kind = 'offer'
        else:
            continue
        variable = fields.get('value')
        if variable is None or variable.type != 'identifier':
            raise ValueError('无法安全识别罪名输入值。')
        scope = node.parent
        while scope is not None and scope.type not in {'arrow_function', 'function_declaration', 'function_expression'}:
            scope = scope.parent
        if scope is None:
            raise ValueError('无法安全识别罪名输入作用域。')
        candidate.append((kind, node, props, variable, scope))
    if not candidate:
        return data
    if len(candidate) != 1:
        raise ValueError('无法唯一识别罪名输入框。')
    kind, node, props, variable, scope = candidate[0]
    var = name(variable, data)
    identifiers = {name(x, data) for x in walk(root) if x.type == 'identifier'}
    helper = '__attorneyChargeField'
    while helper in identifiers: helper += '_'
    norm = '__attorneyNormalizeCharges'
    while norm in identifiers or norm == helper: norm += '_'
    jsx = jsx_parts(node, data, aliases)
    runtime = raw(node.child_by_field_name('function').child_by_field_name('object'), data)
    police = b'null'
    extra_edits = []
    prop_data = raw(props, data)
    if kind == 'referral':
        police_nodes = [x for x in walk(scope) if x.type == 'member_expression'
                        and name(x.child_by_field_name('property'), data) == 'suggestedCharges'
                        and x.child_by_field_name('object') is not None
                        and x.child_by_field_name('object').type == 'identifier']
        owners = {raw(x.child_by_field_name('object'), data) for x in police_nodes}
        if len(owners) != 1:
            raise ValueError('无法安全识别警方建议罪名。')
        police = next(iter(owners)) + b'.suggestedCharges'
    else:
        parent = node.parent
        while parent is not None and parent != scope:
            outer = jsx_parts(parent, data, aliases)
            if outer is not None and name(outer[0], data) == 'label':
                extra_edits.append((outer[0].start_byte, outer[0].end_byte, b'"div"'))
                break
            parent = parent.parent
        if not extra_edits:
            raise ValueError('无法安全识别认罪协商输入标签。')
        prop_data = b'{...'+prop_data+b',"aria-label":"Offered charges"}'
    splits = []
    for x in walk(scope):
        if x.type != 'call_expression': continue
        func = x.child_by_field_name('function'); args = x.child_by_field_name('arguments')
        if func is None or func.type != 'member_expression' or args is None: continue
        obj, prop = func.child_by_field_name('object'), func.child_by_field_name('property')
        if obj is not None and obj.type == 'identifier' and name(obj,data) == var and name(prop,data) == 'split' and len(args.named_children) == 1 and name(args.named_children[0],data) == ',':
            splits.append(obj)
    if len(splits) != (1 if kind == 'referral' else 2):
        raise ValueError('无法安全识别罪名解析位置。')
    edits = [(node.start_byte,node.end_byte, helper.encode()+b'('+runtime+b','+prop_data+b','+police+b')')] + extra_edits
    edits += [(x.start_byte,x.end_byte,norm.encode()+b'('+raw(x,data)+b')') for x in splits]
    for start,end,value in sorted(edits, reverse=True): data = data[:start]+value+data[end:]
    prefix = f'import {{chargeField as {helper}, normalizeCharges as {norm}}} from {json.dumps("./"+facade)};\n'
    return prefix.encode()+data
