"""Identify player-facing tutorial callback return expressions."""
import re

_FIELDS = {'description', 'hint', 'offScreenHint', 'blurb'}


def status_choices(root, data, walk, literal):
    """Sibling text labels assigned to the same local variable before JSX display."""
    declarations, writes, rendered, unsafe = {}, {}, set(), set()
    owner_types = {'arrow_function', 'function_expression', 'function_declaration', 'method_definition'}
    for node in walk(root):
        kind = node.type
        if kind not in {'pair', 'variable_declarator', 'assignment_expression', 'augmented_assignment_expression', 'update_expression'}:
            continue
        if kind == 'pair':
            key = node.child_by_field_name('key')
            if key is None or data[key.start_byte:key.end_byte] != b'children':
                continue
            call = node.parent.parent if node.parent else None
            if call is None or call.type != 'arguments' or not call.named_children:
                continue
            tag = literal(call.named_children[0], data)
            if not tag or tag[0] not in ('span','div','strong','p','small','label','b','em','h2','h3'):
                continue
        field = {'pair':'value', 'variable_declarator':'name', 'update_expression':'argument'}.get(kind, 'left')
        ident = node.child_by_field_name(field)
        if ident is None or ident.type != 'identifier':
            continue
        owner = node.parent
        while owner is not None and owner.type not in owner_types:
            owner = owner.parent
        if owner is None:
            continue
        token = owner.id, data[ident.start_byte:ident.end_byte]
        if kind == 'pair':
            rendered.add(token)
        elif kind == 'variable_declarator':
            if token in declarations or node.parent.parent != owner.child_by_field_name('body'):
                unsafe.add(token)
            declarations[token] = node.child_by_field_name('value')
        elif kind == 'assignment_expression':
            writes.setdefault(token, []).append(node.child_by_field_name('right'))
        else:
            unsafe.add(token)
    for token, initial in declarations.items():
        if token in unsafe or token not in rendered or token not in writes:
            continue
        labels = []
        for expr in [initial, *writes[token]]:
            if expr is None or expr.type != 'string':
                break
            parsed = literal(expr, data)
            if not parsed or parsed[1] or not re.fullmatch(r"[A-Z][A-Za-z'’]*(?:[ -][A-Za-z'’]+){0,5}", parsed[0]):
                break
            labels.append((expr, parsed[0]))
        else:
            if len({label for _, label in labels}) >= 2:
                yield labels


def tutorial_returns(root, data, name, walk):
    if not name.rsplit('/', 1)[-1].startswith('TutorialManager-'):
        return
    for node in walk(root):
        if node.type != 'pair':
            continue
        key = node.child_by_field_name('key')
        value = node.child_by_field_name('value')
        if key is None or data[key.start_byte:key.end_byte].decode('utf-8') not in _FIELDS:
            continue
        if value is None or value.type not in {'arrow_function', 'function_expression'}:
            continue
        body = value.child_by_field_name('body')
        if body is None:
            continue
        if body.type != 'statement_block':
            yield key, body
            continue
        stack = list(reversed(body.named_children))
        while stack:
            child = stack.pop()
            if child.type in {'arrow_function', 'function_expression', 'function_declaration'}:
                continue
            if child.type == 'return_statement' and child.named_children:
                yield key, child.named_children[0]
                continue
            stack.extend(reversed(child.named_children))

_DISPLAY_FIELDS = {'prompt', 'description', 'hint', 'offScreenHint', 'message',
                   'tooltip', 'feedback', 'unavailable', 'readyMeans'}


def visible_bindings(root, data, walk):
    """Find local bindings directly referenced by visible object fields."""
    for function in walk(root):
        if function.type not in {'arrow_function', 'function_expression', 'function_declaration'}:
            continue
        body = function.child_by_field_name('body')
        if body is None:
            continue
        nodes = []
        stack = [body]
        while stack:
            node = stack.pop()
            if node != body and node.type in {'arrow_function', 'function_expression', 'function_declaration'}:
                continue
            nodes.append(node)
            stack.extend(reversed(node.named_children))
        bindings = {}
        references = []
        for node in nodes:
            if node.type == 'variable_declarator':
                name = node.child_by_field_name('name')
                value = node.child_by_field_name('value')
                if name is not None and name.type == 'identifier' and value is not None:
                    bindings[data[name.start_byte:name.end_byte]] = value
            elif node.type == 'pair':
                key = node.child_by_field_name('key')
                value = node.child_by_field_name('value')
                if key is not None and value is not None and data[key.start_byte:key.end_byte].decode('utf-8') in _DISPLAY_FIELDS:
                    for child in walk(value):
                        if child.type == 'identifier':
                            references.append((key, data[child.start_byte:child.end_byte]))
        seen = set()
        for key, identifier in references:
            value = bindings.get(identifier)
            if value is not None and value.id not in seen:
                seen.add(value.id)
                yield key, value


