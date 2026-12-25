"""Recover task titles derived by the game's evidence-description formatter."""

import re


def candidates(screen, root, data, walk, name, literal):
    if screen != 'Main game':
        return
    for pair in walk(root):
        if pair.type != 'pair' or name(pair.child_by_field_name('key'), data) != 'describe':
            continue
        obj = pair.parent
        if obj is None or obj.type != 'object':
            continue
        keys = {name(child.child_by_field_name('key'), data) for child in obj.named_children if child.type == 'pair'}
        if not {'tags', 'title', 'describe'} <= keys:
            continue
        fn = pair.child_by_field_name('value')
        if fn is None or fn.type != 'arrow_function':
            continue
        body = fn.child_by_field_name('body')
        if body is None:
            continue
        if body.type == 'statement_block':
            expressions = [x.named_children[0] for x in body.named_children
                           if x.type == 'return_statement' and len(x.named_children) == 1]
        else:
            expressions = [body]
        for expression in expressions:
            if expression.type not in {'template_string', 'string'}:
                continue
            value = literal(expression, data)
            if value is None:
                continue
            source = re.split(r'[:.]', value[0], maxsplit=1)[0].strip()
            if not source or re.search(r'\{\d+\}', source):
                continue
            if len(source) > 60:
                source = source[:57].rstrip() + '...'
            yield source
