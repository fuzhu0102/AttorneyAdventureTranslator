"""Player-facing data fields verified at their rendering sites."""

_FIELDS = {
    'CaseWorkspaceView': frozenset({'why', 'says', 'academicDesc'}),
    'ExhibitArtView': frozenset({'standard'}),
    'VersusApp': frozenset({'intent', 'ruling'}),
    'Main game': frozenset({'means', 'advisory'}),
}


def candidates(screen, root, data, walk, name, literal):
    """Yield only literal field values; leave object keys and game data intact."""
    fields = _FIELDS.get(screen, ())
    for node in walk(root):
        if node.type == 'object':
            pairs = [p for p in node.named_children if p.type == 'pair']
            by_key = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value') for p in pairs}
            keys = set(by_key)
            glossary = ({'term', 'definition', 'category'} <= keys and node.parent is not None
                        and node.parent.type == 'array')
            court = screen == 'Main game' and {'id', 'name', 'courtroom', 'tier', 'personality'} <= keys
            contact = (screen == 'PracticeDashboard' and keys == {'judge', 'defendant'} and
                       all(v is not None and v.type == 'string' for v in by_key.values()) and
                       b'RPC 3.5(b)' in data[node.start_byte:node.end_byte] and b'RPC 4.2' in data[node.start_byte:node.end_byte])
            specialties = {'forensic_pathology', 'ballistics', 'dna_analysis', 'digital_forensics',
                           'forensic_psychology', 'accident_reconstruction', 'handwriting_analysis'}
            expert_map = screen == 'Main game' and keys == specialties
            for key in (['term'] if glossary else ['courtroom'] if court else ['judge', 'defendant'] if contact else sorted(specialties) if expert_map else []):
                value = by_key[key]
                if value is not None and value.type == 'string' and literal(value, data) is not None:
                    yield key, value
        if node.type == 'arrow_function' and screen == 'Main game':
            content = data[node.start_byte:node.end_byte]
            if all(marker in content for marker in (b'Superior Court, ', b'District Court, ', b'Municipal Court, ', b'.courtroom')):
                for child in walk(node):
                    if child.type != 'template_string':
                        continue
                    value = literal(child, data)
                    if value and value[0] in {'Superior Court, {0}', 'District Court, {0}', 'Municipal Court, {0}'}:
                        yield 'court title', child
        if node.type != 'pair' or node.parent is None or node.parent.type != 'object':
            continue
        key = name(node.child_by_field_name('key'), data)
        if key not in fields:
            continue
        value = node.child_by_field_name('value')
        if value is None or value.type not in {'string', 'template_string'}:
            continue
        found = literal(value, data)
        if found is not None and len(found[0].strip()) >= 20:
            yield key, value
    # Preserve pre-existing candidate IDs before introducing new display fields.
    if screen == 'VersusApp':
        yield from _versus_catalog(root, data, walk, name, literal)
    if screen in {'VersusApp', 'Main game'}:
        yield from _trial_labels(screen, root, data, walk, name, literal)
    yield from _occupation_values(root, data, walk, name, literal)


def generated(screen, root, data, walk, name, literal):
    """Display labels derived by the game's own personality formatter."""
    if screen != 'Main game':
        return
    seen = set()
    for node in walk(root):
        if node.type != 'object':
            continue
        pairs = [p for p in node.named_children if p.type == 'pair']
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value') for p in pairs}
        if {'id', 'category', 'short', 'prompt', 'revealsTraits', 'sdSensitivity'} <= fields.keys():
            category = fields['category']
            found = literal(category, data) if category is not None and category.type == 'string' else None
            if found and found[0] and all(part.isascii() and part.isalpha() for part in found[0].split('_')):
                label = found[0].replace('_', ' ')
                if label not in seen:
                    seen.add(label)
                    yield 'juror question category', label
        if not {'id', 'name', 'courtroom', 'tier', 'personality'} <= fields.keys():
            continue
        value = fields['personality']
        if value is None or value.type != 'string':
            continue
        text = literal(value, data)[0]
        if not text or not all(part.isalpha() and part.isascii() for part in text.split('_')):
            continue
        label = text.replace('_', ' ')
        if label not in seen:
            seen.add(label)
            yield 'judge personality', label


