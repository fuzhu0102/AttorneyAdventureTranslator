"""Static evidence tags proven to be displayed by ExhibitArtView."""
import re
from functools import lru_cache

from tree_sitter import Language, Parser
import tree_sitter_javascript

KEY = 'renderer/career/visible evidence tag'
TYPE_KEY = 'renderer/career/visible evidence type'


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


def _jsx_div_object(data, obj):
    arguments = obj.parent
    if arguments is None or arguments.type != 'arguments':
        return None
    call = arguments.parent
    if call is None or call.type != 'call_expression':
        return None
    function = call.child_by_field_name('function')
    if function is None or function.type != 'member_expression':
        return None
    prop = function.child_by_field_name('property')
    if prop is None or _raw(data, prop) != b'jsx':
        return None
    args = call.child_by_field_name('arguments')
    if args is None or len(args.named_children) != 2:
        return None
    if _string_value(data, args.named_children[0]) != b'div' or args.named_children[1].id != obj.id:
        return None
    return call


def _object_pairs(data, obj):
    pairs = {}
    for pair in obj.named_children:
        if pair.type != 'pair':
            continue
        key, value = pair.child_by_field_name('key'), pair.child_by_field_name('value')
        if key is None or value is None:
            continue
        pairs[_raw(data, key)] = value
    return pairs


def _brady_sites(root, data):
    type_sites = []
    category_sites = []
    for node in _walk(root):
        if node.type != 'object':
            continue
        pairs = _object_pairs(data, node)
        if b'className' in pairs and b'children' in pairs:
            class_value = pairs[b'className']
            child_value = pairs[b'children']
            if _string_value(data, class_value) == b'text-xs uppercase tracking-wider text-slate-500 mt-0.5':
                if child_value.type == 'member_expression':
                    owner = child_value.child_by_field_name('object')
                    prop = child_value.child_by_field_name('property')
                    call = _jsx_div_object(data, node)
                    if owner is not None and owner.type == 'identifier' and prop is not None and \
                            _raw(data, prop) == b'type' and call is not None:
                        parent = call.parent
                        if parent is not None and parent.type == 'binary_expression':
                            op = parent.child_by_field_name('operator')
                            left = parent.child_by_field_name('left')
                            if op is not None and _raw(data, op) == b'&&' and left is not None and \
                                    left.type == 'member_expression':
                                guard_obj = left.child_by_field_name('object')
                                guard_prop = left.child_by_field_name('property')
                                if guard_obj is not None and guard_obj.type == 'identifier' and \
                                        _raw(data, guard_obj) == _raw(data, owner) and \
                                        guard_prop is not None and _raw(data, guard_prop) == b'type':
                                    type_sites.append(child_value)
                continue
            if class_value.type == 'template_string' and child_value.type == 'member_expression':
                parts = class_value.named_children
                if len(parts) != 2 or parts[0].type != 'string_fragment' or \
                        _raw(data, parts[0]) != b'text-xs font-bold uppercase tracking-wide ' or \
                        parts[1].type != 'template_substitution' or len(parts[1].named_children) != 1:
                    continue
                expression = parts[1].named_children[0]
                if expression.type != 'call_expression':
                    continue
                expr_args = expression.child_by_field_name('arguments')
                if expr_args is None or len(expr_args.named_children) != 1:
                    continue
                argument = expr_args.named_children[0]
                if argument.type != 'member_expression':
                    continue
                owner = child_value.child_by_field_name('object')
                prop = child_value.child_by_field_name('property')
                arg_owner = argument.child_by_field_name('object')
                arg_prop = argument.child_by_field_name('property')
                if owner is None or owner.type != 'identifier' or prop is None or \
                        _raw(data, prop) != b'category' or arg_owner is None or \
                        arg_owner.type != 'identifier' or arg_prop is None or \
                        _raw(data, arg_prop) != b'category' or \
                        _raw(data, arg_owner) != _raw(data, owner):
                    continue
                if _jsx_div_object(data, node) is not None:
                    category_sites.append(child_value)
    if len(type_sites) != 1 or len(category_sites) != 1:
        return None
    return type_sites[0], category_sites[0]

_TYPE_FORMAT = rb'([\w$]+)=([\w$]+)=>\2\.replace\(/_/g,["\'] ["\']\)\.toLowerCase\(\)\.replace\(/\\b\\w/g,([\w$]+)=>\3\.toUpperCase\(\)\)'
_TYPE_CARD = rb'className:["\']evidence-card__type["\'],children:([\w$]+)\(([\w$]+)\.type\)'

