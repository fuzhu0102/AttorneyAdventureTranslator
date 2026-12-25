"""Extract visible arraignment hearing copy and its local text substitutions."""
_FIELDS = {'title', 'prompt', 'text', 'result', 'unavailable'}


def candidates(root, data, walk, literal):
    for node in walk(root):
        if node.type not in {'arrow_function', 'function_declaration', 'function_expression'}:
            continue
        body = node.child_by_field_name('body')
        if body is None:
            continue
        raw = data[body.start_byte:body.end_byte]
        if b'Not the State\'s to put off' not in raw or b'discovery-today' not in raw:
            continue
        bindings = {}
        pairs = []
        for item in walk(body):
            if item.type == 'variable_declarator':
                name = item.child_by_field_name('name'); value = item.child_by_field_name('value')
                if name is not None and name.type == 'identifier' and value is not None:
                    bindings[data[name.start_byte:name.end_byte]] = value
            elif item.type == 'pair':
                key = item.child_by_field_name('key'); value = item.child_by_field_name('value')
                if key is not None and value is not None and data[key.start_byte:key.end_byte].decode('utf8') in _FIELDS:
                    pairs.append(value)
        seen = set()
        def visit(value):
            if value.id in seen:
                return
            seen.add(value.id)
            found = literal(value, data)
            if found is not None:
                yield value
                if value.type != 'template_string':
                    return
                for child in value.named_children:
                    if child.type == 'template_substitution':
                        yield from visit(child)
            elif value.type == 'identifier':
                linked = bindings.get(data[value.start_byte:value.end_byte])
                if linked is not None:
                    yield from visit(linked)
            elif value.type == 'ternary_expression':
                for field in ('consequence', 'alternative'):
                    branch=value.child_by_field_name(field)
                    if branch is not None:
                        yield from visit(branch)
            elif value.type in {'template_substitution', 'parenthesized_expression'}:
                for child in value.named_children:
                    yield from visit(child)
        for value in pairs:
            yield from visit(value)
