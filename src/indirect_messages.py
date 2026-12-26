"""Find finite values flowing indirectly into verified notification sites."""
from itertools import product
import re

MAX_VARIANTS = 24


def collect(screen, root, data, walk, name, literal, decode, scope, record, dest, *, observe=None):
    nodes = list(walk(root))
    bindings = {}
    for node in nodes:
        if node.type == 'variable_declarator':
            ident, value = node.child_by_field_name('name'), node.child_by_field_name('value')
            if ident is not None and ident.type == 'identifier' and value is not None:
                bindings.setdefault((scope(node).id, name(ident, data)), []).append(value)
        elif node.type == 'function_declaration':
            ident = node.child_by_field_name('name')
            if ident is not None and node.parent is not None:
                bindings.setdefault((scope(node.parent).id, name(ident, data)), []).append(node)

    def resolve(ident):
        if ident is None or ident.type != 'identifier':
            return None
        current = scope(ident)
        while current is not None:
            found = bindings.get((current.id, name(ident, data)), [])
            if found:
                return found[0] if len(found) == 1 else None
            params = current.child_by_field_name('parameters') or current.child_by_field_name('parameter')
            if params is not None and any(x.type == 'identifier' and name(x, data) == name(ident, data) for x in walk(params)):
                return None
            current = scope(current.parent) if current.parent is not None else None
        return None

    # The petition engine appends one or more grounds, then a different
    # function joins those strings into a single notification slot.
    if screen == 'Main game' and b'.grounds.join("; ")' in data:
        arrays = set()
        for obj in nodes:
            if obj.type != 'object':
                continue
            props = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                     for p in obj.named_children if p.type == 'pair'}
            if not {'grantChance', 'grounds'} <= props.keys():
                continue
            origin = resolve(props['grounds'])
            if origin is not None and origin.type == 'array' and not origin.named_children:
                arrays.add(origin.id)
        for call in nodes:
            if call.type != 'call_expression':
                continue
            fn = call.child_by_field_name('function')
            if fn is None or fn.type != 'member_expression' or name(fn.child_by_field_name('property'), data) != 'push':
                continue
            origin = resolve(fn.child_by_field_name('object'))
            args = call.child_by_field_name('arguments')
            if origin is None or origin.id not in arrays or args is None or len(args.named_children) != 1:
                continue
            arg = args.named_children[0]
            parsed = literal(arg, data) if arg.type == 'string' else None
            if parsed and not parsed[1] and ' ' in parsed[0] and len(parsed[0]) <= 180:
                record(dest, parsed[0], 'Main game • petition ground', 'renderer/Main game/petition ground',
                       (), 2, preserve_existing=True)

    writes = {}
    for node in nodes:
        if node.type != 'assignment_expression':
            continue
        lhs, rhs = node.child_by_field_name('left'), node.child_by_field_name('right')
        if lhs is not None and lhs.type == 'identifier' and rhs is not None:
            bound = resolve(lhs)
            if bound is not None:
                writes.setdefault(bound.id, []).append((node.start_byte, rhs))

    def merge(left, right):
        result = []
        for (a, ca), (b, cb) in product(left, right):
            if any(k in ca and ca[k] != v for k, v in cb.items()):
                continue
            result.append((a+b, ca | cb))
            if len(result) > MAX_VARIANTS:
                return []
        return result

    def pure_returns(function):
        if function is None or function.type not in ('arrow_function', 'function_declaration', 'function_expression'):
            return []
        body = function.child_by_field_name('body')
        if body is None:
            return []
        if body.type != 'statement_block':
            return [body]
        # Declarations and returns only: do not execute or follow mutating helpers.
        allowed = {'lexical_declaration', 'variable_declaration', 'return_statement', 'comment'}
        if any(child.type not in allowed for child in body.named_children):
            return []
        return [child.named_children[0] for child in body.named_children if child.type == 'return_statement' and len(child.named_children) == 1]

    def expand(node, limit, depth=0, seen=frozenset()):
        if node is None or depth > 9 or node.id in seen:
            return [([None], {})]
        seen = seen | {node.id}
        if node.type == 'string':
            value = literal(node, data)
            return [([value[0]], {})] if value else []
        if node.type == 'identifier':
            bound = resolve(node)
            if bound is None:
                return [([node], {})]
            values = [bound] + [rhs for position, rhs in writes.get(bound.id, []) if position < limit]
            if len(values) > 8:
                return [([None], {})]
            result = []
            for value in values:
                if value.type in ('string','template_string','ternary_expression','binary_expression','parenthesized_expression'):
                    result.extend(expand(value, limit, depth+1, seen))
            return result if result and len(result) <= MAX_VARIANTS else [([node], {})]
        if node.type in ('member_expression','subscript_expression'):
            owner = node.child_by_field_name('object')
            table = resolve(owner) if owner is not None and owner.type == 'identifier' else None
            if table is not None and table.type == 'object':
                key = node.child_by_field_name('property') if node.type == 'member_expression' else None
                pairs = [p for p in table.named_children if p.type == 'pair']
                if len(pairs) == len(table.named_children) and len(pairs) <= 24:
                    values = [p.child_by_field_name('value') for p in pairs
                              if key is None or name(p.child_by_field_name('key'),data) == name(key,data)]
                    if values and all(v is not None and v.type == 'string' for v in values):
                        return sum((expand(v,limit,depth+1,seen) for v in values),[])
            return [([node], {})]
        if node.type == 'parenthesized_expression' and len(node.named_children) == 1:
            return expand(node.named_children[0], limit, depth+1, seen)
        if node.type == 'ternary_expression':
            cond = node.child_by_field_name('condition')
            if cond is None:
                return []
            identity = data[cond.start_byte:cond.end_byte]
            result = []
            for choice, field in enumerate(('consequence','alternative')):
                for parts, choices in expand(node.child_by_field_name(field), limit, depth+1, seen):
                    if identity not in choices or choices[identity] == choice:
                        result.append((parts, choices | {identity:choice}))
            return result if len(result) <= MAX_VARIANTS else []
        if node.type == 'binary_expression':
            op = node.child_by_field_name('operator')
            raw = data[op.start_byte:op.end_byte] if op is not None else b''
            left, right = node.child_by_field_name('left'), node.child_by_field_name('right')
            if raw == b'+':
                return merge(expand(left,limit,depth+1,seen), expand(right,limit,depth+1,seen))
            if raw in (b'||',b'??'):
                first = expand(left,limit,depth+1,seen)
                if any(not isinstance(piece, str) for parts, _ in first for piece in parts):
                    return first
                return first + expand(right,limit,depth+1,seen)
        if node.type == 'template_string':
            result, cursor = [([], {})], node.start_byte+1
            for child in node.named_children:
                if child.type != 'template_substitution':
                    continue
                result = merge(result,[([decode(data[cursor:child.start_byte])],{})])
                if len(child.named_children) != 1:
                    return []
                result = merge(result,expand(child.named_children[0],limit,depth+1,seen))
                cursor = child.end_byte
            return merge(result,[([decode(data[cursor:node.end_byte-1])],{})])
        if node.type == 'call_expression':
            fn, args = node.child_by_field_name('function'), node.child_by_field_name('arguments')
            if fn is not None and fn.type == 'member_expression' and name(fn.child_by_field_name('property'),data) == 'trim' and args is not None and not args.named_children:
                owner = fn.child_by_field_name('object')
                if owner is not None and owner.type == 'template_string':
                    choices = expand(owner,limit,depth+1,seen)
                    if any(not isinstance(piece, str) for parts,_ in choices for piece in parts):
                        choices = [(parts,conditions) for parts,conditions in choices
                                   if any(not isinstance(piece, str) for piece in parts) or not ''.join(parts).endswith(' ')]
                    return choices
            target = resolve(fn) if fn is not None and fn.type == 'identifier' else None
            returns = pure_returns(target)
            if returns:
                # A numeric formatter can return an empty fallback for unknown
                # values. Preserve its result as one opaque slot.
                formatter = any(x.type == 'member_expression' and name(x.child_by_field_name('property'),data) == 'toLocaleString' for x in walk(target))
                empty_branch = any(x.type == 'ternary_expression' and any(
                    (literal(x.child_by_field_name(field),data) or (None,))[0] == ''
                    for field in ('consequence','alternative')) for x in walk(target))
                if formatter and empty_branch:
                    return [([node], {})]
                # Locale lookup functions are not pure-return value maps; handle
                # only the verified fallback argument for a toast.* key.
                raw = data[target.start_byte:target.end_byte]
                arguments = args.named_children if args is not None else []
                if b'.settings?.language' in raw and b'.locales?.[' in raw and len(arguments) == 3:
                    key = literal(arguments[1],data)
                    if key and key[0].startswith('toast.'):
                        result = expand(arguments[2],limit,depth+1,seen)
                        table_names = re.findall(rb'\?([\w$]+):', raw)
                        for ident in walk(target):
                            if ident.type != 'identifier' or data[ident.start_byte:ident.end_byte] not in table_names:
                                continue
                            table = resolve(ident)
                            if table is None or table.type != 'object':
                                continue
                            for pair in table.named_children:
                                if pair.type == 'pair' and name(pair.child_by_field_name('key'),data) == key[0]:
                                    result.extend(expand(pair.child_by_field_name('value'),limit,depth+1,seen))
                        return result if len(result) <= MAX_VARIANTS else []
                result = []
                params = target.child_by_field_name('parameters')
                single = target.child_by_field_name('parameter')
                param_names = [name(x,data) for x in params.named_children] if params is not None else ([name(single,data)] if single is not None and single.type == 'identifier' else [])
                for ret in returns:
                    condition = ret.child_by_field_name('condition') if ret.type == 'ternary_expression' else None
                    condition_name = name(condition,data) if condition is not None and condition.type == 'identifier' else ''
                    if condition_name in param_names and param_names.index(condition_name) < len(arguments):
                        raw_arg = data[arguments[param_names.index(condition_name)].start_byte:arguments[param_names.index(condition_name)].end_byte]
                        if raw_arg in (b'!0',b'true',b'!1',b'false'):
                            branch = 'consequence' if raw_arg in (b'!0',b'true') else 'alternative'
                            ret = ret.child_by_field_name(branch)
                        else:
                            branch_values = [expand(ret.child_by_field_name(k),limit,depth+1,seen) for k in ('consequence','alternative')]
                            if any(not isinstance(piece, str) for branch in branch_values for parts,_ in branch for piece in parts):
                                result.append(([None], {}))
                                continue
                    result.extend(expand(ret,limit,depth+1,seen))
                if result and len(result) <= MAX_VARIANTS:
                    return result
        return [([node], {})]

    def emit(node, at):
        for parts, _ in expand(node,at):
            text, slots = [], []
            for part in parts:
                if not isinstance(part, str):
                    token = '{%d}' % len(slots);slots.append(token);text.append(token)
                else:
                    text.append(part)
            value = ''.join(text).strip()
            fixed = re.sub(r'\{\d+\}', '', value)
            if (len(value.strip()) < 4 or re.search(r' {2,}|\s[,.;]|\bon on\b',value)
                    or (len(slots) == 1 and value.startswith('{0} ') and len(fixed.strip()) < 24)
                    or value.rstrip().endswith(':')):
                continue
            if slots and observe:
                observe(value, [p for p in parts if not isinstance(p, str)])
            record(dest,value,f'{screen} • indirect notification',f'renderer/{screen}/indirect notification',tuple(slots),2,preserve_existing=True)

    def fields(obj):
        return {name(p.child_by_field_name('key'),data):p.child_by_field_name('value') for p in obj.named_children
                if p.type=='pair' and p.child_by_field_name('key') is not None}

    # Sinks: concrete notification-shaped objects supplied to calls; plain
    # state objects with unrelated title/message fields are deliberately ignored.
    for obj in nodes:
        if obj.type != 'object':
            continue
        f = fields(obj)
        if not ({'title','message'} & f.keys()) or 'type' not in f:
            continue
        if obj.parent is None or obj.parent.type != 'arguments' or obj.parent.parent is None or obj.parent.parent.type != 'call_expression':
            continue
        for field in ('title','message'):
            value = f.get(field)
            if value is not None and value.type not in ('string','template_string'):
                emit(value,obj.start_byte)

    # A release decision exposes a composed summary; collect its independently
    # proven clauses rather than a Cartesian product of incompatible outcomes.
    for obj in nodes:
        if obj.type != 'object':
            continue
        f = fields(obj)
        if not {'bailDecision','releaseStatus','releaseConditions','summary','findings'} <= f.keys():
            continue
        summary = resolve(f['summary'])
        if summary is None or summary.type != 'template_string':
            continue
        parts = [x.named_children[0] for x in summary.named_children
                 if x.type == 'template_substitution' and len(x.named_children) == 1]
        if len(parts) != 2 or parts[0].type != 'identifier' or parts[1].type != 'ternary_expression':
            continue
        for part in parts:
            emit(part, obj.start_byte)

    # Identify wrappers taking one parameter and forwarding it as the log
    # message to a lexically resolved function that pushes dayAdvanceLog.
    wrappers = set()
    for decl in nodes:
        if decl.type != 'variable_declarator':
            continue
        ident, function = decl.child_by_field_name('name'), decl.child_by_field_name('value')
        if ident is None or function is None or function.type != 'arrow_function':
            continue
        param = function.child_by_field_name('parameter')
        if param is None or param.type != 'identifier':
            continue
        body = function.child_by_field_name('body')
        if body is None or body.type != 'call_expression':
            continue
        fn, args = body.child_by_field_name('function'), body.child_by_field_name('arguments')
        target = resolve(fn)
        if target is None or not any(x.type == 'call_expression' and x.child_by_field_name('function') is not None
                and data[x.child_by_field_name('function').start_byte:x.child_by_field_name('function').end_byte].endswith(b'.dayAdvanceLog.push') for x in walk(target)):
            continue
        for obj in args.named_children if args else ():
            if obj.type == 'object' and name(fields(obj).get('message'),data) == name(param,data):
                wrappers.add(function.id)
    for call in nodes:
        if call.type != 'call_expression':
            continue
        fn, args = call.child_by_field_name('function'), call.child_by_field_name('arguments')
        target = resolve(fn)
        if target is not None and target.id in wrappers and args is not None and len(args.named_children) == 1:
            emit(args.named_children[0],call.start_byte)


