"""Extract correlated venue descriptions from generated court introductions."""
from dataclasses import replace


def collect(screen, root, data, walk, name, literal, decode, record, dest):
    if screen != 'VersusApp':
        return
    declarations = {}
    for node in walk(root):
        if node.type == 'variable_declarator':
            key, value = node.child_by_field_name('name'), node.child_by_field_name('value')
            if key is not None and value is not None and key.type == 'identifier':
                declarations.setdefault(name(key, data), []).append(value)

    for fn in walk(root):
        if fn.type != 'arrow_function':
            continue
        body = fn.child_by_field_name('body')
        if body is None or body.type != 'statement_block':
            continue
        local = {}
        for node in walk(body):
            if node.type == 'variable_declarator':
                key, value = node.child_by_field_name('name'), node.child_by_field_name('value')
                if key is not None and value is not None and key.type == 'identifier':
                    local[name(key, data)] = value
        for node in walk(body):
            if node.type != 'return_statement' or len(node.named_children) != 1:
                continue
            template = node.named_children[0]
            if template.type != 'template_string':
                continue
            substitutions = [x for x in template.named_children if x.type == 'template_substitution']
            raw = [data[x.named_children[0].start_byte:x.named_children[0].end_byte].decode() for x in substitutions if len(x.named_children) == 1]
            if len(raw) != len(substitutions):
                continue
            # All member accesses must refer to one local object obtained from a
            # single function call; this avoids mixing independent branches.
            import re
            matches = [re.fullmatch(r'(\w+)\.(\w+)(\.toLowerCase\(\))?', x) for x in raw]
            bases = {m.group(1) for m in matches if m}
            for base in bases:
                fields = {m.group(2) for m in matches if m and m.group(1) == base}
                binding = local.get(base)
                if len(fields) < 3 or binding is None or binding.type != 'call_expression':
                    continue
                callee = binding.child_by_field_name('function')
                candidates = declarations.get(name(callee, data), []) if callee else []
                if len(candidates) != 1 or candidates[0].type != 'arrow_function':
                    continue
                objects = []
                for obj in walk(candidates[0].child_by_field_name('body')):
                    if obj.type != 'object':
                        continue
                    values = {}
                    for pair in obj.named_children:
                        if pair.type != 'pair':
                            continue
                        key, value = pair.child_by_field_name('key'), pair.child_by_field_name('value')
                        val = literal(value, data) if value else None
                        if key is not None and val and not val[1]:
                            values[name(key, data)] = val[0]
                    if fields <= values.keys():
                        objects.append(values)
                if not objects:
                    continue
                counts = {}
                for identifier, value in local.items():
                    if value.type != 'ternary_expression':
                        continue
                    left = literal(value.child_by_field_name('consequence'), data)
                    right = literal(value.child_by_field_name('alternative'), data)
                    if left and right and not left[1] and len(right[1]) == 1:
                        counts[identifier] = (left[0], right[0])
                count_names = [x for x in raw if x in counts]
                if len(count_names) != 1:
                    continue
                for values in objects:
                    for count_value in counts[count_names[0]]:
                        result, tokens, cursor = [], [], template.start_byte + 1
                        for sub, expression, match in zip(substitutions, raw, matches):
                            result.append(decode(data[cursor:sub.start_byte]))
                            if match and match.group(1) == base:
                                val = values[match.group(2)]
                                result.append(val.lower() if match.group(3) else val)
                            elif expression == count_names[0]:
                                if '{0}' in count_value:
                                    token = '{%d}' % len(tokens); tokens.append(token)
                                    result.append(count_value.replace('{0}', token))
                                else:
                                    result.append(count_value)
                            else:
                                token = '{%d}' % len(tokens); tokens.append(token); result.append(token)
                            cursor = sub.end_byte
                        result.append(decode(data[cursor:template.end_byte - 1]))
                        record(dest, ''.join(result), 'VersusApp • court introduction • defendant name and charge count',
                               'renderer/VersusApp/court introduction', tuple(tokens), 2, preserve_existing=True)
                        pair = (''.join(result), tuple(tokens))
                        if pair in dest:
                            dest[pair] = replace(dest[pair], variable_types=('opaque',) * len(tokens))
