"""Conservative action links within a small JSX container."""
from bisect import bisect_left
import re

_KEY = 'panel_actions:sites'


def _jsx(node, data, name):
    if node.type != 'call_expression':
        return None
    fun = node.child_by_field_name('function')
    args = node.child_by_field_name('arguments')
    if not fun or fun.type != 'member_expression' or not args or args.named_child_count < 2:
        return None
    if name(fun.child_by_field_name('property'), data) not in ('jsx', 'jsxs'):
        return None
    tag, props = args.named_children[:2]
    if tag.type not in ('string', 'identifier', 'member_expression') or props.type != 'object':
        return None
    fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
              for p in props.named_children if p.type == 'pair'}
    return name(tag, data), fields


def collect(screen, path, root, data, groups, walk, name, literal, evidence):
    sites = evidence.setdefault(_KEY, {})
    candidates = [item for group, values in groups.items()
                  if isinstance(group, tuple) and group[:2] == (path, 'ui')
                  for item in values.values()]
    candidates.sort(key=lambda item: item.position[1])
    positions = [item.position[1] for item in candidates]
    jsx_cache = {}
    button_cache = {}
    icon_cache = {}
    paragraph_cache = {}

    def parsed_jsx(node):
        key = node.id
        if key in jsx_cache:
            return jsx_cache[key]
        value = _jsx(node, data, name)
        jsx_cache[key] = value
        return value

    def subtree_buttons(node):
        key = node.id
        if key in button_cache:
            return button_cache[key]
        present = []
        for child in walk(node):
            button = parsed_jsx(child)
            if button and 'onClick' in button[1] and 'children' in button[1] and (button[0] == 'button' or any(key in button[1] for key in ('disabled', 'title', 'aria-label', 'data-testid', 'variant'))):
                present.append((child, button[1]))
                if len(present) > 1:
                    break
        button_cache[key] = present
        return present

    for item in candidates:
        identity = (item.source, item.expanded)
        pos = item.position[1]
        result = None
        node = root.descendant_for_byte_range(pos, pos + 1)
        while node is not None:
            if node.end_byte - node.start_byte > 2500:
                break
            parsed = parsed_jsx(node)
            if parsed:
                present = subtree_buttons(node)
                if len(present) == 1:
                    button, fields = present[0]
                    start = bisect_left(positions, button.start_byte)
                    end = bisect_left(positions, button.end_byte)
                    refs = []
                    inside_button = button.start_byte <= pos < button.end_byte
                    if not inside_button:
                        # Only a two-child layout: a text block followed by the action.
                        children = parsed[1].get('children')
                        if children is None or children.type != 'array' or not {'disabled', 'title'} <= fields.keys():
                            node = node.parent
                            continue
                        parts = children.named_children
                        if len(parts) == 3:
                            icon = parts[0]
                            if icon.id not in icon_cache:
                                icon_cache[icon.id] = [x for x in (parsed_jsx(n) for n in walk(icon)) if x]
                            icon_jsx = icon_cache[icon.id]
                            # A portrait is identifiable by its explicit thumbnail and speaker properties.
                            if (not any({'speakerId', 'thumbnail'} <= x[1].keys() for x in icon_jsx)
                                    or any(any(k.startswith('on') for k in x[1]) for x in icon_jsx)
                                    or any(x[1].get('children') is not None and x[1]['children'].type in ('string', 'template_string', 'array') for x in icon_jsx)):
                                node = node.parent
                                continue
                            parts = parts[1:]
                        if (len(parts) != 2 or parts[1] != button
                                or not (parts[0].start_byte <= pos < parts[0].end_byte)):
                            node = node.parent
                            continue
                        if parts[0].id not in paragraph_cache:
                            paragraphs = []
                            for candidate in walk(parts[0]):
                                candidate_jsx = parsed_jsx(candidate)
                                if candidate_jsx and candidate_jsx[0] in ('p', 'label'):
                                    paragraphs.append(candidate)
                            paragraph_cache[parts[0].id] = paragraphs
                        paragraphs = paragraph_cache[parts[0].id]
                        if not paragraphs or not paragraphs[-1].start_byte <= pos < paragraphs[-1].end_byte:
                            node = node.parent
                            continue
                    for other in candidates[start:end]:
                        if other.source == item.source or not other.key.endswith(('/children', '/aria-label', '/title')):
                            continue
                        field = other.key.rsplit('/', 1)[-1]
                        value = fields.get(field)
                        if not inside_button and field == 'children' and value is not None and value.type == 'ternary_expression' and not other.expanded:
                            continue
                        if inside_button and (value is None or value.type != 'string'):
                            continue
                        if field == 'title' and (value is None or value.type != 'string'):
                            continue
                        if other.source not in refs:
                            refs.append(other.source)
                    if refs:
                        role = ('Action button; related text identifies the same control.' if button.start_byte <= pos < button.end_byte
                                else 'Description in a panel with one action button.')
                        result = (role, tuple(refs[:3]))
                        break
            node = node.parent
        if result is None and item.expanded and re.search(r'\{\d+\}d\s*\(', item.source):
            ancestor = root.descendant_for_byte_range(pos, pos + 1)
            while ancestor is not None and ancestor.end_byte - ancestor.start_byte <= 1000:
                if ancestor.type == 'ternary_expression':
                    raw = data[ancestor.start_byte:ancestor.end_byte]
                    if (re.search(rb'\b[A-Za-z_$][\w$]*\s*<\s*0\s*\?', raw)
                            and re.search(rb'\b(?:expired|missed|overdue)\b', raw, re.I)
                            and re.search(rb'\$\{[^}]+\}d\s*\(', raw)):
                        result = ('Countdown showing days remaining and a date.', ())
                        break
                ancestor = ancestor.parent
        sites.setdefault(identity, set()).add(result)


def describe(entry, candidate, evidence):
    if entry.get('context_kind') == 'shared':
        return None, ()
    found = evidence.get(_KEY, {}).get((candidate.source, candidate.expanded), set())
    if len(found) == 1 and None not in found:
        return next(iter(found))
    return None, ()
