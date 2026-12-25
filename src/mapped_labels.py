"""Collect static row labels only where a map callback renders the field."""

_ALLOWED = {'children', 'title', 'aria-label', 'aria-description', 'alt'}


def candidates(screen, root, data, walk, name, literal, scope):
    nodes = list(walk(root))
    declarations = {}
    for node in nodes:
        if node.type != 'variable_declarator':
            continue
        ident, value = node.child_by_field_name('name'), node.child_by_field_name('value')
        if ident is None or ident.type != 'identifier' or value is None:
            continue
        key = (scope(node).id, name(ident, data))
        declarations.setdefault(key, []).append(value)
    for call in nodes:
        if call.type != 'call_expression':
            continue
        func, args = call.child_by_field_name('function'), call.child_by_field_name('arguments')
        if func is None or func.type != 'member_expression' or args is None:
            continue
        if name(func.child_by_field_name('property'), data) != 'map':
            continue
        array = func.child_by_field_name('object')
        if array is None:
            continue
        if array.type == 'identifier':
            current = scope(call)
            matches = []
            while current is not None:
                matches = declarations.get((current.id, name(array, data)), [])
                params = current.child_by_field_name('parameters') or current.child_by_field_name('parameter')
                shadowed = params is not None and any(part.type == 'identifier' and name(part, data) == name(array, data) for part in walk(params))
                if matches or shadowed or current.parent is None:
                    break
                current = scope(current.parent)
            if len(matches) != 1:
                continue
            array = matches[0]
        if array.type != 'array' or not array.named_children:
            continue
        if len(args.named_children) != 1 or args.named_children[0].type != 'arrow_function':
            continue
        callback = args.named_children[0]
        params = callback.child_by_field_name('parameters')
        single = callback.child_by_field_name('parameter')
        if params is not None and len(params.named_children) == 1:
            param = params.named_children[0]
        elif single is not None:
            param = single
        else:
            continue
        tuple_vars, object_var = {}, None
        if param.type == 'array_pattern':
            for index, item in enumerate(param.named_children):
                if item.type == 'identifier':
                    tuple_vars[name(item, data)] = index
        elif param.type == 'identifier':
            object_var = name(param, data)
        else:
            continue
        rendered = set()
        callback_nodes = list(walk(callback))
        for jsx in callback_nodes:
            if jsx.type != 'call_expression':
                continue
            ancestor = jsx.parent
            nested = False
            while ancestor is not None and ancestor != callback:
                if ancestor.type in {'arrow_function', 'function_expression', 'function_declaration'}:
                    nested = True
                    break
                ancestor = ancestor.parent
            if nested or ancestor is None:
                continue
            fn, jargs = jsx.child_by_field_name('function'), jsx.child_by_field_name('arguments')
            if fn is None or fn.type != 'member_expression' or name(fn.child_by_field_name('property'), data) not in {'jsx', 'jsxs'} or jargs is None or len(jargs.named_children) < 2:
                continue
            props = jargs.named_children[1]
            if props.type != 'object':
                continue
            for pair in props.named_children:
                if pair.type != 'pair' or name(pair.child_by_field_name('key'), data) not in _ALLOWED:
                    continue
                value = pair.child_by_field_name('value')
                if value is None:
                    continue
                if value.type == 'identifier' and name(value, data) in tuple_vars:
                    rendered.add(('tuple', tuple_vars[name(value, data)]))
                elif value.type == 'member_expression' and object_var:
                    obj, prop = value.child_by_field_name('object'), value.child_by_field_name('property')
                    if obj is not None and obj.type == 'identifier' and name(obj, data) == object_var and prop is not None:
                        rendered.add(('object', name(prop, data)))
        # Do not collect a display field also used as a key, route, event or
        # input value: those can contain business identifiers or user data.
        for kind, column in rendered:
            unsafe = False
            for part in callback_nodes:
                matches = (kind == 'tuple' and part.type == 'identifier' and
                           name(part, data) in tuple_vars and tuple_vars[name(part, data)] == column)
                if kind == 'object' and part.type == 'member_expression':
                    obj, prop = part.child_by_field_name('object'), part.child_by_field_name('property')
                    matches = (obj is not None and prop is not None and obj.type == 'identifier' and
                               name(obj, data) == object_var and name(prop, data) == column)
                if not matches or (part.parent and part.parent.type == 'array_pattern'):
                    continue
                parent = part.parent
                if parent is None or parent.type != 'pair' or parent.child_by_field_name('value') != part or name(parent.child_by_field_name('key'), data) not in _ALLOWED:
                    unsafe = True
                    break
            if unsafe:
                continue
            for row in array.named_children:
                if kind == 'tuple' and row.type == 'array' and column < len(row.named_children):
                    value = row.named_children[column]
                elif kind == 'object' and row.type == 'object':
                    fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                              for p in row.named_children if p.type == 'pair'}
                    value = fields.get(column)
                else:
                    continue
                if value is not None and value.type == 'string' and literal(value, data):
                    yield 'mapped label', value
