"""Labels of case-timeline event types verified against their render map."""
import re

KEY = 'renderer/CaseWorkspaceView/timeline event title'
_TABLE = re.compile(rb'(?P<table>[\w$]+)=\{(?P<entries>[^{}]{1,5000}planner_blocked:["\']OTHER["\'][^{}]*)\},(?P<excluded>[\w$]+)=new Set\(\[(?P<skip>[^\]]*)\]\)')
_PAIR = re.compile(rb'(?:^|,)([a-z][a-z0-9_]*):["\']([A-Z_]+)["\'](?=,|$)')


def _message_fragments(node, data, literal, depth=0):
    """Keep only static material. A concatenation can contribute its prefix."""
    if node is None or depth > 3:
        return
    if node.type == 'ternary_expression':
        for field in ('consequence', 'alternative'):
            yield from _message_fragments(node.child_by_field_name(field), data, literal, depth+1)
    elif node.type == 'binary_expression':
        op = node.child_by_field_name('operator')
        if op is not None and op.type == '+':
            yield from _message_fragments(node.child_by_field_name('left'), data, literal, depth+1)
    elif node.type in ('string', 'template_string'):
        value = literal(node, data)
        if value:
            yield value[0]


def _logged_events(data, root=None, examples=None):
    # Only the game's dayAdvanceLog writer feeds this timeline. Identify it by
    # its complete bounded body before inspecting calls carrying a caseId.
    writers = list(re.finditer(rb'const ([\w$]+)=\(([^,()]+),([^,()]+)\)=>\{\2\.dayAdvanceLog\|\|\(\2\.dayAdvanceLog=\[\]\),\2\.dayAdvanceLog\.push\(\3\),\2\.dayAdvanceLog\.length>300&&\2\.dayAdvanceLog\.splice\(0,\2\.dayAdvanceLog\.length-300\)\}', data))
    if len(writers) != 1:
        return set()
    import game
    if root is None:
        root = game._parse(data, 'timeline-log.js').root_node
    writer = writers[0]
    name = writer.group(1)
    binding = root.named_descendant_for_byte_range(writer.start(1), writer.end(1))
    declaration = binding.parent if binding else None
    if (binding is None or binding.type != 'identifier' or binding.start_byte != writer.start(1)
            or declaration is None or declaration.type != 'variable_declarator'
            or declaration.child_by_field_name('name') != binding
            or declaration.child_by_field_name('value').type != 'arrow_function'):
        return set()
    result = set()
    # Find only syntactic candidates for this writer, then ask the existing
    # tree for their enclosing calls; avoid a second full-tree traversal.
    for match in re.finditer(rb'(?<![\w$.])' + re.escape(name) + rb'\s*\(', data):
        node = root.named_descendant_for_byte_range(match.start(), match.start() + len(name))
        if node is None or node.type != 'identifier' or node.start_byte != match.start():
            continue
        call = node.parent
        if call is None or call.type != 'call_expression' or call.child_by_field_name('function') != node:
            continue
        args = call.child_by_field_name('arguments')
        parts = args.named_children if args else []
        if len(parts) != 2 or parts[0].type != 'identifier' or parts[1].type != 'object':
            continue
        pairs = [p for p in parts[1].named_children if p.type == 'pair']
        fields = {game._name(p.child_by_field_name('key'), data): p.child_by_field_name('value') for p in pairs}
        if len(fields) != len(pairs):
            continue
        if not {'id', 'date', 'type', 'message', 'caseId'} <= fields.keys():
            continue
        value = fields['type']
        # Only literal values or literal branches of a conditional can become
        # headings; never turn arbitrary expressions into translations.
        values = [value] if value.type == 'string' else ([value.child_by_field_name('consequence'), value.child_by_field_name('alternative')] if value.type == 'ternary_expression' else [])
        for index, v in enumerate(values):
            lit = game._literal(v, data) if v is not None and v.type == 'string' else None
            if lit and not lit[1] and re.fullmatch(r'[a-z]+(?:_[a-z]+)*', lit[0]) and lit[0] not in {'calendar_event_scheduled', 'offer_generated'}:
                title = ' '.join(part.capitalize() for part in lit[0].split('_'))
                result.add(title)
                if examples is not None:
                    message = fields['message']
                    if value.type == 'ternary_expression':
                        # Branches correspond only for the same simple flag.
                        flag = value.child_by_field_name('condition')
                        other = message.child_by_field_name('condition')
                        if (message.type != 'ternary_expression' or other is None or flag is None
                                or flag.type != 'identifier' or other.type != 'identifier'
                                or data[flag.start_byte:flag.end_byte] != data[other.start_byte:other.end_byte]):
                            continue
                        message = message.child_by_field_name(('consequence', 'alternative')[index])
                    for fragment in _message_fragments(message, data, game._literal):
                        text = re.sub(r'\{\d+\}', '…', fragment)
                        text = ' '.join(text.split())
                        if len(text) > 160:
                            text = text[:161].rsplit(' ', 1)[0].rstrip() if ' ' in text[:161] else ''
                        if len(re.sub(r'[^A-Za-z]', '', text)) >= 12 and re.search(r'[A-Za-z]{3}', text):
                            bucket = examples.setdefault(title, [])
                            if text not in bucket and len(bucket) < 2:
                                bucket.append(text)
    return result


def collect(screen, data, root=None, examples=None):
    if screen == 'Main game':
        events = _logged_events(data, root, examples)
        planner = {v[8:] for v in events if v.startswith('Planner ')}
        return planner, {v for v in events if not v.startswith('Planner ')}
    if screen != 'CaseWorkspaceView':
        return set(), set()
    matches = list(_TABLE.finditer(data))
    if len(matches) != 1:
        return set(), set()
    m = matches[0]
    tail = data[m.end():m.end()+2500]
    table, excluded = re.escape(m.group('table')), re.escape(m.group('excluded'))
    if not (re.search(excluded+rb'\.has\([\w$]+\.type\)',tail) and
            re.search(rb'type:'+table+rb'\[[\w$]+\.type\]',tail) and
            b'.startsWith("planner_")' in tail and b'.slice(8)' in tail and
            b'.replace(/_/g," ")' in tail and b'.toUpperCase()' in tail and b'Planner: ' in tail and b'title:' in tail):
        return set(), set()
    pairs = _PAIR.findall(m.group('entries'))
    if not pairs or len(pairs) != len(m.group('entries').split(b',')):
        return set(), set()
    skips = set(re.findall(rb'["\']([a-z][a-z0-9_]*)["\']',m.group('skip')))
    planner, events = set(), set()
    for raw, _ in pairs:
        if raw in skips:
            continue
        value = raw.decode('ascii')
        target = planner if value.startswith('planner_') else events
        if value.startswith('planner_'):
            value = value[8:]
        target.add(' '.join(part[:1].upper()+part[1:] for part in value.split('_')))
    return planner, events
