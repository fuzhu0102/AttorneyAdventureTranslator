"""Static, conservative descriptions of inline presentation slots.

Only source-code literals and element types are inspected; runtime values are
never evaluated. Ambiguous descriptions are discarded by describe().
"""
from __future__ import annotations

import re

_TAGS = {'strong', 'em', 'b', 'i', 'span'}
_PARENTS = {'p', 'span', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
# Closed vocabulary avoids treating hard-coded personal names as UI labels.
_WORDS = {'file', 'review', 'request', 'signature', 'rule', 'acknowledgment',
          'disclaimer', 'notice', 'privacy', 'warning', 'important', 'note',
          'example', 'information', 'description', 'evidence', 'action',
          'status', 'details', 'required', 'optional', 'terms', 'definition'}


def _safe_label(text):
    value = text.strip()
    if not value or len(value) > 48 or not re.fullmatch(r'[A-Za-z\[\] :.-]+', value):
        return ''
    words = re.findall(r'[A-Za-z]+', value.lower())
    return value if words and len(words) <= 4 and all(word in _WORDS for word in words) else ''


def collect(root, data, aliases, walk, jsx_parts, literal, name):
    """Return {(parent tag, skeleton): {slot descriptions}} for static JSX."""
    found = {}
    for node in walk(root):
        parsed = jsx_parts(node, data, aliases)
        if not parsed:
            continue
        tag, props = parsed
        parent = literal(tag, data)
        if not parent or parent[0] not in _PARENTS or props.type != 'object':
            continue
        if any(p.type != 'pair' for p in props.named_children):
            continue
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value') for p in props.named_children}
        if any(k.startswith('on') or k in {'contentEditable', 'hidden', 'dangerouslySetInnerHTML'} for k in fields):
            continue
        children = fields.get('children')
        if children is None or children.type != 'array':
            continue
        pieces, slots = [], []
        for child in children.named_children:
            value = literal(child, data)
            if value and not value[1] and child.type == 'string':
                pieces.append(value[0]); continue
            inline = jsx_parts(child, data, aliases)
            if not inline:
                break
            inner, opts = inline
            inner_tag = literal(inner, data)
            if not inner_tag or inner_tag[0] not in _TAGS or opts.type != 'object' or any(p.type != 'pair' for p in opts.named_children):
                break
            inner_fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value') for p in opts.named_children}
            if any(k.startswith('on') or k in {'contentEditable', 'hidden', 'dangerouslySetInnerHTML'} for k in inner_fields):
                break
            child_node = inner_fields.get('children')
            label = literal(child_node, data) if child_node is not None and child_node.type == 'string' else None
            safe = _safe_label(label[0]) if label and not label[1] else ''
            slots.append((inner_tag[0], safe))
            pieces.append('{' + str(len(slots) - 1) + '}')
        else:
            source = ''.join(pieces)
            if 1 <= len(slots) <= 4 and 12 <= len(source) <= 240 and len(re.sub(r'\{\d+\}', '', source).strip()) >= 8:
                found.setdefault((parent[0], source), set()).add(tuple(slots))
    return found


def describe(evidence):
    """Describe a unique static slot layout, or return empty for ambiguity."""
    if len(evidence) != 1:
        return ''
    layout = next(iter(evidence))
    # When every slot is dynamic, element type alone adds no useful context.
    if not any(label for _, label in layout):
        return ''
    slots = [f'{{{i}}}: <{tag}>' + (f' static label "{label}"' if label else ' dynamic content omitted')
             for i, (tag, label) in enumerate(layout)]
    return 'Inline slots (static source only): ' + '; '.join(slots) + '.'


def slot_meanings(evidence):
    """Describe only a uniquely verified, safe static label in each inline slot.

    Empty labels include dynamic expressions and literals outside the conservative
    vocabulary; neither their contents nor an inferred identity are exposed.
    """
    if len(evidence) != 1:
        return {}
    layout = next(iter(evidence))
    return {
        '{' + str(i) + '}': 'Inline <' + tag + '> fixed UI label: "' + label + '"'
        for i, (tag, label) in enumerate(layout) if label
    }
