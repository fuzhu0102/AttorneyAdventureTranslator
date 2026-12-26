"""Collect values that flow to the versus witness-intent display."""


def collect(screen, root, data, walk, name, literal, record, dest):
    if screen != 'VersusApp':
        return
    pairs = [node for node in walk(root) if node.type == 'pair']
    # Require an actual JSX children read of the same field before following it.
    displayed = any(name(p.child_by_field_name('key'), data) == 'children'
                    and p.child_by_field_name('value') is not None
                    and p.child_by_field_name('value').type == 'member_expression'
                    and name(p.child_by_field_name('value').child_by_field_name('property'), data) == 'intent'
                    and p.parent is not None and p.parent.type == 'object'
                    and p.parent.parent is not None and p.parent.parent.type == 'arguments'
                    and p.parent.parent.parent is not None and p.parent.parent.parent.type == 'call_expression'
                    and name(p.parent.parent.parent.child_by_field_name('function'), data).endswith(('.jsx', '.jsxs'))
                    for p in pairs)
    if not displayed:
        return
    definitions = {}
    for node in walk(root):
        if node.type == 'variable_declarator':
            key, value = node.child_by_field_name('name'), node.child_by_field_name('value')
            if key is not None and key.type == 'identifier' and value is not None and value.type == 'object':
                definitions.setdefault(name(key, data), []).append(value)

    def dictionary(node):
        if node is None or node.type != 'subscript_expression':
            return None
        table = node.child_by_field_name('object')
        index = node.child_by_field_name('index')
        if table is None or table.type != 'identifier' or index is None or index.type != 'member_expression':
            return None
        matches = definitions.get(name(table, data), [])
        if len(matches) != 1:
            return None
        fields = {}
        for pair in matches[0].named_children:
            if pair.type != 'pair':
                return None
            key, value = pair.child_by_field_name('key'), pair.child_by_field_name('value')
            text = literal(value, data) if value is not None else None
            if key is None or text is None or text[1] or not text[0].strip():
                return None
            fields[name(key, data)] = text[0]
        return data[index.start_byte:index.end_byte], fields

    def emit(source, tokens):
        record(dest, source, 'VersusApp • witness examination • displayed explanation',
               'renderer/VersusApp/question intent', tokens, 2, preserve_existing=True)

    def visit(node, depth=0):
        if node is None or depth > 8:
            return
        value = literal(node, data)
        if value is not None:
            if value[0].strip():
                emit(*value)
            return
        if node.type != 'ternary_expression':
            return
        left, right = (node.child_by_field_name(k) for k in ('consequence', 'alternative'))
        a, b = dictionary(left), dictionary(right)
        condition = node.child_by_field_name('condition')
        condition_raw = data[condition.start_byte:condition.end_byte] if condition is not None else b''
        import re
        direct_test = re.fullmatch(rb'[\w$]+\s*(?:===|==)\s*[\"\']direct[\"\']', condition_raw)
        if a and b and direct_test and a[0] == b[0] and a[1].keys() == b[1].keys() and len(a[1]) >= 2:
            for text in (*a[1].values(), *b[1].values()):
                emit(text, ())
            return
        visit(left, depth + 1)
        visit(right, depth + 1)

    for pair in pairs:
        if name(pair.child_by_field_name('key'), data) == 'intent':
            visit(pair.child_by_field_name('value'))
