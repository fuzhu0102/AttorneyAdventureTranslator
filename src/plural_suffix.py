"""Recognize only simple JavaScript empty/s plural suffix substitutions."""


def collect(root, data, walk, literal):
    out = {}
    for node in walk(root):
        if node.type != 'template_string':
            continue
        whole = literal(node, data)
        if whole is None or not whole[1]:
            continue
        slots = []
        substitutions = [c for c in node.named_children if c.type == 'template_substitution']
        for index, sub in enumerate(substitutions):
            children = sub.named_children
            if len(children) != 1 or children[0].type != 'ternary_expression':
                continue
            branch = children[0]
            a, b = branch.child_by_field_name('consequence'), branch.child_by_field_name('alternative')
            if a is None or b is None or a.type != 'string' or b.type != 'string':
                continue
            av, bv = literal(a, data), literal(b, data)
            if av is not None and bv is not None and {av[0], bv[0]} == {'', 's'}:
                slots.append(index)
        # An identical template with a different expression is ambiguous.
        source = whole[0]
        signature = tuple(slots)
        if source in out and out[source] != signature:
            out[source] = None
        else:
            out.setdefault(source, signature)
    return out
