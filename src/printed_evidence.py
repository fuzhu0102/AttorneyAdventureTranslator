"""Scoped display-only localization for printed receipt and breath-ticket labels."""
import re
from functools import lru_cache

from tree_sitter import Language, Parser
import tree_sitter_javascript

KEY = 'renderer/ExhibitArtView/printed label'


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


def _number(data, node, value):
    return node is not None and node.type == 'number' and _raw(data, node) == value


def _string_value(data, node):
    if node is None or node.type != 'string':
        return None
    raw = _raw(data, node)
    if len(raw) < 2 or raw[:1] not in (b'"', b"'") or raw[-1:] != raw[:1]:
        return None
    if b'\\' in raw[1:-1]:
        return None
    return raw[1:-1]


def _arrow_param_nodes(arrow, data):
    params = arrow.child_by_field_name('parameters') or arrow.child_by_field_name('parameter')
    if params is None:
        return None
    if params.type == 'formal_parameters':
        return list(params.named_children)
    return [params]


def _member(data, node, owner, prop):
    if node is None or node.type != 'member_expression':
        return False
    obj = node.child_by_field_name('object')
    property_node = node.child_by_field_name('property')
    return (obj is not None and obj.type == 'identifier' and _raw(data, obj) == owner
            and property_node is not None and _raw(data, property_node) == prop)


def _renderer_header(arrow, data):
    params = _arrow_param_nodes(arrow, data)
    if params is None or len(params) != 1 or params[0].type != 'object_pattern':
        return None
    fields = {}
    for pair in params[0].named_children:
        if pair.type != 'pair_pattern':
            return None
        key = pair.child_by_field_name('key')
        value = pair.child_by_field_name('value')
        if key is None or value is None or key.type != 'property_identifier' or value.type != 'identifier':
            return None
        key_raw = _raw(data, key)
        if key_raw in fields:
            return None
        fields[key_raw] = _raw(data, value)
    if set(fields) != {b'text', b'top', b'left', b'columns', b'type', b'centre'}:
        return None
    body = arrow.child_by_field_name('body')
    if body is None:
        return None
    nodes = list(_walk(body))

    layout_var = None
    slice_node = None
    for node in nodes:
        if node.type != 'variable_declarator':
            continue
        ident, value = node.child_by_field_name('name'), node.child_by_field_name('value')
        if ident is None or ident.type != 'identifier' or value is None or value.type != 'call_expression':
            continue
        function = value.child_by_field_name('function')
        args = value.child_by_field_name('arguments')
        if function is None or function.type != 'member_expression' or args is None:
            continue
        prop = function.child_by_field_name('property')
        if prop is None or _raw(data, prop) != b'slice':
            continue
        obj = function.child_by_field_name('object')
        if obj is None or obj.type != 'identifier' or _raw(data, obj) != fields[b'text']:
            continue
        if len(args.named_children) != 2:
            continue
        first, second = args.named_children
        if not _number(data, first, b'0') or second.type != 'identifier' or _raw(data, second) != fields[b'columns']:
            continue
        if layout_var is not None:
            return None
        layout_var, slice_node = _raw(data, ident), value
    if layout_var is None:
        return None

    division = None
    for node in nodes:
        if node.type != 'binary_expression':
            continue
        operator = node.child_by_field_name('operator')
        if operator is None or _raw(data, operator) != b'/':
            continue
        left, right = node.child_by_field_name('left'), node.child_by_field_name('right')
        if left is None or left.type != 'binary_expression' or not _number(data, right, b'2'):
            continue
        left_op = left.child_by_field_name('operator')
        if left_op is None or _raw(data, left_op) != b'*':
            continue
        ll, lr = left.child_by_field_name('left'), left.child_by_field_name('right')
        if not _member(data, ll, layout_var, b'length') or not _member(data, lr, fields[b'type'], b'pitch'):
            continue
        if division is not None:
            return None
        division = node
    if division is None:
        return None

    cap = False
    for node in nodes:
        if node.type != 'variable_declarator':
            continue
        value = node.child_by_field_name('value')
        if value is None or value.type != 'binary_expression':
            continue
        operator = value.child_by_field_name('operator')
        left, right = value.child_by_field_name('left'), value.child_by_field_name('right')
        if operator is None or _raw(data, operator) != b'+' or left is None or left.type != 'identifier' or \
                _raw(data, left) != fields[b'top'] or not _member(data, right, fields[b'type'], b'cap'):
            continue
        cap = True
        break
    if not cap:
        return None
    return fields, nodes, layout_var, slice_node, division


