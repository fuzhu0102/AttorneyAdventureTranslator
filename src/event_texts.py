"""Bounded expansion of text proven to feed event and toast messages."""
from dataclasses import dataclass
import re

MAX_VARIANTS = 32


def collect(screen, root, data, walk, name, literal, decode, scope, record, dest):
    if screen not in ('Main game', 'TrialView'):
        return
    nodes = list(walk(root))
    bindings = {}
    functions = {}
    writes = {}
    for node in nodes:
        if node.type == 'variable_declarator':
            key, value = node.child_by_field_name('name'), node.child_by_field_name('value')
            if key is not None and key.type == 'identifier' and value is not None:
                bindings.setdefault((scope(node).id, name(key, data)), []).append(value)
        elif node.type == 'function_declaration':
            key = node.child_by_field_name('name')
            if key is not None and node.parent is not None:
                functions.setdefault((scope(node.parent).id, name(key, data)), []).append(node)
        elif node.type in ('assignment_expression','augmented_assignment_expression','update_expression'):
            key = node.child_by_field_name('left') or node.child_by_field_name('argument')
            if key is not None and key.type == 'identifier':
                writes.setdefault(scope(node).id, set()).add(name(key,data))

    def pure_return(call):
        callee = call.child_by_field_name('function')
        if callee is None or callee.type != 'identifier': return None
        ident = name(callee, data); current = scope(call)
        while current is not None:
            local = functions.get((current.id, ident), [])
            variables = bindings.get((current.id, ident), [])
            params = current.child_by_field_name('parameters') or current.child_by_field_name('parameter')
            if params is not None and any(n.type == 'identifier' and name(n,data) == ident for n in walk(params)): return None
            if variables or len(local) > 1 or ident in writes.get(current.id, ()): return None
            if local:
                fn = local[0]; body = fn.child_by_field_name('body')
                params = fn.child_by_field_name('parameters')
                if params is None or any(p.type != 'identifier' for p in params.named_children): return None
                if body is None or len(body.named_children) != 1 or body.named_children[0].type != 'return_statement': return None
                ret = body.named_children[0]
                if len(ret.named_children) != 1: return None
                result = ret.named_children[0]
                for part in walk(result):
                    if part.type in ('assignment_expression','augmented_assignment_expression','update_expression','new_expression','await_expression','yield_expression'): return None
                    if part.type == 'call_expression':
                        f = part.child_by_field_name('function')
                        if f is None or data[f.start_byte:f.end_byte] != b'Math.abs': return None
                return result if result.type in ('template_string','ternary_expression','string') else None
            current = scope(current.parent) if current.parent is not None else None
        return None

    def binding(node):
        current = scope(node)
        while current is not None:
            matches = bindings.get((current.id, name(node, data)), [])
            if matches:
                return matches[0] if len(matches) == 1 else None
            current = scope(current.parent) if current.parent is not None else None
        return None

    def merge(a, b):
        out = []
        for left, lc in a:
            for right, rc in b:
                if any(k in lc and lc[k] != v for k, v in rc.items()):
                    continue
                out.append((left + right, lc | rc))
                if len(out) > MAX_VARIANTS:
                    return []
        return out

    def expand(node, depth=0, seen=frozenset()):
        if node is None or depth > 8 or node.id in seen:
            return [([None], {})]
        seen = seen | {node.id}
        if node.type == 'string':
            val = literal(node, data)
            return [([val[0]], {})] if val else []
        if node.type == 'identifier':
            value = binding(node)
            if value is not None and value.type == 'ternary_expression':
                return expand(value, depth + 1, seen)
            return [([None], {})]
        if node.type == 'ternary_expression':
            cond = node.child_by_field_name('condition')
            if cond is None:
                return []
            identity = data[cond.start_byte:cond.end_byte]
            result = []
            for choice, field in enumerate(('consequence', 'alternative')):
                for parts, conditions in expand(node.child_by_field_name(field), depth + 1, seen):
                    if identity not in conditions or conditions[identity] == choice:
                        result.append((parts, conditions | {identity: choice}))
            return result if len(result) <= MAX_VARIANTS else []
        if node.type == 'template_string':
            result, cursor = [([], {})], node.start_byte + 1
            for sub in node.named_children:
                if sub.type != 'template_substitution':
                    continue
                result = merge(result, [([decode(data[cursor:sub.start_byte])], {})])
                if len(sub.named_children) != 1:
                    return []
                result = merge(result, expand(sub.named_children[0], depth + 1, seen))
                cursor = sub.end_byte
            return merge(result, [([decode(data[cursor:node.end_byte-1])], {})])
        return [([None], {})]

    def emit(node, label):
        for parts, _ in expand(node):
            text, tokens = [], []
            for part in parts:
                if part is None:
                    token = '{%d}' % len(tokens); tokens.append(token); text.append(token)
                else:
                    text.append(part)
            source = ''.join(text).strip()
            if not tokens and not source.strip():
                continue
            record(dest, source, f'{screen} • {label}', f'renderer/{screen}/{label}', tuple(tokens), 2, preserve_existing=True)

    # Recognize a helper only if its own second parameter is written to a
    # dayAdvanceLog.push event. Calls are resolved lexically, including shadows.
    log_helpers = set()
    for declaration in nodes:
        if declaration.type != 'variable_declarator':
            continue
        ident, fn = declaration.child_by_field_name('name'), declaration.child_by_field_name('value')
        if ident is None or ident.type != 'identifier' or fn is None or fn.type != 'arrow_function':
            continue
        params = fn.child_by_field_name('parameters')
        if params is None or len(params.named_children) < 2 or any(p.type != 'identifier' for p in params.named_children):
            continue
        first, second = (name(p, data) for p in params.named_children[:2])
        for call in walk(fn):
            if call.type != 'call_expression':
                continue
            owner = call.parent
            while owner is not None and owner.type not in ('arrow_function', 'function_declaration', 'function_expression'):
                owner = owner.parent
            if owner is None or owner.id != fn.id:
                continue
            callee, args = call.child_by_field_name('function'), call.child_by_field_name('arguments')
            if callee is None or callee.type != 'member_expression' or args is None or len(args.named_children) != 1:
                continue
            target = callee.child_by_field_name('object')
            if name(callee.child_by_field_name('property'), data) != 'push' or target is None or target.type != 'member_expression' or name(target.child_by_field_name('property'), data) != 'dayAdvanceLog':
                continue
            obj = args.named_children[0]
            if obj.type != 'object':
                continue
            fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                      for p in obj.named_children if p.type == 'pair' and p.child_by_field_name('key') is not None}
            if {'id', 'date', 'type', 'message'} <= fields.keys() and name(fields['type'], data) == first and name(fields['message'], data) == second:
                log_helpers.add(fn.id)

    other_shadows = {}
    if log_helpers:
        for candidate in nodes:
            if candidate.type == 'function_declaration':
                declared = candidate.child_by_field_name('name')
                if declared is not None and candidate.parent is not None:
                    other_shadows.setdefault(scope(candidate.parent).id, set()).add(name(declared, data))
            elif candidate.type in ('assignment_expression', 'augmented_assignment_expression'):
                declared = candidate.child_by_field_name('left')
                if declared is not None and declared.type == 'identifier':
                    other_shadows.setdefault(scope(candidate).id, set()).add(name(declared, data))
            elif candidate.type == 'variable_declarator':
                declared = candidate.child_by_field_name('name')
                if declared is not None and declared.type != 'identifier':
                    other_shadows.setdefault(scope(candidate).id, set()).update(
                        name(n, data) for n in walk(declared) if n.type == 'identifier')

    def parameter_shadows(call, declaration):
        current = scope(call)
        declaring_scope = scope(declaration)
        identifier = name(call.child_by_field_name('function'), data)
        while current is not None and current.id != declaring_scope.id:
            if identifier in other_shadows.get(current.id, ()):
                return True
            if current.type in ('arrow_function', 'function_declaration', 'function_expression'):
                params = current.child_by_field_name('parameters') or current.child_by_field_name('parameter')
                if params is not None and any(n.type == 'identifier' and name(n, data) == identifier for n in walk(params)):
                    return True
            if current.type == 'catch_clause':
                param = current.child_by_field_name('parameter')
                if param is not None and any(n.type == 'identifier' and name(n, data) == identifier for n in walk(param)):
                    return True
            current = scope(current.parent) if current.parent is not None else None
        return current is None or identifier in other_shadows.get(declaring_scope.id, ())

    if screen == 'Main game' and log_helpers:
        for call in nodes:
            if call.type != 'call_expression':
                continue
            callee, args = call.child_by_field_name('function'), call.child_by_field_name('arguments')
            if callee is None or callee.type != 'identifier' or args is None or len(args.named_children) < 2:
                continue
            fn = binding(callee)
            if fn is not None and fn.id in log_helpers and not parameter_shadows(call, fn.parent):
                emit(args.named_children[1], 'event message')

    for obj in nodes:
        if obj.type != 'object':
            continue
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                  for p in obj.named_children if p.type == 'pair' and p.child_by_field_name('key') is not None}
        if screen == 'Main game' and name(fields.get('type'), data) == 'communication' and fields.get('message') is not None:
            message_value = literal(fields['message'], data)
            if message_value == ('{0} ({1}h)', ('{0}', '{1}')):
                record(dest, message_value[0], 'Main game • communication duration • description and hours',
                       'renderer/Main game/communication duration', message_value[1], 2, preserve_existing=True)
        if screen == 'Main game' and {'caseId','event','description'} <= fields.keys():
            event = literal(fields['event'], data) if fields['event'] is not None else None
            desc = fields['description']
            if event and not event[1] and desc is not None and desc.type == 'call_expression':
                returned = pure_return(desc)
                if returned is not None: emit(returned, 'event message')
        if screen == 'Main game' and set(fields) == {'lines'}:
            call = fields['lines']
            fn = call.child_by_field_name('function') if call is not None and call.type == 'call_expression' else None
            args = call.child_by_field_name('arguments') if call is not None and call.type == 'call_expression' else None
            if fn is not None and fn.type == 'member_expression' and name(fn.child_by_field_name('property'),data) == 'map' and args is not None and len(args.named_children) == 1:
                callback = args.named_children[0]
                body = callback.child_by_field_name('body') if callback.type == 'arrow_function' else None
                params = callback.child_by_field_name('parameters') or callback.child_by_field_name('parameter')
                parameters = params.named_children if params is not None and params.type == 'formal_parameters' else [params] if params is not None else []
                param = name(parameters[0],data) if len(parameters) == 1 and parameters[0].type == 'identifier' else ''
                properties = set()
                if body is not None:
                    for member in walk(body):
                        if member.type != 'member_expression': continue
                        owner, prop = member.child_by_field_name('object'), member.child_by_field_name('property')
                        if owner is not None and owner.type == 'identifier' and name(owner,data) == param:
                            properties.add(name(prop,data))
                action_args = obj.parent
                action = action_args.parent if action_args is not None and action_args.type == 'arguments' else None
                action_name = action.child_by_field_name('function') if action is not None and action.type == 'call_expression' else None
                dispatch_args = action.parent if action is not None else None
                dispatch = dispatch_args.parent if dispatch_args is not None and dispatch_args.type == 'arguments' else None
                dispatch_fn = dispatch.child_by_field_name('function') if dispatch is not None and dispatch.type == 'call_expression' else None
                alias = name(action_name,data) if action_name is not None and action_name.type == 'identifier' else ''
                verified_sink = bool(alias and dispatch_fn is not None and dispatch_fn.type == 'member_expression' and name(dispatch_fn.child_by_field_name('property'),data) == 'dispatch' and
                    re.search(rb'\breportMoneyMovements:'+re.escape(alias.encode())+rb'\b',data) and
                    re.search(rb'reportMoneyMovements:\([^)]*\)=>\{[^{}]{0,500}\.payload\.lines\)[^{}]{0,100}\.entries\.push\(\{[^{}]{0,300}message:',data))
                if verified_sink and param and {'amountUSD','description'} <= properties and body is not None and body.type == 'template_string':
                    emit(body, 'event message')
        if 'message' in fields and ('type' in fields and ('id' in fields or 'title' in fields or 'caseId' in fields)):
            message, kind = fields['message'], fields['type']
            kind_raw = data[kind.start_byte:kind.end_byte] if kind is not None else b''
            if message is not None and message.type != 'identifier':
                emit(message, 'event message')
            elif message is not None and message.type == 'identifier' and b'planner_' in kind_raw:
                current = obj
                while current is not None and current.type not in ('arrow_function', 'function_declaration', 'function_expression'):
                    current = current.parent
                if current is None:
                    continue
                for sw in walk(current):
                    if sw.type != 'switch_statement':
                        continue
                    for item in walk(sw):
                        if item.type == 'assignment_expression' and name(item.child_by_field_name('left'), data) == name(message, data):
                            emit(item.child_by_field_name('right'), 'planner outcome')
                        elif item.type == 'augmented_assignment_expression' and name(item.child_by_field_name('left'), data) == name(message, data):
                            call = item.child_by_field_name('right')
                            callee = call.child_by_field_name('function') if call is not None and call.type == 'call_expression' else None
                            function = binding(callee) if callee is not None and callee.type == 'identifier' else None
                            if function is not None and function.type == 'arrow_function':
                                for part in walk(function):
                                    if part.type == 'return_statement' and len(part.named_children) == 1:
                                        returned = part.named_children[0]
                                        for candidate in walk(returned):
                                            if candidate.type == 'template_string' and data[candidate.start_byte:candidate.end_byte].startswith(b'` '):
                                                emit(candidate, 'planner suffix')
        if screen == 'Main game' and name(fields.get('id'), data) == 'review-referrals' and 'detail' in fields:
            emit(fields['detail'], 'referral summary')