def type_display_site(screen, data):
    if screen != 'CaseWorkspaceView': return False
    card = re.search(_TYPE_CARD, data)
    formats = list(re.finditer(_TYPE_FORMAT, data))
    return bool(card and sum(fmt.group(1) == card.group(1) for fmt in formats) == 1 and
        re.search(rb'([\w$]+)=>\1\.type\?String\(\1\.type\)\.toUpperCase\(\):\1\.tags\?\.length\?String\(\1\.tags\[0\]\)\.toUpperCase\(\):["\']MISC["\']', data))

def type_candidates(screen, root, data, walk, name, literal):
    if screen != 'Main game': return set()
    result = {'Misc'}
    for obj in walk(root):
        if obj.type != 'object': continue
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                  for p in obj.named_children if p.type == 'pair'}
        if not {'id','type','tags','description'} <= fields.keys(): continue
        values = []
        if fields['type'].type == 'string': values.append(fields['type'])
        for value in values:
            if value.type != 'string': continue
            parsed = literal(value, data)
            if parsed and not parsed[1] and re.fullmatch(r'[A-Za-z][A-Za-z0-9_ -]{0,60}', parsed[0]):
                result.add(re.sub(r'\b\w', lambda m:m.group().upper(), parsed[0].replace('_',' ').lower()))
    return result

def type_aliases(translated, domain):
    grouped = {}
    for item, value in translated:
        if not item.expanded:
            grouped.setdefault(item.source.replace('_', ' ').casefold(), set()).add(value)
    result = []
    for label in sorted(domain):
        exact = {value for item, value in translated if not item.expanded and item.source == label
                   and item.key == 'renderer/CaseWorkspaceView/game data/label'}
        choices = exact or grouped.get(label.casefold(), set())
        if len(choices) == 1: result.append((label, next(iter(choices))))
    return result


def display_site(screen, data):
    return screen == 'ExhibitArtView' and bool(re.search(
        rb'\.tags\?\.map\(([\w$]+)=>[\w$]+\.jsx\(["\']span["\'],\{[^{}]{0,600}?children:\1\}', data))