def _unwrap_fixed(expr, data):
    while expr is not None:
        if expr.type == 'parenthesized_expression' and len(expr.named_children) == 1:
            expr = expr.named_children[0]
            continue
        if expr.type == 'call_expression':
            function = expr.child_by_field_name('function')
            args = expr.child_by_field_name('arguments')
            if function is not None and function.type == 'member_expression' and args is not None:
                prop = function.child_by_field_name('property')
                obj = function.child_by_field_name('object')
                if prop is not None and _raw(data, prop) == b'toFixed' and obj is not None:
                    expr = obj
                    continue
        break
    return expr


def _position_expression(expr, data, index_param, type_name):
    expr = _unwrap_fixed(expr, data)
    if expr is None or expr.type != 'binary_expression':
        return None
    operator = expr.child_by_field_name('operator')
    if operator is None or _raw(data, operator) != b'+':
        return None
    add_left, add_right = expr.child_by_field_name('left'), expr.child_by_field_name('right')
    if add_left is None or add_left.type != 'binary_expression' or add_right is None or \
            add_right.type != 'binary_expression':
        return None
    add_left_op = add_left.child_by_field_name('operator')
    add_right_op = add_right.child_by_field_name('operator')
    if add_left_op is None or _raw(data, add_left_op) != b'+' or add_right_op is None or \
            _raw(data, add_right_op) != b'/':
        return None
    position_node = add_left.child_by_field_name('left')
    multiply = add_left.child_by_field_name('right')
    if position_node is None or position_node.type != 'identifier' or multiply is None or \
            multiply.type != 'binary_expression':
        return None
    multiply_op = multiply.child_by_field_name('operator')
    if multiply_op is None or _raw(data, multiply_op) != b'*':
        return None
    multiply_left = multiply.child_by_field_name('left')
    multiply_right = multiply.child_by_field_name('right')
    if multiply_left is None or multiply_left.type != 'identifier' or \
            _raw(data, multiply_left) != index_param or not _member(data, multiply_right, type_name, b'pitch'):
        return None
    if not _number(data, add_right.child_by_field_name('right'), b'2') or \
            not _member(data, add_right.child_by_field_name('left'), type_name, b'pitch'):
        return None
    return expr, position_node, multiply_left


def _scale_expression(expr, data, char_param):
    if expr is None or expr.type != 'binary_expression':
        return None
    operator = expr.child_by_field_name('operator')
    if operator is None or _raw(data, operator) != b'??':
        return None
    subscript = expr.child_by_field_name('left')
    if subscript is None or subscript.type != 'subscript_expression' or \
            subscript.child_by_field_name('object') is None or \
            subscript.child_by_field_name('object').type != 'identifier' or \
            subscript.child_by_field_name('index') is None or \
            subscript.child_by_field_name('index').type != 'identifier' or \
            _raw(data, subscript.child_by_field_name('index')) != char_param or \
            not _number(data, expr.child_by_field_name('right'), b'1'):
        return None
    return expr


