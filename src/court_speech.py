"""Collect literal court speech passed through a verified SAY helper."""
from itertools import product
import re

KEY = 'renderer/VersusApp/court speech'
_SCOPE = {'program', 'statement_block', 'arrow_function', 'function_declaration',
          'function_expression', 'method_definition', 'catch_clause'}


def _scope(node):
    while node.parent is not None and node.type not in _SCOPE:
        node = node.parent
    return node


def _variants(node, data, literal, decode, bindings=None, depth=0):
    """Expand correlated conditional choices, retaining opaque expressions as slots."""
    bindings = {} if bindings is None else bindings
    if node is None or depth > 12:
        return []
    if node.type == 'parenthesized_expression' and len(node.named_children) == 1:
        return _variants(node.named_children[0], data, literal, decode, bindings, depth + 1)
    if node.type == 'ternary_expression':
        condition = node.child_by_field_name('condition')
        if condition is None:
            return []
        key = re.sub(rb'\s+', b'', data[condition.start_byte:condition.end_byte]).decode('utf8')
        choices = (bindings[key],) if key in bindings else (True, False)
        output = []
        for choice in choices:
            next_bindings = dict(bindings, **{key: choice})
            branch = node.child_by_field_name('consequence' if choice else 'alternative')
            output.extend(_variants(branch, data, literal, decode, next_bindings, depth + 1))
        return output[:33]
    if node.type == 'string':
        value = literal(node, data)
        return [([value[0]], bindings)] if value and not value[1] else []
    if node.type != 'template_string':
        return [([None], bindings)]
    current = [([], bindings)]
    cursor = node.start_byte + 1
    for sub in node.named_children:
        if sub.type != 'template_substitution':
            continue
        if len(sub.named_children) != 1:
            return []
        fragment = decode(data[cursor:sub.start_byte])
        updated = []
        for parts, state in current:
            for inner, next_state in _variants(sub.named_children[0], data, literal, decode, state, depth + 1):
                updated.append((parts + [fragment] + inner, next_state))
        if len(updated) > 32:
            return []
        current = updated
        cursor = sub.end_byte
    end = decode(data[cursor:node.end_byte - 1])
    return [(parts + [end], state) for parts, state in current]


def collect(screen, root, data, walk, name, literal, decode, record, dest):
    if screen != 'VersusApp':
        return
    declarations = {}
    for node in walk(root):
        if node.type == 'variable_declarator':
            ident = node.child_by_field_name('name')
            if ident is not None and ident.type == 'identifier':
                declarations.setdefault((_scope(node).id, name(ident, data)), []).append(node)
        if node.type in ('arrow_function', 'function_declaration', 'function_expression', 'method_definition'):
            params = node.child_by_field_name('parameters') or node.child_by_field_name('parameter')
            if params is not None:
                for ident in walk(params):
                    if ident.type == 'identifier':
                        declarations.setdefault((node.id, name(ident, data)), []).append(None)

    wrappers = {}
    for nodes in declarations.values():
        for decl in nodes:
            if decl is None:
                continue
            ident, fn = decl.child_by_field_name('name'), decl.child_by_field_name('value')
            if fn is None or fn.type != 'arrow_function':
                continue
            params = fn.child_by_field_name('parameters') or fn.child_by_field_name('parameter')
            params = params.named_children if params is not None and params.type == 'formal_parameters' else [params]
            if any(p is None or p.type != 'identifier' for p in params):
                continue
            for obj in walk(fn.child_by_field_name('body')):
                if obj.type != 'object':
                    continue
                pairs = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                         for p in obj.named_children if p.type == 'pair'}
                typ, entry = pairs.get('type'), pairs.get('entry')
                if typ is None or name(typ, data) != 'SAY' or entry is None or entry.type != 'object':
                    continue
                fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                          for p in entry.named_children if p.type == 'pair'}
                text = fields.get('text')
                if text is not None and text.type == 'identifier':
                    indexes = [i for i, param in enumerate(params) if name(param, data) == name(text, data)]
                    if len(indexes) == 1:
                        wrappers[decl.id] = indexes[0]

    def resolve(node, ident):
        current = _scope(node)
        while current is not None:
            hits = declarations.get((current.id, ident), [])
            if hits:
                return hits[0] if len(hits) == 1 else None
            current = _scope(current.parent) if current.parent is not None else None
        return None

    # Bind the reducer's actual rule converter, regardless of minified name.
    reducer = re.search(rb'case\s*["\']SAY["\']\s*:\s*return\s+\w+\.transcript\.push\(\{\.\.\.\w+\.entry,text:([\w$]+)\(\w+\.entry\.text,\w+\.file\.court\)', data)
    lower_court = False
    if reducer:
        converter = re.escape(reducer.group(1))
        lower_court = bool(re.search(rb'(?<![\w$])' + converter + rb'=\([^)]*\)=>.{0,300}?replace\(/\\bCrR\s*\(\?=\\d\)/g,["\']CrRLJ ', data))
    for call in walk(root):
        if call.type != 'call_expression':
            continue
        callee, args = call.child_by_field_name('function'), call.child_by_field_name('arguments')
        if callee is None or callee.type != 'identifier' or args is None:
            continue
        decl = resolve(call, name(callee, data))
        index = wrappers.get(decl.id) if decl is not None else None
        if index is None or index >= len(args.named_children):
            continue
        argument = args.named_children[index]
        if argument.type not in ('string', 'template_string'):
            continue
        variants = _variants(argument, data, literal, decode)
        if len(variants) > 32:
            continue
        for parts, _ in variants:
            text, slots = [], []
            for part in parts:
                if part is None:
                    token = '{%d}' % len(slots); slots.append(token); text.append(token)
                else:
                    text.append(part)
            source = ''.join(text)
            values = [source]
            if lower_court and re.search(r'\bCrR (?!4\.7\b)\d+\.\d+\b', source) and not re.search(r'\bCrR 4\.7\b', source):
                values.append(re.sub(r'\bCrR (?=(?!4\.7\b)\d+\.\d+\b)', 'CrRLJ ', source))
            for value in values:
                record(dest, value, 'VersusApp • court speech', KEY, tuple(slots), 2, preserve_existing=True)