def complete_sentences(node, data, literal):
    """Yield literal sentence branches, excluding conditions and call arguments."""
    stack = [node]
    while stack:
        item = stack.pop()
        value = literal(item, data)
        if value is not None:
            text = value[0].strip()
            if (len(text) >= 45 and len(text.split()) >= 7
                    and re.search(r'[.!?][\s"\u201d)]*$', text)
                    and not re.search(r'(?:https?://|<[^>]+>|\b(?:error|exception|undefined|null|stack trace|console)\b|(?:className|\b(?:bg|text|border|hover)-[a-z]))', text, re.I)):
                yield item
        elif item.type == 'ternary_expression':
            for field in ('alternative', 'consequence'):
                child = item.child_by_field_name(field)
                if child is not None:
                    stack.append(child)
        elif item.type == 'parenthesized_expression':
            stack.extend(reversed(item.named_children))



def direct_sentences(root, data, walk, literal):
    """Yield sentence literals directly returned or selected by a conditional."""
    # A React state setter is eligible only when its state value appears in
    # a children/text/message property in the same component scope.
    def scope(node):
        while node is not None:
            if node.type in {'arrow_function', 'function_expression', 'function_declaration'}:
                return node.id
            node = node.parent
        return None

    state_pairs = {}
    displayed = set()
    for item in walk(root):
        if item.type == 'variable_declarator':
            name = item.child_by_field_name('name')
            value = item.child_by_field_name('value')
            if name is not None and name.type == 'array_pattern' and value is not None and value.type == 'call_expression':
                function = value.child_by_field_name('function')
                names = name.named_children
                if function is not None and data[function.start_byte:function.end_byte].endswith(b'useState') and len(names) == 2:
                    state_pairs[(scope(item), data[names[1].start_byte:names[1].end_byte])] = data[names[0].start_byte:names[0].end_byte]
        elif item.type == 'pair':
            key = item.child_by_field_name('key')
            value = item.child_by_field_name('value')
            if key is not None and value is not None and data[key.start_byte:key.end_byte] in (b'children', b'text', b'message'):
                if value.type == 'identifier':
                    displayed.add((scope(item), data[value.start_byte:value.end_byte]))
    setters = {(owner, setter) for (owner, setter), state in state_pairs.items() if (owner, state) in displayed}
    indirect = set()
    for call in walk(root):
        if call.type != 'call_expression':
            continue
        function = call.child_by_field_name('function')
        args = call.child_by_field_name('arguments')
        if function is None or args is None:
            continue
        name = data[function.start_byte:function.end_byte]
        owner = call.parent
        while owner is not None:
            if owner.type in {'arrow_function', 'function_expression', 'function_declaration'}:
                if (owner.id, name) in setters:
                    for arg in args.named_children:
                        if arg.type == 'identifier':
                            indirect.add((scope(call), data[arg.start_byte:arg.end_byte]))
                    break
            owner = owner.parent
    for node in walk(root):
        if node.type not in {'string', 'template_string'}:
            continue
        parent = node.parent
        if parent is None:
            continue
        eligible = parent.type == 'return_statement'
        if parent.type == 'arrow_function':
            eligible = parent.child_by_field_name('body') == node
        if parent.type == 'ternary_expression':
            eligible = node in (parent.child_by_field_name('consequence'),
                                parent.child_by_field_name('alternative'))
        if parent.type == 'arguments' and parent.parent is not None and parent.parent.type == 'call_expression':
            function = parent.parent.child_by_field_name('function')
            name = data[function.start_byte:function.end_byte] if function is not None else b''
            owner = parent.parent
            eligible = False
            while owner is not None:
                if owner.type in {'arrow_function', 'function_expression', 'function_declaration'} and (owner.id, name) in setters:
                    eligible = True
                    break
                owner = owner.parent
            eligible = eligible or name in {b'alert', b'confirm', b'window.alert', b'window.confirm'}
        if parent.type == 'assignment_expression':
            left = parent.child_by_field_name('left')
            right = parent.child_by_field_name('right')
            eligible = (right == node and left is not None and left.type == 'identifier'
                        and (scope(parent), data[left.start_byte:left.end_byte]) in indirect)
        if not eligible:
            continue
        yield from complete_sentences(node, data, literal)
