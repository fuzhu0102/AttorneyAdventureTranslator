"""Read-only inventory of event and notification source coverage.

Usage: python tools/audit_display_sources.py <original app.asar> [--examples]
The tool reports source occurrences, not confirmed untranslated UI. In
particular, raw templates may be covered by their expanded variants. It never
records runtime values or writes logs.
"""
from __future__ import annotations
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import game


def _fields(obj, data):
    return {game._name(pair.child_by_field_name('key'), data): pair.child_by_field_name('value')
            for pair in obj.named_children if pair.type == 'pair' and pair.child_by_field_name('key') is not None}


def _helpers(nodes, data):
    """Find local helper definitions that directly push a parameter into the log."""
    found = set()
    for node in nodes:
        if node.type != 'call_expression':
            continue
        function = node.child_by_field_name('function')
        if function is None or not game._raw(function, data).endswith(b'.dayAdvanceLog.push'):
            continue
        arguments = node.child_by_field_name('arguments')
        if arguments is None or len(arguments.named_children) != 1 or arguments.named_children[0].type != 'identifier':
            continue
        parent = node
        while parent is not None and parent.type not in ('arrow_function', 'function_declaration', 'function_expression'):
            parent = parent.parent
        if parent is None or parent.parent is None or parent.parent.type != 'variable_declarator':
            continue
        ident = parent.parent.child_by_field_name('name')
        params = parent.child_by_field_name('parameters')
        if ident is not None and ident.type == 'identifier' and params is not None:
            names = [game._name(x, data) for x in params.named_children if x.type == 'identifier']
            argument = game._name(arguments.named_children[0], data)
            if argument in names:
                found.add((game._name(ident, data), names.index(argument)))
    return found