def _renderer_candidate(arrow, data):
    header = _renderer_header(arrow, data)
    if header is None:
        return None
    fields, nodes, layout_var, slice_node, division = header

    map_calls = []
    for node in nodes:
        if node.type != 'call_expression':
            continue
        function = node.child_by_field_name('function')
        args = node.child_by_field_name('arguments')
        if function is None or function.type != 'member_expression' or args is None:
            continue
        prop = function.child_by_field_name('property')
        if prop is None or _raw(data, prop) != b'map' or len(args.named_children) != 1:
            continue
        if args.named_children[0].type == 'arrow_function':
            map_calls.append((node, args.named_children[0], function.child_by_field_name('object')))
    if len(map_calls) != 1:
        return None
    map_call, callback, array_object = map_calls[0]
    if array_object is None or array_object.type != 'call_expression':
        return None
    array_fn = array_object.child_by_field_name('function')
    array_args = array_object.child_by_field_name('arguments')
    if array_fn is None or array_fn.type != 'member_expression' or array_args is None:
        return None
    array_prop = array_fn.child_by_field_name('property')
    array_base = array_fn.child_by_field_name('object')
    if (array_prop is None or _raw(data, array_prop) != b'from' or array_base is None or
            array_base.type != 'identifier' or _raw(data, array_base) != b'Array'):
        return None
    if len(array_args.named_children) != 1 or array_args.named_children[0].type != 'identifier' or \
            _raw(data, array_args.named_children[0]) != layout_var:
        return None
    callback_params = _arrow_param_nodes(callback, data)
    if callback_params is None or len(callback_params) != 2 or \
            any(param.type != 'identifier' for param in callback_params):
        return None
    char_param = _raw(data, callback_params[0])
    index_param = _raw(data, callback_params[1])
    templates = [node for node in _walk(callback) if node.type == 'template_string']
    if len(templates) != 1:
        return None
    template = templates[0]
    substitutions = [child for child in template.named_children if child.type == 'template_substitution']
    if len(substitutions) not in (2, 3) or any(len(sub.named_children) != 1 for sub in substitutions):
        return None
    positions = []
    scales = []
    for substitution in substitutions:
        expr = substitution.named_children[0]
        position = _position_expression(expr, data, index_param, fields[b'type'])
        if position is not None:
            positions.append(position)
        scale = _scale_expression(expr, data, char_param)
        if scale is not None:
            scales.append(scale)
    if len(positions) != 1 or len(scales) != 1:
        return None
    first_expr, position_node, multiply_left = positions[0]
    second_expr = scales[0]

    typ = fields[b'type']
    edits = [
        (slice_node.start_byte, slice_node.end_byte,
         b'__aatPrintedLayout(' + fields[b'text'] + b',' + fields[b'columns'] + b',' + typ + b'.pitch,' +
         typ + b'.fontSize)'),
        (division.start_byte, division.end_byte, layout_var + b'.width/2'),
        (array_object.start_byte, array_object.end_byte, b'Array.from(' + layout_var + b'.text)'),
        (first_expr.start_byte, first_expr.end_byte,
         _raw(data, position_node) + b'+' + _raw(data, multiply_left) + b'*' + layout_var + b'.pitch+' +
         layout_var + b'.pitch/2'),
        (second_expr.start_byte, second_expr.end_byte,
         b'__aatPrintedScale(' + char_param + b',' + _raw(data, second_expr) + b',' + layout_var + b')'),
    ]
    return edits


def _renderer_edits(root, data):
    found = []
    for node in _walk(root):
        if node.type != 'arrow_function':
            continue
        edits = _renderer_candidate(node, data)
        if edits is not None:
            found.append(edits)
    return found[0] if len(found) == 1 else None


def _has_renderer(root, data):
    found = 0
    for node in _walk(root):
        if node.type == 'arrow_function' and _renderer_header(node, data) is not None:
            found += 1
    return found == 1


def _receipt_candidate(ret, data):
    parent = ret.parent
    if parent is None or parent.type != 'statement_block':
        return None
    siblings = parent.named_children
    index = next((i for i, node in enumerate(siblings) if node.id == ret.id), None)
    if index is None or index == 0:
        return None
    declaration = siblings[index - 1]
    if declaration.type != 'lexical_declaration':
        return None
    matching = []
    for declarator in declaration.named_children:
        if declarator.type != 'variable_declarator':
            continue
        ident, value = declarator.child_by_field_name('name'), declarator.child_by_field_name('value')
        if ident is None or ident.type != 'identifier' or value is None or value.type != 'call_expression':
            continue
        function = value.child_by_field_name('function')
        args = value.child_by_field_name('arguments')
        if function is None or function.type != 'member_expression' or args is None:
            continue
        prop = function.child_by_field_name('property')
        if prop is None or _raw(data, prop) != b'slice':
            continue
        obj = function.child_by_field_name('object')
        if obj is None or obj.type != 'member_expression':
            continue
        owner = obj.child_by_field_name('object')
        field = obj.child_by_field_name('property')
        if owner is None or owner.type != 'identifier' or field is None or _raw(data, field) != b'text':
            continue
        if len(args.named_children) != 2:
            continue
        zero, available = args.named_children
        if not _number(data, zero, b'0') or available.type != 'identifier':
            continue
        matching.append((ident, value, obj, available))
    if len(matching) != 1:
        return None
    ident, slice_node, row_text, available = matching[0]
    name_raw = _raw(data, ident)
    row_text_raw = _raw(data, row_text)
    available_raw = _raw(data, available)
    ret_children = ret.named_children
    if len(ret_children) != 1 or ret_children[0].type != 'call_expression':
        return None
    call = ret_children[0]
    call_fn = call.child_by_field_name('function')
    call_args = call.child_by_field_name('arguments')
    if call_fn is None or call_fn.type != 'member_expression' or call_args is None:
        return None
    call_prop = call_fn.child_by_field_name('property')
    if call_prop is None or _raw(data, call_prop) != b'jsxs':
        return None
    if not call_args.named_children or _string_value(data, call_args.named_children[0]) != b'g':
        return None
    if data.find(b'data-testid":"paper-slip', ret.end_byte) < 0:
        return None
    columns_targets = []
    for node in _walk(call_args):
        if node.type != 'object':
            continue
        pairs = {}
        for pair in node.named_children:
            if pair.type != 'pair':
                continue
            key, value = pair.child_by_field_name('key'), pair.child_by_field_name('value')
            if key is None or value is None:
                continue
            pairs[_raw(data, key)] = value
        if not {b'text', b'top', b'left', b'columns'} <= pairs.keys():
            continue
        text_value = pairs[b'text']
        if text_value.type != 'identifier' or _raw(data, text_value) != name_raw:
            continue
        columns_targets.append(pairs[b'columns'])
    if len(columns_targets) != 2:
        return None
    edits = [(slice_node.start_byte, slice_node.end_byte,
              b'__aatPrintedFit(' + row_text_raw + b',' + available_raw + b')')]
    edits.extend((target.start_byte, target.end_byte, available_raw) for target in columns_targets)
    return edits