def candidates(screen, root, data, walk, name, literal):
    if screen != 'Main game':
        return set()
    nodes = list(walk(root))
    declarations = {}
    for node in nodes:
        if node.type == 'variable_declarator':
            ident, value = node.child_by_field_name('name'), node.child_by_field_name('value')
            if ident is not None and ident.type == 'identifier' and value is not None:
                declarations.setdefault(name(ident, data), []).append(value)
    output = set()
    # A case-keyed generator table supplies core/extra evidence templates.  Only
    # accept the table when the same function maps those templates into evidence
    # objects using title, describe and tags from the same selected template.
    for fn in nodes:
        if fn.type not in ('arrow_function', 'function_declaration', 'function_expression'):
            continue
        raw = data[fn.start_byte:fn.end_byte]
        lookup = re.search(rb'(?:const|let)\s*\{core:(?P<core>[\w$]+),extra:(?P<extra>[\w$]+)\}=(?P<table>[\w$]+)\[[^;]{1,200}\]', raw)
        if not lookup:
            continue
        produced = re.search(rb'title:(?P<item>[\w$]+)\.title,description:(?P=item)\.describe\([^)]{0,200}\),tags:\[\.\.\.(?P=item)\.tags\],quality:[^,}]{1,100},source:["\']police["\'],discovered:[^,}]+,hidden:', raw)
        if not produced or not re.search(rb'\.\.\.'+re.escape(lookup.group('core'))+rb'(?![\w$])',raw):
            continue
        if not re.search(rb'(?<![\w$])'+re.escape(lookup.group('extra'))+rb'(?![\w$])',raw[lookup.end():]):
            continue
        refs = declarations.get(lookup.group('table').decode('ascii'), [])
        if len(refs) != 1 or refs[0].type != 'object':
            continue
        for case in refs[0].named_children:
            case_value = case.child_by_field_name('value') if case.type == 'pair' else None
            if case_value is None or case_value.type != 'object':
                continue
            sections = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                        for p in case_value.named_children if p.type == 'pair'}
            if not {'core', 'extra'} <= sections.keys() or any(sections[k].type != 'array' for k in ('core', 'extra')):
                continue
            for section in ('core', 'extra'):
                for template in sections[section].named_children:
                    if template.type != 'object':
                        continue
                    fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                              for p in template.named_children if p.type == 'pair'}
                    if not {'tags', 'title', 'describe'} <= fields.keys() or fields['tags'].type != 'array' or fields['title'].type != 'string' or fields['describe'].type not in ('arrow_function', 'function_expression'):
                        continue
                    for tag in fields['tags'].named_children:
                        value = literal(tag, data) if tag.type == 'string' else None
                        if value and not value[1] and re.fullmatch(r'[A-Za-z][A-Za-z0-9_ -]{0,60}', value[0]):
                            output.add(value[0])
    for obj in nodes:
        if obj.type != 'object': continue
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                  for p in obj.named_children if p.type == 'pair'}
        if {'id','type','tags','description'} <= fields.keys() and fields['type'].type == 'string' and fields['tags'].type == 'array':
            for tag in fields['tags'].named_children:
                value = literal(tag, data) if tag.type == 'string' else None
                if value and not value[1] and re.fullmatch(r'[A-Za-z][A-Za-z0-9_ -]{0,60}', value[0]):
                    output.add(value[0])
        if not {'id','description','tags','quality','discovered','hidden','source'} <= fields.keys(): continue
        tag = fields['tags']
        if tag.type != 'identifier': continue
        fn = obj
        while fn.parent is not None and fn.type not in ('function_declaration','function_expression','arrow_function'):
            fn = fn.parent
        if fn.type != 'function_declaration': continue
        local = {}
        for n in walk(fn):
            if n.type != 'variable_declarator': continue
            parent = n
            while parent.parent is not None and parent.type not in ('function_declaration','function_expression','arrow_function'):
                parent = parent.parent
            if parent.id != fn.id: continue
            ident, value = n.child_by_field_name('name'), n.child_by_field_name('value')
            if ident is not None and ident.type == 'identifier' and value is not None:
                local.setdefault(name(ident,data),[]).append((n.start_byte,value))
        def resolve(identifier, site):
            choices=[(pos,value) for pos,value in local.get(identifier,[]) if pos < site]
            return max(choices,key=lambda x:x[0])[1] if choices else None
        expr = resolve(name(tag, data), obj.start_byte)
        if expr is None or expr.type != 'ternary_expression': continue
        yes,no = expr.child_by_field_name('consequence'),expr.child_by_field_name('alternative')
        if yes is None or yes.type != 'member_expression' or name(yes.child_by_field_name('property'),data) != 'tags': continue
        if no is None or no.type != 'subscript_expression': continue
        source=no.child_by_field_name('object')
        if source is None or source.type != 'identifier':continue
        pool=name(source,data)
        pool_expr=resolve(pool,expr.start_byte)
        if pool_expr is None:continue
        def literal_arrays(node, seen):
            if node is None or node.id in seen:return
            seen=seen|{node.id}
            if node.type=='identifier':
                target=resolve(name(node,data),node.start_byte)
                if target is not None:yield from literal_arrays(target,seen)
                return
            if node.type=='array' and node.named_children and all(x.type=='string' for x in node.named_children):
                for child in node.named_children:
                    value=literal(child,data)
                    if value and not value[1] and re.fullmatch(r'[a-z][a-z0-9_ ]{1,60}',value[0]):yield value[0]
                return
            for child in node.named_children:yield from literal_arrays(child,seen)
        output.update(literal_arrays(pool_expr,set()))
        for call in walk(fn):
            if call.type!='call_expression':continue
            callee,args=call.child_by_field_name('function'),call.child_by_field_name('arguments')
            if callee is None or callee.type!='member_expression' or args is None:continue
            if name(callee.child_by_field_name('object'),data)==pool and name(callee.child_by_field_name('property'),data)=='push':
                for arg in args.named_children:output.update(literal_arrays(arg,set()))
        # The second branch reads an entry selected from a case-keyed table.
        raw=data[fn.start_byte:fn.end_byte]
        for ident, versions in local.items():
          for _, value in versions:
            if value.type!='subscript_expression':continue
            table=value.child_by_field_name('object')
            if table is None or table.type!='identifier':continue
            source_name=name(table,data); refs=declarations.get(source_name,[])
            if len(refs)!=1 or refs[0].type!='object':continue
            if not re.search(rb'(?<![\w$])'+re.escape(ident.encode())+rb'\?\.filter\(',raw):continue
            for entry in walk(refs[0]):
                if entry.type!='object':continue
                pairs={name(p.child_by_field_name('key'),data):p.child_by_field_name('value')
                       for p in entry.named_children if p.type=='pair'}
                if {'tags','options'} <= pairs.keys() and pairs['tags'].type=='array' and pairs['options'].type=='array':
                    output.update(literal_arrays(pairs['tags'],set()))
    return output