def audit_chunk(path, data, known, *, details=False):
    """Return per-site records; values are source literals only, never runtime data."""
    root = game._parse(data, path).root_node
    nodes = list(game._walk(root))
    helpers = _helpers(nodes, data)
    functions = defaultdict(list)
    for node in nodes:
        if node.type == 'function_declaration':
            ident = node.child_by_field_name('name')
            if ident is not None:
                functions[game._name(ident, data)].append(node)
        elif node.type == 'variable_declarator':
            ident, value = node.child_by_field_name('name'), node.child_by_field_name('value')
            if ident is not None and ident.type == 'identifier' and value is not None and value.type == 'arrow_function':
                functions[game._name(ident, data)].append(value)
    bindings = defaultdict(list)
    for node in nodes:
        if node.type == 'variable_declarator':
            ident, value = node.child_by_field_name('name'), node.child_by_field_name('value')
            if ident is not None and ident.type == 'identifier' and value is not None:
                bindings[(game._scope(node).id, game._name(ident, data))].append(value)
        elif node.type == 'function_declaration':
            ident = node.child_by_field_name('name')
            if ident is not None:
                bindings[(game._scope(node.parent).id, game._name(ident, data))].append(node)

    def resolve(identifier):
        ident = game._name(identifier, data)
        current = game._scope(identifier)
        while current is not None:
            matches = bindings.get((current.id, ident), [])
            if matches:
                return matches[0] if len(matches) == 1 else None
            params = current.child_by_field_name('parameters') or current.child_by_field_name('parameter')
            if params is not None and any(x.type == 'identifier' and game._name(x, data) == ident for x in game._walk(params)):
                return None
            current = game._scope(current.parent) if current.parent is not None else None
        return None

    def provenance(value, structure, field):
        bindings_found = []
        seen = set()
        for child in game._walk(value):
            if child.type != 'identifier':
                continue
            ident = game._name(child, data)
            if ident in seen:
                continue
            seen.add(ident)
            target = resolve(child)
            if target is not None:
                bindings_found.append({'name': ident, 'offset': target.start_byte,
                                       'type': target.type, 'source': game._raw(target, data).decode('utf8')})
        raw = game._raw(value, data).decode('utf8')
        if re.search(r'\.(?:payload|clientName|description|notes|name|message)\b', raw):
            classification = 'external_or_state_possible'
        elif any(x['type'] in ('string', 'template_string', 'ternary_expression') for x in bindings_found):
            classification = 'local_static_or_finite_candidate'
        else:
            classification = 'not_proven'
        shape = 'unknown_expression'
        if value.type == 'unary_expression' and re.fullmatch(r'void\s+0', raw):
            shape = 'non_text_absent'
        elif value.type == 'object':
            keys = set(_fields(value, data))
            if keys and keys <= {'rule', 'gap'}:
                shape = 'non_text_layout_marker'
            elif field == 'lines':
                shape = 'receipt_or_document_line_container'
        elif value.type == 'call_expression':
            parent = value.parent
            obj = parent.parent if parent is not None and parent.type == 'pair' else None
            args = obj.parent if obj is not None and obj.type == 'object' else None
            outer = args.parent if args is not None and args.type == 'arguments' else None
            if outer is not None and outer.type == 'call_expression':
                peers = _fields(obj, data)
                call_fields = sum(v is not None and v.type == 'call_expression' for v in peers.values())
                if call_fields >= 3 and len(peers) >= 4:
                    shape = 'non_text_schema_definition'
                else:
                    shape = 'call_or_wrapper_unresolved'
            else:
                shape = 'call_or_wrapper_unresolved'
        elif value.type == 'identifier':
            shape = 'variable_or_parameter'
        elif value.type == 'binary_expression':
            operator = value.child_by_field_name('operator')
            op = game._raw(operator, data) if operator is not None else b''
            shape = 'logical_fallback' if op in (b'||', b'??') else 'expression_or_concatenation'
        elif value.type == 'member_expression':
            shape = 'state_or_property_read'
        elif value.type == 'subscript_expression':
            shape = 'computed_lookup'
        if structure == 'direct dayAdvanceLog.push':
            write_status = 'direct_log_write'
        elif structure == 'log helper call (lexically verified)':
            write_status = 'verified_log_helper_call'
        elif structure.startswith('same-name helper'):
            write_status = 'same_name_unproven'
        else:
            write_status = 'display_unproven'
        return {'offset': value.start_byte, 'end': value.end_byte, 'expression': raw,
                'origin_class': classification, 'shape': shape, 'write_status': write_status,
                'bindings': bindings_found}

    proven = {}
    records = []
    def emit(record, value):
        records.append(record + ((provenance(value, record[1], record[2]) if record[3].startswith('indirect_') else None),) if details else record)
    for node in nodes:
        if node.type != 'call_expression':
            continue
        function, arguments = node.child_by_field_name('function'), node.child_by_field_name('arguments')
        if function is None or arguments is None:
            continue
        raw = game._raw(function, data)
        args = arguments.named_children
        if raw.endswith(b'.dayAdvanceLog.push'):
            indexes, kind = [0], 'direct dayAdvanceLog.push'
        elif function.type == 'identifier':
            indexes = [index for ident, index in helpers if ident == game._name(function, data)]
            if not indexes:
                continue
            target = resolve(function)
            verified = target is not None and any(
                c.type == 'call_expression' and c.child_by_field_name('function') is not None
                and game._raw(c.child_by_field_name('function'), data).endswith(b'.dayAdvanceLog.push')
                for c in game._walk(target))
            kind = 'log helper call (lexically verified)' if verified else 'same-name helper (unproven or shadowed)'
        else:
            continue
        for index in indexes:
            if index >= len(args):
                continue
            arg = args[index]
            if arg.type == 'object':
                proven[arg.id] = kind
            else:
                emit((path, kind, 'message', 'indirect_unresolved', 'unresolved', None), arg)
    for obj in nodes:
        if obj.type != 'object':
            continue
        fields = _fields(obj, data)
        event_description = {'caseId', 'event', 'description'} <= fields.keys()
        lines_container = 'lines' in fields
        if not ({'title', 'message'} & fields.keys()) and not event_description and not lines_container:
            continue
        structure = proven.get(obj.id)
        if structure is None:
            if event_description:
                structure = 'case event description object (display unproven)'
            elif lines_container:
                structure = 'lines container (display unproven)'
            elif 'type' in fields:
                is_toast_shape = {'title', 'message', 'type'} <= fields.keys() and obj.parent is not None and obj.parent.type == 'arguments' and obj.parent.parent is not None and obj.parent.parent.type == 'call_expression'
                structure = 'toast-shaped call (display unproven)' if is_toast_shape else 'type + message/title object (display unproven)'
            else:
                continue
        target_fields = ('message', 'title', 'description', 'lines') if event_description or lines_container else ('message', 'title')
        for field in target_fields:
            node = fields.get(field)
            if node is None:
                continue
            stack = [node]
            while stack:
                value = stack.pop()
                literal = game._literal(value, data)
                if literal is not None:
                    source, tokens = literal
                    if not game._natural(source, visible=True) or len(source.strip()) < 4:
                        continue
                    kind = 'template' if tokens else 'constant'
                    status = 'exact_source' if source in known else 'no_exact_source'
                    emit((path, structure, field, kind, status, source), value)
                elif field == 'description' and event_description and value.type == 'call_expression':
                    fn = value.child_by_field_name('function')
                    matches = functions.get(game._name(fn, data), []) if fn is not None and fn.type == 'identifier' else []
                    emit((path, structure, field, 'indirect_unresolved', value.type, None), value)
                    if len(matches) == 1:
                        for candidate in game._walk(matches[0]):
                            if candidate.type == 'return_statement' and len(candidate.named_children) == 1:
                                returned = game._literal(candidate.named_children[0], data)
                                if returned is not None and game._natural(returned[0], visible=True):
                                    source, tokens = returned
                                    emit((path, 'description helper return (binding unproven)', field,
                                                    'template' if tokens else 'constant',
                                                    'exact_source' if source in known else 'no_exact_source', source), candidate.named_children[0])
                elif field == 'lines' and value.type == 'array':
                    stack.extend(value.named_children)
                elif field == 'lines' and value.type == 'call_expression' and game._name(value.child_by_field_name('function'), data).endswith('.map'):
                    arguments = value.child_by_field_name('arguments')
                    callbacks = [x for x in arguments.named_children if x.type == 'arrow_function'] if arguments else []
                    if len(callbacks) == 1 and callbacks[0].child_by_field_name('body') is not None and callbacks[0].child_by_field_name('body').type != 'statement_block':
                        stack.append(callbacks[0].child_by_field_name('body'))
                    else:
                        emit((path, structure, field, 'indirect_unresolved', value.type, None), value)
                elif value.type == 'ternary_expression':
                    for branch in ('consequence', 'alternative'):
                        child = value.child_by_field_name(branch)
                        if child is not None:
                            stack.append(child)
                else:
                    raw = game._raw(value, data)
                    kind = 'indirect_external_or_state' if re.search(rb'\.(?:payload|clientName|description|notes|name|message)\b', raw) else 'indirect_unresolved'
                    emit((path, structure, field, kind, value.type, None), value)
    return records


