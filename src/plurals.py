"""Expand simple count-dependent English forms into translatable templates.

The caller retains the original candidate and records each returned source with
its ordinary context and key. Nothing here assumes a target language.
"""
from itertools import product


def _branch(node, data, literal):
    if node is None or node.type != "ternary_expression":
        return None
    condition = node.child_by_field_name("condition")
    if condition is None or condition.type != "binary_expression":
        return None
    op = condition.child_by_field_name("operator")
    left = condition.child_by_field_name("left")
    right = condition.child_by_field_name("right")
    if not all((op, left, right)):
        return None
    operator = data[op.start_byte:op.end_byte]
    left_raw = data[left.start_byte:left.end_byte]
    right_raw = data[right.start_byte:right.end_byte]
    if operator in (b"===", b"!==", b"==", b"!=") and (left_raw in (b"0", b"1") or right_raw in (b"0", b"1")):
        number = left_raw if left_raw in (b"0", b"1") else right_raw
        expression = right if left_raw in (b"0", b"1") else left
        predicate = b"eq" + number
    elif operator == b">" and right_raw == b"1":
        expression, predicate = left, b"gt1"
    else:
        return None
    branches = [node.child_by_field_name(name) for name in ("consequence", "alternative")]
    if not all(branch is not None and branch.type == "string" for branch in branches):
        return None
    values = [literal(branch, data) for branch in branches]
    if any(value is None or value[1] for value in values):
        return None
    # Restrict shared identity to simple reads; repeated calls may have side effects.
    identity = (data[expression.start_byte:expression.end_byte], predicate) if expression.type in {"identifier", "member_expression"} else None
    values = tuple(value[0] for value in values)
    if data[op.start_byte:op.end_byte] in (b"!==", b"!="):
        values = values[::-1]
    return (identity, values)


def _expand(parts):
    branches = [part for part in parts if isinstance(part, tuple)]
    if not branches or len(branches) > 4:
        return []
    groups = {}
    for index, (identity, _) in enumerate(branches):
        group = identity[0] if identity is not None else ("occurrence", index)
        groups.setdefault(group, []).append((index, identity[1] if identity is not None else None))
    possibilities = []
    for group in groups.values():
        options = []
        for number in (0, 1, 2, -1):
            mapping = {}
            for index, predicate in group:
                truth = (number == 0 if predicate == b"eq0" else number == 1 if predicate == b"eq1" else number > 1)
                mapping[index] = 0 if truth else 1
            if mapping not in options:
                options.append(mapping)
        options.sort(key=lambda item: tuple(item[index] for index, _ in group))
        possibilities.append(options)
    variants = []
    for selection in product(*possibilities):
        choices = {index: value for option in selection for index, value in option.items()}
        text, tokens, static = [], [], []
        branch_index = 0
        for part in parts:
            if isinstance(part, tuple):
                identity, values = part
                selected = values[choices[branch_index]]
                text.append(selected)
                static.append(selected)
                branch_index += 1
            elif part is None:
                token = "{" + str(len(tokens)) + "}"
                tokens.append(token)
                text.append(token)
            else:
                text.append(part)
                static.append(part)
        if not any(char.isalpha() for fragment in static for char in fragment):
            continue
        pair = ("".join(text), tuple(tokens))
        if pair not in variants:
            variants.append(pair)
    return variants


def template_variants(node, data, literal, decode, *, observe=None):
    """Return (source, placeholders) for simple count branches in a JS template."""
    if node.type != "template_string":
        return []
    parts, cursor = [], node.start_byte + 1
    slots = []
    for child in node.named_children:
        if child.type != "template_substitution":
            continue
        parts.append(decode(data[cursor:child.start_byte]))
        expr = child.named_children[0] if child.named_child_count == 1 else None
        parts.append(_branch(expr, data, literal))
        if parts[-1] is None:
            slots.append(expr)
        cursor = child.end_byte
    parts.append(decode(data[cursor:node.end_byte - 1]))
    variants = _expand(parts)
    if observe and slots:
        for source, _ in variants:
            observe(source, slots)
    return variants


def sequence_variants(items, data, literal, *, observe=None):
    """Expand a contiguous React children sequence; callers handle element boundaries."""
    parts = []
    for item in items:
        branch = _branch(item, data, literal)
        if branch is not None:
            parts.append(branch)
        else:
            value = literal(item, data)
            parts.append(value[0] if value is not None and not value[1] else None)
    variants = _expand(parts)
    if observe and variants:
        slots = [item for item, part in zip(items, parts) if part is None]
        for source, _ in variants:
            observe(source, slots)
    return variants
