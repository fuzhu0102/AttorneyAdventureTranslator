"""Static motion-ruling display candidates from the verified game structure."""
from itertools import product


def candidates(screen, root, data, walk, name, literal, decode):
    if screen != 'VersusApp':
        return
    for node in walk(root):
        if node.type == 'object':
            fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                      for p in node.named_children if p.type == 'pair'}
            if ({'id', 'label', 'argument', 'liesAgainst'} <= fields.keys() or
                    {'id', 'label', 'argument', 'strength'} <= fields.keys()):
                for key in ('label', 'argument', 'whenDenied'):
                    value = fields.get(key)
                    if value is not None and value.type == 'string':
                        found = literal(value, data)
                        if found:
                            yield found
        if node.type != 'function_declaration':
            continue
        raw = data[node.start_byte:node.end_byte]
        if not all(marker in raw for marker in (b'excludedEvidenceIds:', b'barredTags:', b'filingCredibility:', b'MOTION_FOR_CONTINUANCE', b'Counsel does not resist.')):
            continue
        for child in walk(node):
            if child.type == 'string':
                found = literal(child, data)
                if found and (' ' in found[0] or found[0].endswith('.')) and len(found[0]) > 3:
                    yield found
            elif child.type == 'template_string':
                segments = [('', 0)]
                for part in child.named_children:
                    if part.type == 'string_fragment':
                        text = decode(data[part.start_byte:part.end_byte])
                        segments = [(s + text, count) for s, count in segments]
                    elif part.type == 'template_substitution':
                        expression = part.named_children[0] if part.named_children else None
                        if expression is not None and expression.type == 'ternary_expression':
                            alternatives = [expression.child_by_field_name('consequence'), expression.child_by_field_name('alternative')]
                            found = [literal(a, data) if a is not None and a.type == 'string' else None for a in alternatives]
                            if all(x is not None for x in found):
                                segments = [(s + option[0], count) for (s, count), option in product(segments, found)]
                                continue
                        segments = [(s + '{' + str(count) + '}', count + 1) for s, count in segments]
                for source, count in segments:
                    if source.strip() and count:
                        yield source, tuple('{' + str(i) + '}' for i in range(count))