def run(archive, examples=False, indirect=False):
    archive = game._archive_path(archive)
    scan = game.scan(str(archive))
    known = {entry['source'] for entry in scan.entries}
    asar = game._Archive(archive)
    totals, groups, missing = Counter(), Counter(), defaultdict(set)
    chunks = 0
    indirect_rows = []
    with archive.open('rb') as source:
        for path in sorted(asar.files):
            if not path.startswith('release/build/assets/') or not path.endswith('.js') or game._VENDOR.match(path.rsplit('/', 1)[-1]):
                continue
            try:
                records = audit_chunk(path, asar.read(source, path), known, details=indirect)
            except ValueError:
                totals['parse_error'] += 1
                continue
            chunks += 1
            for record in records:
                name, structure, field, kind, status, sample = record[:6]
                if indirect and kind in ('indirect_unresolved', 'indirect_external_or_state'):
                    detail = record[6]
                    indirect_rows.append({'chunk': name, 'structure': structure, 'field': field,
                                          'category': kind, 'ast_type': status, **detail})
                totals[(kind, status)] += 1
                groups[(name.rsplit('/', 1)[-1], structure, field, kind, status)] += 1
                if examples and sample is not None and status == 'no_exact_source':
                    missing[(name.rsplit('/', 1)[-1], structure, field, kind)].add(sample)
    print(f'Chunks: {chunks}; scanned entries: {len(scan.entries)}')
    print('Counts (source occurrences):')
    for key, count in sorted(totals.items(), key=lambda item: str(item[0])):
        print(f'  {key}: {count}')
    print('By chunk / structure / field / class / status:')
    for key, count in sorted(groups.items()):
        print('  ' + ' | '.join(key) + f': {count}')
    if examples:
        print('Static source examples without exact source match:')
        for key, values in sorted(missing.items()):
            print('  ' + ' | '.join(key))
            for value in sorted(values)[:5]:
                print('    ' + repr(value))
    if indirect:
        print(f'Indirect source sites: {len(indirect_rows)} (all; includes external/state)')
        for row in sorted(indirect_rows, key=lambda x: (x['chunk'], x['offset'], x['field'], x['structure'])):
            print(json.dumps(row, ensure_ascii=False, sort_keys=True))
    print('Unproven, external/state and unresolved are not confirmed untranslated text. Raw template misses can have expanded matches.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', help='Original app.asar or its installation directory')
    parser.add_argument('--examples', action='store_true', help='Print bounded examples from static source literals')
    parser.add_argument('--indirect', action='store_true', help='Print every indirect source site with lexical bindings; no runtime data')
    args = parser.parse_args()
    run(args.archive, args.examples, args.indirect)


if __name__ == '__main__':
    main()