def _breath_labels(root, data, walk, name, literal):
    """Trace the ticket row producer to the actual breath-ticket component."""
    fields = set()
    for obj in walk(root):
        if obj.type != 'object': continue
        pairs = {name(p.child_by_field_name('key'),data):p.child_by_field_name('value') for p in obj.named_children if p.type=='pair'}
        if 'kind' not in pairs or name(pairs['kind'],data) != 'breathTicket' or 'ticket' not in pairs or pairs['ticket'].type != 'object': continue
        fields.update(name(p.child_by_field_name('key'),data) for p in pairs['ticket'].named_children if p.type=='pair')
    fields.discard('signature')
    if not fields: return set()
    producers = {}
    components = []
    for decl in walk(root):
        if decl.type != 'variable_declarator': continue
        ident, fn = decl.child_by_field_name('name'), decl.child_by_field_name('value')
        if ident is None or ident.type != 'identifier' or fn is None or fn.type != 'arrow_function': continue
        body = fn.child_by_field_name('body')
        param = fn.child_by_field_name('parameter')
        if param is not None and param.type=='identifier' and body is not None and body.type=='array':
            producers.setdefault(name(ident,data),[]).append((name(param,data),body))
        params = fn.child_by_field_name('parameters')
        if params is not None and body is not None and b'data-testid":"breath-ticket"' in data[body.start_byte:body.end_byte]:
            for pair in walk(params):
                if pair.type!='pair_pattern' or name(pair.child_by_field_name('key'),data)!='ticket':continue
                val=pair.child_by_field_name('value')
                if val is not None and val.type=='identifier':components.append((name(val,data),body))
    labels=set()
    for ticket, body in components:
        for call in walk(body):
            if call.type!='call_expression':continue
            callee,args=call.child_by_field_name('function'),call.child_by_field_name('arguments')
            if callee is None or callee.type!='identifier' or args is None or len(args.named_children)!=1 or name(args.named_children[0],data)!=ticket:continue
            found=producers.get(name(callee,data),[])
            if len(found)!=1:continue
            parameter, array=found[0]
            for value in array.named_children:
                if value.type=='template_string':
                    subs=[x for x in value.named_children if x.type=='template_substitution']
                    if not subs:continue
                    valid=True
                    for sub in subs:
                        if len(sub.named_children)!=1 or sub.named_children[0].type!='member_expression':valid=False;break
                        member=sub.named_children[0]
                        if name(member.child_by_field_name('object'),data)!=parameter or name(member.child_by_field_name('property'),data) not in fields:valid=False;break
                    parsed=literal(value,data) if valid else None
                    if parsed:
                        prefix=re.match(r'^([A-Z][A-Z0-9 /-]{1,35}:)\s*\{0\}',parsed[0])
                        if prefix:labels.add(prefix.group(1))
                elif value.type=='string':
                    parsed=literal(value,data)
                    if parsed:
                        prefix=re.match(r'^([A-Z][A-Z0-9 /-]{1,35}:)(?:\s|$)',parsed[0])
                        if prefix:labels.add(prefix.group(1))
            for pair in walk(body):
                if pair.type!='pair' or name(pair.child_by_field_name('key'),data)!='text':continue
                value=pair.child_by_field_name('value')
                parsed=literal(value,data) if value is not None and value.type=='string' else None
                if parsed and re.fullmatch(r'[A-Z][A-Z /:-]{3,60}',parsed[0]):labels.add(parsed[0])
    return labels


