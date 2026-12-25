"""Identify player-facing tutorial callback return expressions."""
import re

_FIELDS = {'description', 'hint', 'offScreenHint', 'blurb'}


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
