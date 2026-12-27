"""Conservative bilingual search augmentation for known renderer search sites."""
from __future__ import annotations

import json
import re
from functools import lru_cache

from tree_sitter import Language, Parser
import tree_sitter_javascript


@lru_cache(maxsize=1)
def _language():
    return Language(tree_sitter_javascript.language())


def _parser():
    return Parser(_language())


def _walk(node):
    todo = [node]
    while todo:
        current = todo.pop()
        yield current
        todo.extend(reversed(current.named_children))


def _raw(data, node):
    return data[node.start_byte:node.end_byte]


def _string_value(data, node):
    if node is None or node.type != 'string':
        return None
    raw = _raw(data, node)
    if len(raw) < 2 or raw[:1] not in (b'"', b"'") or raw[-1:] != raw[:1]:
        return None
    if b'\\' in raw[1:-1]:
        return None
    return raw[1:-1]


def _lower_member(data, node):
    """Return (owner identifier node, field bytes) for owner.field.toLowerCase()."""
    if node is None or node.type != 'call_expression':
        return None
    function = node.child_by_field_name('function')
    args = node.child_by_field_name('arguments')
    if function is None or function.type != 'member_expression' or args is None:
        return None
    if len(args.named_children) != 0:
        return None
    prop = function.child_by_field_name('property')
    if prop is None or _raw(data, prop) != b'toLowerCase':
        return None
    member = function.child_by_field_name('object')
    if member is None or member.type != 'member_expression':
        return None
    owner = member.child_by_field_name('object')
    field = member.child_by_field_name('property')
    if owner is None or owner.type != 'identifier' or field is None:
        return None
    return owner, _raw(data, field)


def _includes_call(data, node):
    if node is None or node.type != 'call_expression':
        return None
    function = node.child_by_field_name('function')
    args = node.child_by_field_name('arguments')
    if function is None or function.type != 'member_expression' or args is None:
        return None
    prop = function.child_by_field_name('property')
    if prop is None or _raw(data, prop) != b'includes':
        return None
    lowered = _lower_member(data, function.child_by_field_name('object'))
    if lowered is None or len(args.named_children) != 1:
        return None
    return lowered[0], lowered[1], args.named_children[0]


def _or_operands(data, node):
    if node is not None and node.type == 'binary_expression':
        operator = node.child_by_field_name('operator')
        if operator is not None and _raw(data, operator) == b'||':
            return _or_operands(data, node.child_by_field_name('left')) + \
                _or_operands(data, node.child_by_field_name('right'))
    return [node]


def _filter_site(root, data, first_prop, second_prop):
    found = []
    for node in _walk(root):
        if node.type != 'binary_expression':
            continue
        operator = node.child_by_field_name('operator')
        if operator is None or _raw(data, operator) != b'||':
            continue
        parent = node.parent
        if parent is not None and parent.type == 'binary_expression':
            parent_op = parent.child_by_field_name('operator')
            if parent_op is not None and _raw(data, parent_op) == b'||':
                continue
        operands = _or_operands(data, node)
        for index in range(len(operands) - 1):
            left_node, right_node = operands[index], operands[index + 1]
            left = _includes_call(data, left_node)
            right = _includes_call(data, right_node)
            if left is None or right is None:
                continue
            left_obj, left_prop, left_arg = left
            right_obj, right_prop, right_arg = right
            if left_prop != first_prop or right_prop != second_prop:
                continue
            if _raw(data, left_obj) != _raw(data, right_obj):
                continue
            if _raw(data, left_arg) != _raw(data, right_arg):
                continue
            if data[left_node.end_byte:right_node.start_byte].strip() != b'||':
                continue
            found.append((left_node, right_node, left_obj, left_arg))
    return found[0] if len(found) == 1 else None


def _number(data, node, value):
    return node is not None and node.type == 'number' and _raw(data, node) == value


def _method_call(data, node, method, obj_name, arg_name):
    if node is None or node.type != 'call_expression':
        return None
    function = node.child_by_field_name('function')
    args = node.child_by_field_name('arguments')
    if function is None or function.type != 'member_expression' or args is None:
        return None
    prop = function.child_by_field_name('property')
    obj = function.child_by_field_name('object')
    if prop is None or _raw(data, prop) != method:
        return None
    if obj is None or obj.type != 'identifier' or _raw(data, obj) != obj_name:
        return None
    if len(args.named_children) != 1:
        return None
    arg = args.named_children[0]
    if arg.type != 'identifier' or _raw(data, arg) != arg_name:
        return None
    return True