# Values and labels are the verified Brady Ledger classification buttons.
BRADY_LABELS = {'unsure': 'Unsure', 'inculpatory': 'Inculpatory',
                'exculpatory': 'Exculpatory (Brady)', 'impeachment': 'Impeachment (Giglio)'}

def brady_aliases(translated):
    result = []
    for value, label in BRADY_LABELS.items():
        choices = {translation for item, translation in translated
                   if not item.expanded and item.source == label
                   and item.key == 'renderer/CaseWorkspaceView/game data/label'}
        if len(choices) == 1:
            result.append((value, next(iter(choices))))
    return result

def patch_brady(data):
    # Anchor to the panel and its button table, and require a single exact site.
    if b'brady-ledger-panel' not in data: return data
    if any((b'value:"' + key.encode() + b'",label:"' + label.encode() + b'"') not in data
           for key, label in BRADY_LABELS.items()): return data
    parser = _parser()
    tree = parser.parse(data)
    sites = _brady_sites(tree.root_node, data)
    if sites is None:
        return data
    type_child, category_child = sites
    edits = [
        (type_child.start_byte, type_child.end_byte,
         b'__aatBradyType(' + _raw(data, type_child) + b')'),
        (category_child.start_byte, category_child.end_byte,
         b'__aatBradyCategory(' + _raw(data, category_child) + b')'),
    ]
    result = data
    for start, end, replacement in sorted(edits, reverse=True):
        result = result[:start] + replacement + result[end:]
    if not tree.root_node.has_error and parser.parse(result).root_node.has_error:
        return data
    return result

_SITE = re.compile(rb'(\.tags\?\.map\(([\w$]+)=>[\w$]+\.jsx\(["\']span["\'],\{[^{}]{0,600}?children:)(\2)(\})')

def patch(data, path):
    if re.search(r'(?:^|/)CaseWorkspaceView-[\w-]{8}\.js$', path):
        brady = patch_brady(data)
        if brady != data:
            data = b'import {bradyType as __aatBradyType, bradyCategory as __aatBradyCategory} from "./attorney-adventure-localization.js";\n' + brady
        if not type_display_site('CaseWorkspaceView', data): return data
        ident = re.escape(re.search(_TYPE_CARD, data).group(1))
        card = re.compile(rb'(className:["\']evidence-card__type["\'],children:)('+ident+rb'\([\w$]+\.type\))')
        option = re.compile(rb'(\.map\(([\w$]+)=>[\w$]+\.jsx\(["\']option["\'],\{value:\2,children:)('+ident+rb'\(\2\))')
        if len(list(card.finditer(data))) != 1 or len(list(option.finditer(data))) != 1: return data
        data = card.sub(rb'\1__aatEvidenceType(\2)', data)
        data = option.sub(rb'\1__aatEvidenceType(\3)', data)
        return b'import {evidenceType as __aatEvidenceType} from "./attorney-adventure-localization.js";\n' + data
    if not re.search(r'(?:^|/)ExhibitArtView-[\w-]{8}\.js$', path):return data
    matches=list(_SITE.finditer(data))
    if len(matches)!=1:return data
    m=matches[0]
    return (b'import {evidenceTag as __aatEvidenceTag} from "./attorney-adventure-localization.js";\n'
            + data[:m.start(3)] + b'__aatEvidenceTag(' + m.group(3) + b')' + data[m.end(3):])

RENDERER = r'''
const evidenceTags = new Map(localization.evidenceTags || []);
const evidenceTypes = new Map(localization.evidenceTypes || []);
const bradyCategories = new Map(localization.bradyCategories || []);
const bradyTypes = new Map(localization.bradyTypes || []);
function bradyCategory(value) { return bradyCategories.get(value) ?? value; }
function bradyType(value) {
  if (typeof value !== 'string') return value;
  const label = value.replace(/_/g, ' ').toLowerCase().replace(/\b\w/g, c => c.toUpperCase());
  return bradyTypes.get(label) ?? value;
}
function evidenceTag(value) {
  return typeof value === 'string' ? (evidenceTags.get(value) ?? value) : value;
}
function evidenceType(value) {
  return typeof value === 'string' ? (evidenceTypes.get(value) ?? value) : value;
}
'''