def candidates(screen, root, data, walk, name, literal):
    if screen != 'ExhibitArtView' or not _has_renderer(root, data):return set()
    labels=set()
    labels.update(_breath_labels(root,data,walk,name,literal))
    for node in walk(root):
        if node.type != 'object':continue
        fields={name(p.child_by_field_name('key'),data):p.child_by_field_name('value')
                for p in node.named_children if p.type=='pair'}
        if 'kind' not in fields or name(fields['kind'],data)!='slip' or 'lines' not in fields or fields['lines'].type!='array':continue
        for row in fields['lines'].named_children:
            if row.type!='object':continue
            pairs={name(p.child_by_field_name('key'),data):p.child_by_field_name('value')
                   for p in row.named_children if p.type=='pair'}
            for field in ('text','right','label'):
                value=pairs.get(field)
                if value is None or value.type!='string':continue
                parsed=literal(value,data)
                if not parsed or parsed[1]:continue
                text=parsed[0]
                prefix=re.match(r'^([A-Z][A-Z /-]{1,28}:)(?:\s|$)',text)
                if prefix:
                    labels.add(prefix.group(1));continue
                if re.fullmatch(r'[A-Z][A-Z ,/-]{3,70}',text) and not (field=='text' and 'center' in pairs and not re.search(r'\b(?:RECEIPT|PURCHASE|CASH|REPORT|TEST)\b',text)):
                    labels.add(text)
    return labels


def aliases(translated, domain):
    result=[]
    for source in sorted(domain):
        exact={value for item,value in translated if not item.expanded and item.source==source}
        variants={value for item,value in translated if not item.expanded and item.source.casefold()==source.casefold()}
        chosen=exact or variants
        if len(chosen)==1:result.append((source,next(iter(chosen))))
    return result


def _find_renderer(data):
    root = _parser().parse(data).root_node
    return _has_renderer(root, data)


def patch(data, path):
    if not re.search(r'(?:^|/)ExhibitArtView-[\w-]{8}\.js$', path):
        return data
    original = data
    parser = _parser()
    tree = parser.parse(data)
    root = tree.root_node
    if root.has_error:
        return original
    renderer_edits = _renderer_edits(root, data)
    if renderer_edits is None:
        return original
    receipts = []
    for node in _walk(root):
        if node.type != 'return_statement':
            continue
        edits = _receipt_candidate(node, data)
        if edits is not None:
            receipts.append(edits)
    if len(receipts) != 1:
        return original  # No unsafe changes to receipt positioning.
    edits = renderer_edits + receipts[0]
    ranges = sorted((start, end) for start, end, _ in edits)
    if any(ranges[index][1] > ranges[index + 1][0] for index in range(len(ranges) - 1)):
        return original
    for start, end, replacement in sorted(edits, reverse=True):
        data = data[:start] + replacement + data[end:]
    result = (b'import {printedLayout as __aatPrintedLayout,printedFit as __aatPrintedFit,'
              b'printedScale as __aatPrintedScale} from "./attorney-adventure-localization.js";\n' + data)
    return original if parser.parse(result).root_node.has_error else result


RENDERER = r'''
const printedLabels = new Map(localization.printedLabels || []);
function printedTranslate(value) {
  if (typeof value !== 'string') return value;
  const direct = printedLabels.get(value);
  if (direct !== undefined) return direct;
  const candidates = [...printedLabels].filter(([source]) => source.endsWith(':') && value.startsWith(source));
  candidates.sort((a,b) => b[0].length - a[0].length);
  if (!candidates.length) return value;
  const [source, translated] = candidates[0];
  return translated + value.slice(source.length);
}
function printedFit(value, columns) {
  const translated = printedTranslate(value);
  return translated === value ? value.slice(0, columns) : translated;
}
function printedLayout(value, columns, pitch, fontSize) {
  const translated = printedTranslate(value);
  const recognized = translated !== value || [...printedLabels.values()].some(label => value === label || value.startsWith(label + ' '));
  const text = recognized ? translated : value.slice(0, columns);
  const length = Array.from(text).length;
  const ratio = recognized && length > columns && columns > 0 ? columns / length : 1;
  return {text, pitch:pitch*ratio, width:length*pitch*ratio, ratio, fontSize};
}
function printedScale(character, base, layout) {
  return /[\u3400-\u9fff]/.test(character) ? Math.min(base*layout.ratio, layout.pitch/layout.fontSize*.94) : base*layout.ratio;
}
'''