def _definition_includes(data, node, arg_name):
    if node is None or node.type != 'call_expression':
        return None
    function = node.child_by_field_name('function')
    args = node.child_by_field_name('arguments')
    if function is None or function.type != 'member_expression' or args is None:
        return None
    prop = function.child_by_field_name('property')
    if prop is None or _raw(data, prop) != b'includes':
        return None
    if len(args.named_children) != 1:
        return None
    arg = args.named_children[0]
    if arg.type != 'identifier' or _raw(data, arg) != arg_name:
        return None
    lowered = function.child_by_field_name('object')
    if lowered is None or lowered.type != 'call_expression':
        return None
    lfunc = lowered.child_by_field_name('function')
    largs = lowered.child_by_field_name('arguments')
    if lfunc is None or lfunc.type != 'member_expression' or largs is None or largs.named_children:
        return None
    lprop = lfunc.child_by_field_name('property')
    if lprop is None or _raw(data, lprop) != b'toLowerCase':
        return None
    member = lfunc.child_by_field_name('object')
    if member is None or member.type != 'member_expression':
        return None
    mprop = member.child_by_field_name('property')
    if mprop is None or _raw(data, mprop) != b'definition':
        return None
    owner = member.child_by_field_name('object')
    if owner is None or owner.type != 'identifier':
        return None
    return owner


def _match_rank(data, node):
    if node is None or node.type != 'ternary_expression':
        return None
    condition = node.child_by_field_name('condition')
    consequence = node.child_by_field_name('consequence')
    alternative = node.child_by_field_name('alternative')
    if condition is None or condition.type != 'binary_expression' or not _number(data, consequence, b'0'):
        return None
    operator = condition.child_by_field_name('operator')
    if operator is None or _raw(data, operator) != b'===':
        return None
    left = condition.child_by_field_name('left')
    right = condition.child_by_field_name('right')
    if left is None or left.type != 'identifier' or right is None or right.type != 'identifier':
        return None
    term = _raw(data, left)
    query = _raw(data, right)
    second = alternative
    if second is None or second.type != 'ternary_expression':
        return None
    if not _method_call(data, second.child_by_field_name('condition'), b'startsWith', term, query):
        return None
    if not _number(data, second.child_by_field_name('consequence'), b'1'):
        return None
    third = second.child_by_field_name('alternative')
    if third is None or third.type != 'ternary_expression':
        return None
    if not _method_call(data, third.child_by_field_name('condition'), b'includes', term, query):
        return None
    if not _number(data, third.child_by_field_name('consequence'), b'2'):
        return None
    fourth = third.child_by_field_name('alternative')
    if fourth is None or fourth.type != 'ternary_expression':
        return None
    owner = _definition_includes(data, fourth.child_by_field_name('condition'), query)
    if owner is None:
        return None
    if not _number(data, fourth.child_by_field_name('consequence'), b'3'):
        return None
    if not _number(data, fourth.child_by_field_name('alternative'), b'4'):
        return None
    return term, query, _raw(data, owner)


def _match_rules_template(data, node):
    if node is None or node.type != 'template_string':
        return None
    substitutions = [child for child in node.named_children if child.type == 'template_substitution']
    if len(substitutions) != 5:
        return None
    cursor = node.start_byte + 1
    expressions = []
    for index, sub in enumerate(substitutions):
        expected = b'' if index == 0 else b' '
        if data[cursor:sub.start_byte] != expected or len(sub.named_children) != 1:
            return None
        expressions.append(sub.named_children[0])
        cursor = sub.end_byte
    if data[cursor:node.end_byte - 1] != b'':
        return None
    parent = node.parent
    if parent is None or parent.type != 'member_expression':
        return None
    prop = parent.child_by_field_name('property')
    if prop is None or _raw(data, prop) != b'toLowerCase' or parent.child_by_field_name('object') != node:
        return None

    def member_field(expr, expected):
        if expr is None or expr.type != 'member_expression':
            return None
        owner = expr.child_by_field_name('object')
        prop = expr.child_by_field_name('property')
        if owner is None or owner.type != 'identifier' or prop is None:
            return None
        if _raw(data, prop) != expected:
            return None
        return owner

    expected_fields = (b'citation', b'title', b'washington', b'general', b'inGame')
    owners = []
    for index, expr in enumerate(expressions):
        expected = expected_fields[index]
        if index < 3:
            owner = member_field(expr, expected)
            if owner is None:
                return None
            owners.append(_raw(data, owner))
        else:
            if expr.type != 'binary_expression':
                return None
            operator = expr.child_by_field_name('operator')
            if operator is None or _raw(data, operator) != b'??':
                return None
            owner = member_field(expr.child_by_field_name('left'), expected)
            if owner is None:
                return None
            if _string_value(data, expr.child_by_field_name('right')) != b'':
                return None
            owners.append(_raw(data, owner))
    if len(set(owners)) != 1:
        return None
    return owners[0], [_raw(data, expr) for expr in expressions]


