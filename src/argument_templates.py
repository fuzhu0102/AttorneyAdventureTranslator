"""Bounded expansion of displayed evidence-backed argument templates."""
from itertools import product
from dataclasses import replace
import re


def _variants(node, data, literal, decode, classify, depth=0):
    if node is None or depth > 8:
        return []
    if node.type == 'parenthesized_expression' and len(node.named_children) == 1:
        return _variants(node.named_children[0], data, literal, decode, classify, depth + 1)
    if node.type == 'ternary_expression':
        return sum((_variants(node.child_by_field_name(k), data, literal, decode, classify, depth + 1)
                    for k in ('consequence', 'alternative')), [])
    if node.type == 'string':
        value = literal(node, data)
        return [[value[0]]] if value else []
    if node.type != 'template_string':
        # Dynamic values remain opaque; record their origin only for scoped lookup.
        kind = classify(node)
        return [[('slot', kind)]]
    choices, cursor = [], node.start_byte + 1
    for sub in node.named_children:
        if sub.type != 'template_substitution':
            continue
        choices.append([[decode(data[cursor:sub.start_byte])]])
        if len(sub.named_children) != 1:
            return []
        choices.append(_variants(sub.named_children[0], data, literal, decode, classify, depth + 1))
        cursor = sub.end_byte
    choices.append([[decode(data[cursor:node.end_byte - 1])]])
    if any(not choice for choice in choices):
        return []
    combinations = 1
    for choice in choices:
        combinations *= len(choice)
    if combinations > 32:
        return []
    return [sum(parts, []) for parts in product(*choices)]


def collect(screen, root, data, walk, name, literal, decode, record, dest):
    if screen != 'VersusApp':
        return
    scope_types = {'program', 'statement_block', 'arrow_function', 'function_declaration',
                   'function_expression', 'method_definition', 'catch_clause'}
    def scope(node):
        while node.parent is not None and node.type not in scope_types:
            node = node.parent
        return node
    declarations = {}
    for node in walk(root):
        if node.type != 'variable_declarator':
            continue
        key, value = node.child_by_field_name('name'), node.child_by_field_name('value')
        if key is not None and key.type == 'identifier' and value is not None:
            declarations.setdefault((scope(node).id, name(key, data)), []).append(value)

    def resolve(identifier, site):
        current = scope(site)
        while current is not None:
            matches = declarations.get((current.id, identifier), [])
            if matches:
                return matches[0] if len(matches) == 1 else None
            current = scope(current.parent) if current.parent is not None else None
        return None

    for obj in walk(root):
        if obj.type != 'object':
            continue
        pairs = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                 for p in obj.named_children if p.type == 'pair' and p.child_by_field_name('key') is not None}
        if 'text' not in pairs:
            continue
        evidence_argument = bool({'restsOnEvidenceIds', 'elementIds'} & pairs.keys())
        text_node = pairs['text']
        strike = (not evidence_argument and text_node.type == 'template_string'
                  and data[text_node.start_byte:text_node.end_byte].startswith(b'`Move to strike ' )
                  and name(pairs.get('stage'), data) in ('TRIAL',))
        if not evidence_argument and not strike:
            continue
        element_expr = pairs.get('elementIds')
        element_raw = data[element_expr.start_byte:element_expr.end_byte].decode('utf8') if element_expr else ''
        evidence_expr = pairs.get('restsOnEvidenceIds') or pairs.get('evidenceId')
        evidence_raw = data[evidence_expr.start_byte:evidence_expr.end_byte].decode('utf8') if evidence_expr else ''
        def element_link(expression, depth=0, seen=frozenset()):
            if expression is None or depth > 6 or expression.id in seen:
                return False
            seen = seen | {expression.id}
            raw = data[expression.start_byte:expression.end_byte].decode('utf8')
            if '.elementIds' in raw:
                return True
            if element_raw and re.fullmatch(r'[\w$]+', element_raw) and re.search(r'(?<![\w$])' + re.escape(element_raw) + r'(?![\w$])', raw):
                return True
            if expression.type == 'identifier':
                binding = resolve(raw, expression)
                return element_link(binding, depth + 1, seen)
            return any(element_link(child, depth + 1, seen) for child in expression.named_children)

        def classify(expression, depth=0, seen=frozenset(), trusted=False):
            if depth > 8 or expression.id in seen:
                return 'opaque'
            seen = seen | {expression.id}
            raw = data[expression.start_byte:expression.end_byte].decode('utf8')
            # Only remove the transformation after tracing the receiver.
            lower = re.fullmatch(r'([\w$]+(?:\.label)?)\.toLowerCase\(\)', raw)
            if lower:
                receiver = lower.group(1)
                if receiver.endswith('.label'):
                    base = receiver[:-6]
                    return 'label' if re.search(r'(?<![\w$])' + re.escape(base) + r'\.id\b', element_raw) else 'opaque'
                binding = resolve(receiver, expression)
                return classify(binding, depth + 1, seen, trusted) if binding is not None else 'opaque'
            title = re.fullmatch(r'([\w$]+)\.title', raw)
            if title:
                base = title.group(1)
                return 'title' if re.search(r'(?<![\w$])' + re.escape(base) + r'\.id\b', evidence_raw) or name(pairs.get('evidenceId'), data) == base + '.id' else 'opaque'
            if expression.type == 'identifier':
                binding = resolve(raw, expression)
                return classify(binding, depth + 1, seen, trusted) if binding is not None else 'opaque'
            if expression.type == 'ternary_expression':
                kinds = {classify(expression.child_by_field_name(k), depth + 1, seen, trusted)
                         for k in ('consequence', 'alternative') if expression.child_by_field_name(k) is not None}
                kinds.discard('opaque')
                return next(iter(kinds)) if len(kinds) == 1 else 'opaque'
            if expression.type == 'call_expression':
                callee = expression.child_by_field_name('function')
                if callee is not None and callee.type == 'identifier':
                    binding = resolve(name(callee, data), expression)
                    args = expression.child_by_field_name('arguments')
                    linked = args is not None and any(element_link(arg) for arg in args.named_children)
                    return classify(binding, depth + 1, seen, trusted or linked) if binding is not None else 'opaque'
            # A local resolver or selection of element labels supplies a value
            # from the element table; merely lowercasing some value is not enough.
            if '.find(' in raw and re.search(r'\?*\.label\b', raw) and (trusted or element_link(expression)):
                return 'label'
            return 'opaque'
        for parts in _variants(pairs['text'], data, literal, decode, classify):
            source, tokens, kinds = [], [], []
            for part in parts:
                if isinstance(part, tuple):
                    token = '{%d}' % len(tokens)
                    tokens.append(token); kinds.append(part[1]); source.append(token)
                else:
                    source.append(part)
            source = ''.join(source)
            if strike:
                kinds = ['objection'] * len(kinds)
            record(dest, source, 'VersusApp • evidence argument • evidence title or element label',
                   'renderer/VersusApp/evidence argument', tuple(tokens), 2, preserve_existing=True)
            pair = (source, tuple(tokens))
            if pair in dest:
                dest[pair] = replace(dest[pair], variable_types=tuple(kinds))