BAIL_PREFIXES = (
    'Release on posted bail continued', 'Release continued',
    'Released on personal recognizance', 'Released to pre-trial supervision',
    'Released on personal recognizance, with conditions', 'Released on conditions',
    'Bail denied', 'Cash bail set {0}',
)
BAIL_SUFFIXES = tuple(subject + suffix for subject in ('Defendant', 'Client') for suffix in (
    ' remains in custody until it is posted.', ' remains held.', ' released.'))


def bail_rules(translated):
    """Select unambiguous existing translations of verified component sources."""
    values = {}
    allowed = set(BAIL_PREFIXES + BAIL_SUFFIXES + ('First appearance logged', 'First appearance logged: {0}'))
    for item, translation in translated:
        if item.source in allowed:
            values.setdefault(item.source, set()).add(translation)
    return [(source, next(iter(options))) for source, options in values.items() if len(options) == 1]


RENDERER = r'''
const bailSummaryRules = new Map(localization.bailSummaryRules || []);
function bailSummary(value) {
  if (typeof value !== 'string' || value.length > 3000 || /[\r\n]/.test(value)) return;
  let prefix = '';
  if (value.startsWith('First appearance logged: ')) {
    prefix = 'First appearance logged: ';
    value = value.slice(prefix.length);
  }
  const suffixes = ['Defendant remains in custody until it is posted.', 'Client remains in custody until it is posted.',
    'Defendant remains held.', 'Client remains held.', 'Defendant released.', 'Client released.'];
  const suffix = suffixes.find(text => value.endsWith('. ' + text));
  if (!suffix) return;
  const first = value.slice(0, -(suffix.length + 2));
  let head = bailSummaryRules.get(first);
  if (head === undefined) {
    const cash = /^Cash bail set (\$(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?)$/.exec(first);
    const rule = bailSummaryRules.get('Cash bail set {0}');
    if (!cash || rule === undefined) return;
    head = rule.replace('{0}', () => cash[1]);
  }
  const tail = bailSummaryRules.get(suffix);
  if (tail === undefined) return;
  const joiner = /[.!?。！？]$/.test(head) ? (/[。！？]$/.test(head) ? '' : ' ') : /[\u3400-\u9fff]/.test(head) ? '。' : '. ';
  const result = head + joiner + tail;
  if (!prefix) return result;
  const outer = bailSummaryRules.get('First appearance logged: {0}');
  if (outer !== undefined) return outer.replace('{0}', () => result);
  const title = bailSummaryRules.get('First appearance logged');
  return (title === undefined ? prefix : title + ': ') + result;
}
'''