def patch(data: bytes, name: str, facade_name: str) -> bytes:
    """Augment known searches without changing input state, identifiers or stored data.

    Complete, structurally unique search expressions must be present. Unknown
    versions and ambiguous anchors are left unchanged. The transformed script
    must parse.
    """
    base = name.rsplit("/", 1)[-1]
    if not re.fullmatch(r"(?:CaseWorkspaceView|PracticeDashboard|index)-[\w-]+\.js", base):
        return data
    parser = _parser()
    tree = parser.parse(data)
    root = tree.root_node
    if root.has_error:
        return data
    alias = "__attorneySearchLocalize"
    identifiers = set(re.findall(rb"[A-Za-z_$][\w$]*", data))
    while alias.encode() in identifiers:
        alias += "_"
    local = alias.encode()
    edits = []

    if base.startswith("CaseWorkspaceView-"):
        if data.count(b'evidence-catalog-search') != 1:
            return data
        site = _filter_site(root, data, b'title', b'description')
        if site is None:
            return data
        first, second, obj, arg = site
        obj_raw, arg_raw = _raw(data, obj), _raw(data, arg)
        original = data[first.start_byte:second.end_byte]
        replacement = (original + b'||' + local + b'(' + obj_raw + b'.title).toLowerCase().includes(' +
                       arg_raw + b')||' + local + b'(' + obj_raw + b'.description).toLowerCase().includes(' +
                       arg_raw + b')')
        edits.append((first.start_byte, second.end_byte, replacement))
    elif base.startswith("PracticeDashboard-"):
        if data.count(b'contacts-search') != 1:
            return data
        site = _filter_site(root, data, b'name', b'title')
        if site is None:
            return data
        first, second, obj, arg = site
        obj_raw, arg_raw = _raw(data, obj), _raw(data, arg)
        original = data[first.start_byte:second.end_byte]
        replacement = (original + b'||' + local + b'(' + obj_raw + b'.name).toLowerCase().includes(' +
                       arg_raw + b')||' + local + b'(' + obj_raw + b'.title).toLowerCase().includes(' +
                       arg_raw + b')')
        edits.append((first.start_byte, second.end_byte, replacement))
    else:
        if data.count(b'Search legal terms...') == 1:
            matches = []
            for node in _walk(root):
                matched = _match_rank(data, node)
                if matched is not None:
                    matches.append((node, matched))
            if len(matches) != 1:
                return data
            node, (term, query, owner) = matches[0]
            replacement = (
                term + b'===' + query + b'?0:' +
                term + b'.startsWith(' + query + b')?1:' +
                term + b'.includes(' + query + b')?2:' +
                owner + b'.definition.toLowerCase().includes(' + query + b')?3:' +
                local + b'(' + owner + b'.term).toLowerCase()===' + query + b'?0:' +
                local + b'(' + owner + b'.term).toLowerCase().startsWith(' + query + b')?1:' +
                local + b'(' + owner + b'.term).toLowerCase().includes(' + query + b')?2:' +
                local + b'(' + owner + b'.definition).toLowerCase().includes(' + query + b')?3:4')
            edits.append((node.start_byte, node.end_byte, replacement))
        if data.count(b'Search rules, citations, cases') == 1:
            matches = []
            for node in _walk(root):
                matched = _match_rules_template(data, node)
                if matched is not None:
                    matches.append((node, matched))
            if len(matches) != 1:
                return data
            node, (owner, expressions) = matches[0]
            template = _raw(data, node)[:-1]
            extra = b''.join(b' ${' + local + b'(' + expression + b')}' for expression in expressions)
            edits.append((node.start_byte, node.end_byte, template + extra + b'`'))

    if not edits:
        return data
    result = data
    for start, end, replacement in sorted(edits, reverse=True):
        result = result[:start] + replacement + result[end:]
    result = (b'import {searchLocalize as ' + local + b'} from ' +
              json.dumps('./' + facade_name).encode('ascii') + b';\n' + result)
    return data if parser.parse(result).root_node.has_error else result