def _versus_catalog(root, data, walk, name, literal):
    """Static case cards and the verified evidence navigation labels."""
    def fields(node):
        if node is None or node.type != 'object':
            return {}
        return {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                for p in node.named_children if p.type == 'pair'}

    cases, helpers = {}, set()
    nodes = list(walk(root))
    for node in nodes:
        if node.type != 'variable_declarator':
            continue
        ident, value = node.child_by_field_name('name'), node.child_by_field_name('value')
        if ident is None or value is None or ident.type != 'identifier':
            continue
        ident_name = name(ident, data)
        obj = fields(value)
        if {'caseId', 'charges', 'severity', 'defendant', 'court', 'arraignment', 'trial'} <= obj.keys():
            cases[ident_name] = obj
        if value.type == 'arrow_function':
            for child in walk(value):
                mapping = fields(child)
                if {'id', 'title', 'severity', 'chargeSummary', 'hook', 'build'} <= mapping.keys():
                    summary = mapping['chargeSummary']
                    raw = data[summary.start_byte:summary.end_byte]
                    if b'.charges.join(' in raw and (b'" + "' in raw or b"' + '" in raw):
                        helpers.add(ident_name)
    used = set()
    for node in nodes:
        if node.type != 'call_expression':
            continue
        function, args = node.child_by_field_name('function'), node.child_by_field_name('arguments')
        if function is None or args is None or name(function, data) not in helpers:
            continue
        args = args.named_children
        if len(args) != 3 or args[0].type != 'identifier':
            continue
        case_name = name(args[0], data)
        if case_name not in cases or any(x.type != 'string' or not literal(x, data) for x in args[1:]):
            continue
        used.add(case_name)
        yield 'case title', args[1]
        yield 'case summary', args[2]
    for case_name in used:
        obj = cases[case_name]
        court, charges = obj['court'], obj['charges']
        if court is not None and court.type == 'string' and literal(court, data):
            yield 'case court', court
        if charges is not None and charges.type == 'array':
            for charge in charges.named_children:
                if charge.type == 'string' and literal(charge, data):
                    yield 'case charge', charge


def _trial_labels(screen, root, data, walk, name, literal):
    for node in walk(root):
        if screen == 'Main game' and node.type == 'object':
            pairs = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                     for p in node.named_children if p.type == 'pair'}
            if {'id', 'category', 'short', 'prompt', 'revealsTraits', 'sdSensitivity'} <= pairs.keys():
                value = pairs['short']
                if value is not None and value.type == 'string' and literal(value, data):
                    yield 'juror question', value
        if screen == 'Main game' and node.type == 'array':
            values = [literal(child, data)[0] for child in node.named_children
                      if child.type == 'string' and literal(child, data)]
            if len(values) == len(node.named_children) and {'Teacher', 'Accountant', 'Software Engineer', 'Plumber'} <= set(values):
                for child in node.named_children:
                    yield 'juror occupation', child
        if screen == 'VersusApp' and node.type == 'object':
            pairs = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                     for p in node.named_children if p.type == 'pair'}
            if {'FOUNDATION', 'RELEVANCE', 'HEARSAY_801', 'SPECULATION_701', 'CHARACTER_404'} <= pairs.keys():
                for value in pairs.values():
                    if value is not None and value.type == 'array':
                        for child in value.named_children:
                            if child.type == 'string' and literal(child, data):
                                yield 'trial question', child
        if screen == 'VersusApp' and node.type == 'string':
            found = literal(node, data)
            if found and found[0].startswith(('Sustained. ', 'Overruled. ')):
                yield 'objection ruling', node


def _occupation_values(root, data, walk, name, literal):
    """Static occupation pools selected by a generated juror's random index."""
    nodes = list(walk(root))
    declarations = {}
    for node in nodes:
        if node.type != 'variable_declarator':
            continue
        ident, value = node.child_by_field_name('name'), node.child_by_field_name('value')
        if ident is not None and ident.type == 'identifier' and value is not None:
            declarations.setdefault(name(ident, data), []).append(value)
    used = set()
    for node in nodes:
        if node.type != 'object':
            continue
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                  for p in node.named_children if p.type == 'pair'}
        if not {'age', 'occupation', 'traits', 'visibleTraits', 'questionsAsked', 'status'} <= fields.keys():
            continue
        value = fields['occupation']
        if value is None or value.type != 'subscript_expression':
            continue
        obj, index = value.child_by_field_name('object'), value.child_by_field_name('index')
        if obj is None or obj.type != 'identifier' or index is None:
            continue
        ident = name(obj, data)
        raw = data[index.start_byte:index.end_byte]
        if b'Math.floor(' not in raw or (ident + '.length').encode('utf8') not in raw:
            continue
        arrays = declarations.get(ident, [])
        if len(arrays) != 1 or arrays[0].type != 'array' or ident in used:
            continue
        children = arrays[0].named_children
        if not children or not all(child.type == 'string' and literal(child, data) for child in children):
            continue
        used.add(ident)
        for child in children:
            yield 'juror occupation', child
