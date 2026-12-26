"""Conservative, source-local references for isolated translation entries."""

_BOUNDARIES = {'arrow_function', 'function_expression', 'function_declaration',
               'method_definition', 'ternary_expression', 'switch_case',
               'switch_default', 'if_statement'}


def collect(path, root, data, aliases, groups, walk, name, literal, jsx_parts):
    """Map a proven candidate site to a nearest literal parent label.

    References are hints only and are filtered against final scanned entries.
    This does not walk through expressions into another function or branch.
    """
    result = {}
    sites = []
    for group, items in groups.items():
        if not isinstance(group, tuple) or len(group) < 3 or group[0] != path or group[1] not in ('ui', 'object'):
            continue
        for candidate in items.values():
            position = candidate.position[1]
            if 0 <= position < len(data):
                sites.append((group, candidate.position[0], position, candidate.source))
    for group, anchor, position, source in sites:
        if not (0 <= anchor < len(data)):
            continue
        pair = root.descendant_for_byte_range(anchor, anchor + 1)
        while pair is not None and pair.type != 'pair' and pair.start_byte >= anchor:
            pair = pair.parent
        value = pair.child_by_field_name('value') if pair is not None and pair.type == 'pair' and pair.start_byte == anchor else None
        if value is None or not (value.start_byte <= position < value.end_byte):
            # An identifier followed to its declaration is not a child of this UI site.
            continue
        node = root.descendant_for_byte_range(position, position + 1)
        # Candidate's AST node must still be inside its reported source span.
        if node is None:
            continue
        current = node
        levels = 0
        while current is not None:
            if current is not node and current.type in _BOUNDARIES:
                break
            candidates = []
            if group[1] == 'ui' and current.type == 'call_expression':
                jsx = jsx_parts(current, data, aliases)
                if jsx is None:
                    break
                if jsx[1].type == 'object':
                    levels += 1
                    for pair in jsx[1].named_children:
                        if pair.type != 'pair': continue
                        field, value = name(pair.child_by_field_name('key'), data), pair.child_by_field_name('value')
                        if field not in ('title', 'aria-label', 'label') or value is None:
                            continue
                        val = literal(value, data)
                        if val and not val[1] and 3 <= len(val[0].strip()) <= 120 and val[0] != source:
                            candidates.append(val[0])
                    if levels >= 4 and not candidates:
                        break
            elif group[1] == 'object' and current.type == 'object':
                levels += 1
                # Only this object or its direct enclosing data object.
                for pair in current.named_children:
                    if pair.type != 'pair': continue
                    field, value = name(pair.child_by_field_name('key'), data), pair.child_by_field_name('value')
                    if field not in ('title', 'label', 'heading', 'prompt', 'question', 'stem') or value is None:
                        continue
                    val = literal(value, data)
                    if val and not val[1] and 3 <= len(val[0].strip()) <= 200 and val[0] != source:
                        candidates.append(val[0])
                if levels >= 2 and not candidates:
                    break
            if candidates:
                unique = list(dict.fromkeys(candidates))
                if len(unique) == 1:
                    result[(group, position)] = unique[0]
                break
            current = current.parent
    return result


def kinds_and_shared(entries, selected, groups, hints=None):
    """Classify scope conservatively; shared paths never lend one scene's neighbors."""
    locations = {}
    evidence = {}
    hints = hints or {}
    for group, items in groups.items():
        for item in items:
            pair = (item.source, item.expanded)
            locations.setdefault(pair, set()).add(group)
            evidence.setdefault(pair, []).append((group, item))
    kinds, shared = {}, set()
    accepted = {'ui','object','sequence','case','case sequence'}
    for entry in entries:
        candidate = selected[entry['id']]
        sites = locations.get((candidate.source, candidate.expanded), set())
        paths = {site[0] for site in sites if isinstance(site,tuple) and site and isinstance(site[0],str)}
        observed = evidence.get((candidate.source, candidate.expanded), [])
        by_path = {}
        for group, item in observed:
            if not isinstance(group,tuple) or not group:
                continue
            hint = hints.get((group, item.position[1]))
            if hint:
                by_path.setdefault(group[0], set()).add(hint)
        same_file_conflict = any(len(labels) > 1 for labels in by_path.values())
        role_sets = []
        for group, item in observed:
            field = item.key.rsplit('/',1)[-1]
            role = ('question' if field in {'question','prompt','stem'} else
                    'answer' if field in {'answer','response','feedback','choiceText'} else
                    'definition' if field in {'definition','explanation'} else None)
            if role:
                role_sets.append(role)
        semantic_conflict = len(set(role_sets)) > 1
        if len(paths) > 1 or same_file_conflict or semantic_conflict:
            kinds[entry['id']] = 'shared'
            shared.add(entry['id'])
        elif isinstance(candidate.group,tuple) and len(candidate.group)>1 and candidate.group[1] in accepted:
            kinds[entry['id']] = candidate.group[1]
        elif entry['key'].startswith('case/'):
            kinds[entry['id']] = 'case'
    return kinds, shared
