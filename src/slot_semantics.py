"""Conservative, bounded descriptions of static template substitution slots."""
import re

_TOKEN = re.compile(r'\{(\d+)\}')
_FUNCTIONS = {'program', 'arrow_function', 'function_declaration', 'function_expression', 'method_definition'}
_FIELDS = {
    'caseNumber': 'case number', 'caseId': 'case identifier', 'hearingType': 'hearing type',
    'clientName': 'client name', 'defendantName': 'defendant name',
    'victimName': 'victim name', 'witnessName': 'witness name',
    'attorneyName': 'attorney name', 'prosecutorName': 'prosecutor name',
    'judgeName': 'judge name', 'jaName': 'judicial assistant name',
    'defendantFirstName': 'defendant first name', 'defendantLastName': 'defendant last name',
    'checkingBalanceUSD': 'checking account balance in dollars',
    'ioLtaAccountBalanceUSD': 'client trust account balance in dollars',
    'outstandingBalance': 'outstanding balance', 'loanBalance': 'loan balance',
    'amountUSD': 'amount in dollars', 'bailAmount': 'bail amount',
    'baseCharge': 'criminal charge', 'offeredCharges': 'criminal charges',
    'date': 'date', 'dueDate': 'due date', 'arrestDate': 'arrest date',
    'docketDate': 'court date', 'hearingDate': 'hearing date', 'depositionDate': 'deposition date',
    'expiresOn': 'expiration date', 'daysRemaining': 'number of days remaining',
    'daysAway': 'number of days', 'hoursLate': 'number of hours late',
    'overcrowdingPercent': 'percentage', 'probationLength': 'probation duration',
    'guiltyVotes': 'number of guilty votes', 'notGuiltyVotes': 'number of not-guilty votes',
    'totalStrength': 'total strength', 'thresholdApplied': 'applicable threshold',
    'expectedGuiltyVotes': 'expected number of guilty votes',
    'expectedNotGuiltyVotes': 'expected number of not-guilty votes',
    'standardOfReview': 'standard of review', 'priority': 'priority level',
    'consecutiveWins': 'number of consecutive wins',
    'hoursElapsed': 'number of hours elapsed', 'incidentNumber': 'incident identifier',
    'referringAgency': 'name of referring agency', 'casesHandled': 'number of cases handled',
    'objectionsSustained': 'number of objections sustained',
    'firstCustodyDeadline': 'earliest custody deadline', 'slotNumber': 'slot number',
    'daysOutstanding': 'number of days outstanding', 'instalmentsRemaining': 'number of instalments remaining',
    'note': 'note',
}
# Suffixes express a unit and state without inventing an owner or item type.
_FIELD_SUFFIXES = {
    'HoursElapsed': 'number of hours elapsed',
    'DaysOutstanding': 'number of days outstanding',
    'InstalmentsRemaining': 'number of instalments remaining',
    'InstallmentsRemaining': 'number of installments remaining',
}

_COUNT_NOUNS = {
    'lead': ('leads', 'leads'), 'suspect': ('suspects', 'suspects'),
    'referral': ('referrals', 'referrals'), 'witness': ('witnesses', 'witnesses'),
    'juror': ('jurors', 'jurors'), 'charge': ('charges', 'criminal charges'),
    'count': ('counts', 'criminal charges'), 'case': ('cases', 'cases'),
    'exhibit': ('exhibits', 'exhibits'), 'motion': ('motions', 'motions'),
    'item': ('items', 'items'), 'document': ('documents', 'documents'),
}

_ROLES = {'defendant': 'defendant name', 'client': 'client name', 'victim': 'victim name',
          'witness': 'witness name', 'judge': 'judge name', 'prosecutor': 'prosecutor name',
          'attorney': 'attorney name', 'suspect': 'suspect name', 'officer': 'officer name',
          'detective': 'detective name', 'expert': 'expert name'}


def _owner(node):
    while node is not None and node.type not in _FUNCTIONS:
        node = node.parent
    return node


def charge_formatter_export(root, data, walk, name, literal):
    """Find a uniquely exported display formatter tied to the verified charge table."""
    import charge_patch
    if not charge_patch.catalog(root, data, walk, name, literal): return set()
    tables = []
    nodes = list(walk(root))
    for node in nodes:
        if node.type != 'variable_declarator': continue
        ident, obj = node.child_by_field_name('name'), node.child_by_field_name('value')
        if ident is None or ident.type != 'identifier' or obj is None or obj.type != 'object': continue
        text = data[obj.start_byte:obj.end_byte]
        if b'possession_controlled_substance' in text and b'altNames' in text and b'dui' in text:
            tables.append(name(ident, data))
    if len(tables) != 1: return set()
    table = re.escape(tables[0]); funcs = set()
    for node in nodes:
        if node.type != 'variable_declarator': continue
        ident, fn = node.child_by_field_name('name'), node.child_by_field_name('value')
        if ident is None or fn is None or fn.type != 'arrow_function': continue
        params = fn.child_by_field_name('parameters') or fn.child_by_field_name('parameter')
        p = [x for x in walk(params) if x.type == 'identifier'] if params else []
        if len(p) != 1: continue
        arg = re.escape(name(p[0], data)); text = data[fn.start_byte:fn.end_byte].decode('utf8')
        if (re.search(table + r'\[' + arg + r'\]\?\.name', text)
                and '.replace(/_/g," ")' in text and 'return' in text):
            funcs.add(name(ident, data))
    if len(funcs) != 1: return set()
    exports = {name(n.child_by_field_name('alias') or n.child_by_field_name('name'), data)
               for n in nodes if n.type == 'export_specifier' and name(n.child_by_field_name('name'), data) in funcs}
    return exports if len(exports) == 1 else set()


def collect(screen, root, data, walk, name, literal, decode, evidence, charge_import=None):
    nodes = list(walk(root))
    charge_aliases = set()
    if charge_import:
        filename, exports = charge_import
        for statement in root.named_children:
            if statement.type != 'import_statement': continue
            source = statement.child_by_field_name('source')
            if source is None or literal(source, data) != ('./' + filename, ()): continue
            for node in walk(statement):
                if node.type == 'import_specifier' and name(node.child_by_field_name('name'), data) in exports:
                    charge_aliases.add(name(node.child_by_field_name('alias') or node.child_by_field_name('name'), data))
    bindings, unsafe = {}, set()
    for node in nodes:
        if node.type not in {'variable_declarator', 'function_declaration', 'assignment_expression', 'augmented_assignment_expression', 'update_expression'}:
            continue
        scope = _owner(node)
        if scope is None:
            continue
        if node.type == 'variable_declarator':
            key = node.child_by_field_name('name'); value = node.child_by_field_name('value')
            if key is not None and key.type == 'identifier':
                k = (scope.id, name(key, data))
                if k in bindings: unsafe.add(k)
                bindings[k] = value
        elif node.type == 'function_declaration':
            key = node.child_by_field_name('name')
            parent = _owner(node.parent)
            if key is not None and parent is not None:
                k = (parent.id, name(key, data))
                if k in bindings: unsafe.add(k)
                bindings[k] = node
        elif node.type in {'assignment_expression', 'augmented_assignment_expression', 'update_expression'}:
            target = node.child_by_field_name('left') or node.child_by_field_name('argument')
            if target is not None and target.type == 'identifier':
                unsafe.add((scope.id, name(target, data)))
    # Function parameters shadow declarations in enclosing functions.
    params = {}
    for node in nodes:
        if node.type not in _FUNCTIONS or node.type == 'program': continue
        p = node.child_by_field_name('parameters') or node.child_by_field_name('parameter')
        if p is not None:
            params[node.id] = {name(x, data) for x in walk(p) if x.type == 'identifier'}

    def binding(node):
        ident = name(node, data); scope = _owner(node)
        while scope is not None:
            if ident in params.get(scope.id, set()): return None
            key = (scope.id, ident)
            if key in unsafe: return None
            if key in bindings:
                value = bindings[key]
                if value is None: return None
                if value.type != 'function_declaration':
                    declaration = value.parent
                    block = declaration.parent if declaration is not None else None
                    while block is not None and block.type not in {'statement_block', 'program'}:
                        block = block.parent
                    if block is None or not (block.start_byte <= node.start_byte < block.end_byte):
                        return None
                    if declaration.start_byte >= node.start_byte: return None
                return value
            scope = _owner(scope.parent)
        return None

    def raw(node):
        return data[node.start_byte:node.end_byte].decode('utf-8', 'replace') if node else ''

    def collection_member_role(node):
        def collection_kind(value, depth=0):
            if value is None or depth > 3: return None
            if value.type == 'parenthesized_expression' and len(value.named_children) == 1:
                return collection_kind(value.named_children[0], depth+1)
            if value.type == 'identifier': return collection_kind(binding(value), depth+1)
            if value.type == 'member_expression':
                return {'retainedClients': 'client name', 'experts': 'expert name'}.get(name(value.child_by_field_name('property'), data))
            if value.type == 'binary_expression' and name(value.child_by_field_name('operator'), data) in {'??', '||'}:
                right = value.child_by_field_name('right')
                if right is not None and right.type == 'array' and not right.named_children:
                    return collection_kind(value.child_by_field_name('left'), depth+1)
            return None
        ident = name(node, data)
        block = node.parent
        while block is not None and block.type != 'program':
            if block.type == 'statement_block':
                declarations = []
                for child in block.named_children:
                    if child.type not in {'lexical_declaration', 'variable_declaration'}: continue
                    for declaration in child.named_children:
                        if declaration.type == 'variable_declarator' and name(declaration.child_by_field_name('name'), data) == ident:
                            declarations.append(declaration)
                if declarations:
                    if len(declarations) != 1 or declarations[0].start_byte >= node.start_byte: return False
                    for item in walk(block):
                        if item.type not in {'assignment_expression', 'augmented_assignment_expression', 'update_expression'}: continue
                        target = item.child_by_field_name('left') or item.child_by_field_name('argument')
                        if target is not None and target.type == 'identifier' and name(target, data) == ident: return False
                    origin = declarations[0].child_by_field_name('value')
                    if origin is None or origin.type != 'call_expression': return False
                    callee = origin.child_by_field_name('function')
                    if callee is None or callee.type != 'member_expression' or name(callee.child_by_field_name('property'), data) != 'find': return False
                    return collection_kind(callee.child_by_field_name('object'))
            if block.type in _FUNCTIONS and block.type != 'statement_block': break
            block = block.parent
        return False

    # Mark writes performed in nested closures against the enclosing declaration.
    for node in nodes:
        if node.type not in {'assignment_expression', 'augmented_assignment_expression', 'update_expression'}:
            continue
        target = node.child_by_field_name('left') or node.child_by_field_name('argument')
        if target is None or target.type != 'identifier': continue
        ident = name(target, data); scope = _owner(node)
        while scope is not None:
            key = (scope.id, ident)
            if ident in params.get(scope.id, set()):
                unsafe.add(key); break
            if key in bindings:
                unsafe.add(key); break
            scope = _owner(scope.parent)

    def dollar_formatter(node):
        if node is None or node.type not in {'function_declaration', 'arrow_function', 'function_expression'}: return False
        body = node.child_by_field_name('body')
        if body is None: return False
        text = re.sub(r'\s+', '', raw(body))
        # Require a single return of the argument, formatted as USD; no name assumptions.
        p = node.child_by_field_name('parameters') or node.child_by_field_name('parameter')
        identifiers = [x for x in walk(p) if x.type == 'identifier'] if p else []
        if len(identifiers) != 1: return False
        arg = re.escape(name(identifiers[0], data))
        expression = arg + r'\.toLocaleString\(["\']en-US["\'],\{style:["\']currency["\'],currency:["\']USD["\'](?:,maximumFractionDigits:' + arg + r'>=1e3\?0:2)?\}\)'
        return bool(re.fullmatch(r'(?:\{return' + expression + r';?\}|' + expression + r')', text))

    def mitigation_values(node):
        obj = node.child_by_field_name('object')
        if obj is None or obj.type != 'identifier':
            return False
        objname = name(obj, data)
        container = node.parent
        while container is not None and container.end_byte - container.start_byte <= 3500:
            found = set()
            for part in walk(container):
                if part.type != 'member_expression':
                    continue
                owner = part.child_by_field_name('object')
                if owner is not None and owner.type == 'identifier' and name(owner, data) == objname:
                    found.add(name(part.child_by_field_name('property'), data))
            if {'grounds', 'totalStrength', 'thresholdApplied', 'additionalReductionPct', 'granted'} <= found:
                return True
            container = container.parent
        return False

    same_scope_index = {}
    for candidate in nodes:
        if candidate.type not in {'pair', 'pair_pattern'}: continue
        value = candidate.child_by_field_name('value')
        scope = _owner(candidate)
        if value is not None and value.type == 'identifier' and scope is not None:
            key = (scope.id, name(value,data))
            same_scope_index.setdefault(key,[]).append((candidate.type,name(candidate.child_by_field_name('key'),data),value))

    def same_scope_fields(node):
        if node is None or node.type != 'identifier': return set()
        scope = _owner(node)
        if scope is None or (scope.id,name(node,data)) in unsafe: return set()
        target = binding(node)
        return {(kind,field) for kind,field,value in same_scope_index.get((scope.id,name(node,data)),())
                if kind == 'pair_pattern' or (target is None and binding(value) is None) or
                (target is not None and binding(value) is not None and binding(value).id == target.id)}

    def record_case_id(node, ident):
        current = node.parent
        while current is not None and current.type not in _FUNCTIONS:
            if current.type == 'pair' and name(current.child_by_field_name('key'),data) in {'message','description','text'}:
                record=current.parent
                if record is None or record.type != 'object': return False
                matches=[part.child_by_field_name('value') for part in record.named_children
                         if part.type=='pair' and name(part.child_by_field_name('key'),data)=='caseId']
                if len(matches)!=1 or matches[0] is None or matches[0].type!='identifier' or name(matches[0],data)!=name(ident,data): return False
                scope=_owner(ident)
                if scope is None or (_owner(matches[0]) != scope) or (scope.id,name(ident,data)) in unsafe: return False
                a,b=binding(ident),binding(matches[0])
                return (a is None and b is None) or (a is not None and b is not None and a.id==b.id)
            current=current.parent
        return False

    named_calls, identifier_refs = {}, {}
    for candidate in nodes:
        if candidate.type == 'identifier': identifier_refs.setdefault(name(candidate,data),[]).append(candidate)
        if candidate.type != 'call_expression': continue
        fn = candidate.child_by_field_name('function')
        if fn is not None and fn.type == 'identifier': named_calls.setdefault(name(fn,data),[]).append(candidate)

    def parameter_meaning(node, depth):
        scope = _owner(node)
        if scope is None or scope.type not in {'arrow_function','function_declaration','function_expression'}: return None
        params_node = scope.child_by_field_name('parameters') or scope.child_by_field_name('parameter')
        if params_node is None: return None
        parameters = params_node.named_children if params_node.type == 'formal_parameters' else [params_node]
        if any(p.type != 'identifier' for p in parameters): return None
        positions = [i for i,p in enumerate(parameters) if name(p,data)==name(node,data)]
        if len(positions)!=1: return None
        declaration = scope.parent
        if declaration is None or declaration.type != 'variable_declarator': return None
        ident=declaration.child_by_field_name('name')
        if ident is None or ident.type != 'identifier': return None
        calls=named_calls.get(name(ident,data),[])
        if len(calls)!=1: return None
        call=calls[0]; fn=call.child_by_field_name('function'); args=call.child_by_field_name('arguments')
        for ref in identifier_refs.get(name(ident,data),[]):
            if ref.id == ident.id or ref.id == fn.id: continue
            if ref.parent is not None and ref.parent.type == 'export_specifier':
                alias = ref.parent.child_by_field_name('alias')
                if alias is not None and alias.id == ref.id: continue
            resolved=binding(ref)
            if resolved is not None and resolved.id == scope.id: return None
        if binding(fn) is None or binding(fn).id != scope.id or args is None or positions[0]>=len(args.named_children): return None
        return infer(args.named_children[positions[0]],depth+1)

    written_members = {raw(target) for n in nodes
                       if n.type in {'assignment_expression','augmented_assignment_expression','update_expression'}
                       for target in [n.child_by_field_name('left') or n.child_by_field_name('argument')]
                       if target is not None and target.type in {'member_expression','subscript_expression'}}

    def counted_phrase(node):
        """Recognize a singular/plural phrase driven by the same stable length."""
        condition = node.child_by_field_name('condition')
        yes, no = node.child_by_field_name('consequence'), node.child_by_field_name('alternative')
        if condition is None or condition.type != 'binary_expression' or yes is None or no is None:
            return None
        op = name(condition.child_by_field_name('operator'), data)
        left, right = condition.child_by_field_name('left'), condition.child_by_field_name('right')
        if op not in ('===', '==', '!==', '!=') or left is None or right is None:
            return None
        if raw(left) == '1': left, right = right, left
        if raw(right) != '1' or left.type != 'member_expression' or name(left.child_by_field_name('property'), data) != 'length':
            return None
        if raw(left) in written_members: return None
        owner = left.child_by_field_name('object')
        if owner is None or owner.type != 'identifier': return None
        scope = _owner(owner)
        if scope is None or (scope.id, name(owner,data)) in unsafe: return None
        singular, plural = (yes,no) if op in ('===','==') else (no,yes)
        if singular.type != 'string' or plural.type != 'template_string': return None
        one = literal(singular,data); many = literal(plural,data)
        if one is None or many is None or one[1] or len(many[1]) != 1: return None
        match = re.fullmatch(r'(?:one|1) (' + '|'.join(_COUNT_NOUNS) + r')',one[0],re.I)
        if not match: return None
        noun = match.group(1).lower()
        if many[0].lower() != '{0} '+_COUNT_NOUNS[noun][0]: return None
        substitutions = [x.named_children[0] for x in plural.named_children if x.type == 'template_substitution' and len(x.named_children)==1]
        if len(substitutions)!=1 or substitutions[0].type != 'member_expression': return None
        other = substitutions[0]
        if raw(other) != raw(left) or _owner(other).id != scope.id: return None
        return 'complete quantity phrase stating the number of '+_COUNT_NOUNS[noun][1]

    def trimmed_length(node):
        if node is None or node.type != 'member_expression' or name(node.child_by_field_name('property'),data) != 'length': return False
        call = node.child_by_field_name('object')
        if call is None or call.type != 'call_expression': return False
        fn, args = call.child_by_field_name('function'), call.child_by_field_name('arguments')
        if fn is None or fn.type != 'member_expression' or name(fn.child_by_field_name('property'),data) != 'trim' or args is None or args.named_children: return False
        obj = fn.child_by_field_name('object')
        if obj is None or obj.type != 'identifier': return False
        scope = _owner(obj)
        return scope is not None and (scope.id,name(obj,data)) not in unsafe

    # A comparison is useful only within the exact function scope; reject
    # side-effecting expressions, writes, and competing threshold directions.
    trim_thresholds = {}
    for candidate in nodes:
        if candidate.type != 'binary_expression': continue
        left,right=candidate.child_by_field_name('left'),candidate.child_by_field_name('right')
        op=name(candidate.child_by_field_name('operator'),data)
        if left is None or right is None or op not in ('>=','<='): continue
        if trimmed_length(right):
            left,right=right,left
            op={'>=':'<=','<=':'>='}[op]
        if not trimmed_length(left) or right.type not in {'identifier','member_expression','number'}: continue
        scope=_owner(candidate)
        if scope is None or _owner(left) != scope or _owner(right) != scope: continue
        if any((_owner(n).id,name(n,data)) in unsafe for n in walk(right) if n.type=='identifier'): continue
        if right.type == 'member_expression' and raw(right) in written_members: continue
        key=(scope.id,raw(left),raw(right))
        trim_thresholds.setdefault(key,set()).add('minimum required character count' if op == '>=' else 'maximum allowed character count')

    def infer(node, depth=0):
        if node is None or depth > 6: return None
        kind = node.type
        if kind == 'template_string':
            caption = raw(node)
            pattern = (r'^`State v\. \$\{(?P<case>[A-Za-z_$][\w$]*)\.defendant\?\.name\?\?[\"\']the defendant[\"\']\}'
                       r'\$\{(?P=case)\.caseNumber\?` \(\$\{(?P=case)\.caseNumber\}\)`:[\"\'][\"\']\}`$')
            if re.fullmatch(pattern, caption): return 'case caption containing defendant name and optional case number, not a person name or date'
            return None
        if kind == 'parenthesized_expression':
            return infer(node.named_children[0], depth+1) if len(node.named_children)==1 else None
        if kind == 'identifier':
            val = binding(node)
            inferred = infer(val, depth+1) if val is not None and val.id != node.id else None
            if inferred: return inferred
            inferred = parameter_meaning(node,depth)
            if inferred: return inferred
            fields = same_scope_fields(node)
            if {('pair','date'), ('pair','hearingDate')} <= fields and val is not None: return 'hearing date'
            if {('pair_pattern','incarcerationMonths'), ('pair','incarcerationMonths')} <= fields:
                return 'number of months of incarceration'
            return None
        if kind == 'member_expression':
            field = name(node.child_by_field_name('property'), data)
            if field == 'length':
                if trimmed_length(node): return 'character count after trimming whitespace'
                collection = node.child_by_field_name('object')
                # Only explicit collection properties identify what is counted.
                if collection is not None and collection.type == 'member_expression':
                    kind = {'charges':'charges', 'offeredCharges':'criminal charges',
                            'witnesses':'witnesses', 'jurors':'jurors', 'exhibits':'exhibits',
                            'motions':'motions', 'documents':'documents', 'referrals':'referrals'}.get(
                                name(collection.child_by_field_name('property'), data))
                    if kind: return 'number of '+kind+' in this collection'
                return 'length or total quantity'
            if field in {'totalStrength', 'thresholdApplied'} and mitigation_values(node):
                return ('combined strength of mitigation grounds' if field == 'totalStrength'
                        else 'threshold applied to mitigation grounds')
            if field in _FIELDS: return _FIELDS[field]
            for suffix, meaning in _FIELD_SUFFIXES.items():
                if field.endswith(suffix) and len(field) > len(suffix): return meaning
            obj = node.child_by_field_name('object')
            if field == 'name' and obj is not None and obj.type == 'member_expression':
                return _ROLES.get(name(obj.child_by_field_name('property'), data))
            if field == 'name' and obj is not None and obj.type == 'identifier':
                role = collection_member_role(obj)
                if role: return role
                origin = binding(obj)
                if origin is not None and origin.type == 'member_expression':
                    role = _ROLES.get(name(origin.child_by_field_name('property'), data))
                    if role: return role
                if origin is not None and origin.type == 'call_expression':
                    callee = origin.child_by_field_name('function')
                    if callee is not None and callee.type == 'member_expression' and name(callee.child_by_field_name('property'), data) == 'find':
                        collection = callee.child_by_field_name('object')
                        if collection is not None and collection.type == 'member_expression' and name(collection.child_by_field_name('property'), data) == 'retainedClients':
                            return 'client name'
            return None
        if kind == 'call_expression':
            fn = node.child_by_field_name('function'); args = node.child_by_field_name('arguments')
            if fn is None: return None
            if fn.type == 'identifier' and name(fn, data) in charge_aliases and args is not None and len(args.named_children) == 1:
                arg = args.named_children[0]; scope = _owner(fn); ident = name(fn, data); shadowed = False
                while scope is not None:
                    if ident in params.get(scope.id, set()) or (scope.id, ident) in bindings or (scope.id, ident) in unsafe:
                        shadowed = True; break
                    scope = _owner(scope.parent)
                if not shadowed and arg.type == 'subscript_expression':
                    obj, index = arg.child_by_field_name('object'), arg.child_by_field_name('index')
                    if (obj is not None and obj.type == 'member_expression' and name(obj.child_by_field_name('property'), data) == 'charges'
                            and index is not None and index.type == 'number' and raw(index).isdigit()):
                        owner = obj.child_by_field_name('object')
                        origin = binding(owner) if owner is not None and owner.type == 'identifier' else None
                        origin_text = re.sub(r'\s+', '', raw(origin))
                        owner_scope = _owner(origin); object_shadowed = False
                        while owner_scope is not None:
                            if ('Object' in params.get(owner_scope.id, set()) or (owner_scope.id, 'Object') in bindings
                                    or (owner_scope.id, 'Object') in unsafe):
                                object_shadowed = True; break
                            owner_scope = _owner(owner_scope.parent)
                        if not object_shadowed and re.search(r'^Object\.values\([^()]*\.practice\??\.cases\|\|\{\}\)\[0\]$', origin_text):
                            return 'criminal charge name, not the number of charges'
            if fn.type == 'identifier' and name(fn, data) == 'String' and args is not None and len(args.named_children) == 1:
                scope = _owner(fn); shadowed = False
                while scope is not None:
                    k = (scope.id, 'String')
                    if 'String' in params.get(scope.id, set()) or k in bindings or k in unsafe:
                        shadowed = True; break
                    scope = _owner(scope.parent)
                if not shadowed: return infer(args.named_children[0], depth+1)
            if fn.type == 'identifier' and dollar_formatter(binding(fn)):
                arguments = args.named_children if args is not None else []
                inner = infer(arguments[0], depth+1) if len(arguments) == 1 else None
                if inner == 'outstanding balance': return 'outstanding balance in dollars'
                if inner == 'loan balance': return 'loan balance in dollars'
                return 'amount in dollars'
            if fn.type == 'identifier' and args is not None and len(args.named_children) == 1:
                argument = args.named_children[0]
                definition = binding(fn)
                body = definition.child_by_field_name('body') if definition is not None and definition.type in {'function_declaration','function_expression','arrow_function'} else None
                if argument.type == 'member_expression' and name(argument.child_by_field_name('property'), data) == 'method' and body is not None:
                    text = raw(body)
                    if all(word in text for word in ('RETAINER', 'CASH', 'CHECK', 'CREDIT_CARD')) and 'switch' in text:
                        return 'payment method'
            if fn.type == 'member_expression':
                method = name(fn.child_by_field_name('property'), data)
                obj = fn.child_by_field_name('object')
                if method == 'toLocaleString' and args is not None:
                    opt = re.sub(r'\s+', '', raw(args))
                    if re.search(r'currency:["\']USD["\']', opt) and re.search(r'style:["\']currency["\']', opt):
                        inner = infer(obj, depth+1)
                        return inner if inner and 'balance in dollars' in inner else 'amount in dollars'
                    return infer(obj, depth+1)
                if method == 'toLocaleDateString' and obj is not None:
                    inner = infer(obj, depth+1)
                    if inner and 'date' in inner: return inner
                if method in {'toUpperCase','toLowerCase','trim'} and args is not None and not args.named_children:
                    return infer(obj, depth+1)
                if method == 'replace' and args is not None and len(args.named_children) == 2:
                    pattern, replacement = args.named_children
                    if (pattern.type == 'regex' and raw(pattern) == '/_/g'
                            and replacement.type == 'string' and literal(replacement, data) == (' ', ())):
                        return infer(obj, depth+1)
                if method == 'join' and args is not None and len(args.named_children) == 1:
                    sep = args.named_children[0]
                    if sep.type == 'string' and literal(sep,data) in {(', ', ()), (',', ())}:
                        inner = infer(obj, depth+1)
                        if inner == 'criminal charges': return 'list of criminal charges'
                if method == 'slice' and obj is not None and obj.type == 'identifier' and args is not None:
                    if (len(args.named_children) == 2 and [raw(x) for x in args.named_children] == ['0','10']
                            and infer(obj,depth+1) == 'expiration date'):
                        return 'expiration date'
                    if (len(args.named_children) == 2 and [raw(x) for x in args.named_children] == ['0','8']
                            and ('pair','offerId') in same_scope_fields(obj) and binding(obj) is not None):
                        return 'shortened plea offer identifier'
                if method == 'toFixed': return infer(obj, depth+1)
            return None
        if kind == 'binary_expression':
            left = node.child_by_field_name('left'); right = node.child_by_field_name('right')
            op = node.child_by_field_name('operator')
            if (left is not None and right is not None and name(op, data) == '+'
                    and left.type == right.type == 'member_expression'):
                left_obj, right_obj = left.child_by_field_name('object'), right.child_by_field_name('object')
                fields = {name(left.child_by_field_name('property'), data), name(right.child_by_field_name('property'), data)}
                if (left_obj is not None and right_obj is not None
                        and left_obj.type == right_obj.type == 'identifier'
                        and name(left_obj, data) == name(right_obj, data)
                        and fields == {'guiltyVotes', 'notGuiltyVotes'}):
                    return 'total number of guilty and not-guilty votes'
            if left is not None and right is not None and name(op, data) in {'??', '||'}:
                # A fallback changes the value, but a literal fallback does not change its domain.
                if (left.type == right.type == 'member_expression'
                        and name(left.child_by_field_name('property'),data) == 'caseNumber'
                        and name(right.child_by_field_name('property'),data) == 'id'):
                    lo=left.child_by_field_name('object'); ro=right.child_by_field_name('object')
                    if lo is not None and ro is not None and lo.type == ro.type == 'identifier' and name(lo,data)==name(ro,data):
                        return 'case number or case identifier'
                if (left.type == 'member_expression' and name(left.child_by_field_name('property'),data) == 'caseNumber'
                        and right.type == 'identifier'):
                    if record_case_id(node, right): return 'case number or case identifier'
                    owner = left.child_by_field_name('object')
                    origin = binding(owner) if owner is not None and owner.type == 'identifier' else None
                    if origin is not None and origin.type == 'subscript_expression':
                        collection = origin.child_by_field_name('object'); index = origin.child_by_field_name('index')
                        if (collection is not None and collection.type == 'member_expression'
                                and name(collection.child_by_field_name('property'),data) == 'cases'
                                and index is not None and index.type == 'identifier' and name(index,data) == name(right,data)
                                and (_owner(right).id,name(right,data)) not in unsafe):
                            return 'case number or case identifier'
                a, b = infer(left, depth+1), infer(right, depth+1)
                if a and (a == b or right.type in {'string', 'number'}): return a
            return None
        if kind == 'ternary_expression':
            counted = counted_phrase(node)
            if counted: return counted
            yes = node.child_by_field_name('consequence'); no = node.child_by_field_name('alternative')
            if yes is not None and no is not None and yes.type == 'array' and no.type == 'member_expression':
                children = yes.named_children
                if len(children) == 1 and children[0].type == 'spread_element' and children[0].named_children:
                    spread = children[0].named_children[0]
                    if (spread.type == 'binary_expression' and name(spread.child_by_field_name('operator'),data) == '??'
                            and spread.child_by_field_name('left') is not None and spread.child_by_field_name('left').type == 'member_expression'
                            and name(spread.child_by_field_name('left').child_by_field_name('property'),data) == 'charges'
                            and spread.child_by_field_name('right') is not None and spread.child_by_field_name('right').type == 'array'
                            and not spread.child_by_field_name('right').named_children
                            and name(no.child_by_field_name('property'),data) == 'offeredCharges'):
                        return 'criminal charges'
            if yes is not None and no is not None and yes.type == no.type == 'string':
                arms = {literal(branch, data) for branch in (yes, no)}
                if screen == 'ArraignmentOverlay' and all(isinstance(a, tuple) and not a[1] for a in arms):
                    texts = [a[0] for a in arms]
                    if (len(texts) == 2 and any(re.search(r'\bwithin\b.*\bdays?\b.*\bdemand\b', t, re.I) for t in texts)
                            and any(re.search(r'\bby\b.*\bomnibus hearing\b', t, re.I) for t in texts)):
                        return 'discovery deadline phrase, including its own time preposition; not a bare date'
                    if (len(texts) == 2 and any(re.search(r'\bdemand\b.*\bdays?\b', t, re.I) for t in texts)
                            and any(re.search(r'\bdisclosure\b.*\bomnibus hearing\b', t, re.I) for t in texts)):
                        return 'complete sentence explaining the discovery deadline; not a bare date'
                if arms == {('the plaintiff', ()), ('the state', ())}:
                    return 'party bearing the burden: the plaintiff or the state, not a criminal charge'
                if arms == {('a preponderance of the evidence', ()), ('beyond a reasonable doubt', ())}:
                    return 'applicable standard of proof: preponderance of the evidence or beyond a reasonable doubt, not a criminal charge'
                if arms == {("State's", ()), ("Defendant's", ())}:
                    return 'possessive party label (prosecution or defense), not an exhibit number'
            if yes is not None and no is not None and no.type == 'string' and literal(no, data) == ('', ()) and yes.type == 'template_string':
                parsed = literal(yes, data)
                if (screen == 'TrialView' and parsed is not None and
                        re.fullmatch(r'\s*Trial\b[^{}.!?]*\b(?:set|scheduled)\b[^{}.!?]*\{0\}[.!?]', parsed[0], re.I)):
                    return 'optional complete sentence stating the new trial date, or empty; not a bare date'
                nested = [x.named_children[0] for x in yes.named_children if x.type == 'template_substitution' and x.named_children]
                if len(nested) == 1 and infer(nested[0], depth+1) == 'note': return 'optional note'
            a, b = infer(yes, depth+1), infer(no, depth+1)
            if a and a == b and a != 'length or total quantity': return a
            return None
        return None

    def count_plural_pair(source, slots):
        """Link adjacent numeric and inflection slots only when both read the same value."""
        result = {}
        for i in range(len(slots)-1):
            count, branch = slots[i:i+2]
            if count is None or branch is None or count.type not in {'identifier','member_expression'} or branch.type != 'ternary_expression': continue
            cond=branch.child_by_field_name('condition')
            if cond is None or cond.type != 'binary_expression': continue
            left,right=cond.child_by_field_name('left'),cond.child_by_field_name('right')
            op=name(cond.child_by_field_name('operator'),data)
            if left is None or right is None or op not in ('===','==','!==','!='): continue
            if raw(left)=='1': left,right=right,left
            if raw(right)!='1' or raw(left)!=raw(count) or _owner(left)!=_owner(count): continue
            identifiers=[n for n in walk(count) if n.type=='identifier']
            if any((_owner(n).id,name(n,data)) in unsafe for n in identifiers): continue
            meaning = infer(count)
            if not meaning or not (meaning == 'length or total quantity' or meaning.startswith('number of ')): continue
            # A mutable property invalidates equivalence even if the spelling matches.
            if count.type=='member_expression' and raw(count) in written_members: continue
            yes,no=branch.child_by_field_name('consequence'),branch.child_by_field_name('alternative')
            if yes is None or no is None or yes.type!='string' or no.type!='string': continue
            a,b=literal(yes,data),literal(no,data)
            if not a or not b or a[1] or b[1]: continue
            singular,plural=(a[0],b[0]) if op in ('===','==') else (b[0],a[0])
            after=source.split('{'+str(i)+'}',1)
            if len(after)!=2: continue
            next_token='{'+str(i+1)+'}'
            before_suffix=after[1].split(next_token,1)
            if len(before_suffix)!=2: continue
            noun=None
            if (singular,plural)==('','s'):
                m=re.fullmatch(r'\s+(lead|suspect|referral|witness|juror|charge|count|case|exhibit|motion|item|document)',before_suffix[0],re.I)
                if m: noun=m.group(1).lower()
                suffix='English singular/plural suffix: empty for one, s otherwise'
            else:
                m=re.fullmatch(r'(lead|suspect|referral|witness|juror|charge|count|case|exhibit|motion|item|document)(?: (is|has))?',singular,re.I)
                if not m or before_suffix[0].strip(): continue
                noun=m.group(1).lower()
                expected=_COUNT_NOUNS[noun][0] + ({'is':' are','has':' have'}.get((m.group(2) or '').lower(),''))
                if plural.lower()!=expected: continue
                suffix='English singular or plural noun phrase, selected by the count'
            if noun:
                result[i]='number of '+_COUNT_NOUNS[noun][1]
                result[i+1]=suffix
        return result

    def observe(source, slots):
        if not isinstance(source, str) or not isinstance(slots, (list, tuple)): return
        tokens = _TOKEN.findall(source)
        if tokens != [str(i) for i in range(len(slots))] or not tokens: return
        kinds = []
        thresholds = {}
        for i, length in enumerate(slots):
            if not trimmed_length(length): continue
            scope = _owner(length)
            for j, threshold in enumerate(slots):
                if i == j or threshold is None or _owner(threshold) != scope: continue
                values = trim_thresholds.get((scope.id,raw(length),raw(threshold)),set())
                if len(values)==1:
                    thresholds.setdefault(j,set()).update(values)
        plural_roles = count_plural_pair(source, slots)
        for i, slot in enumerate(slots):
            value = infer(slot)
            if value is None and len(thresholds.get(i,())) == 1:
                value = next(iter(thresholds[i]))
            if value is None or value == 'length or total quantity':
                value = plural_roles.get(i, value)
            if value is None and screen == 'ExhibitArtView' and slot is not None:
                interest = slot
                if slot.type == 'binary_expression':
                    right = slot.child_by_field_name('right')
                    if (name(slot.child_by_field_name('operator'), data) == '??' and right is not None
                            and right.type == 'string' and literal(right, data) == ('low', ())):
                        interest = slot.child_by_field_name('left')
                if (interest is not None and interest.type == 'member_expression'
                        and name(interest.child_by_field_name('property'), data) == 'publicInterest'):
                    value = 'level of public interest (low, medium, or high), not a quantity'
            if value == 'length or total quantity':
                if re.match(r'\s+of\s+your\s+prior\s+convictions\b', source.split('{' + str(i) + '}', 1)[1], re.I):
                    value = 'number of prior convictions in this subset, not the total number of prior convictions'
                else:
                # Only a count noun justifies narrowing a length to an item count.
                    match = re.match(r'\s+(instructions|jurors|witnesses|items|charges|counts|cases|exhibits|payments|referrals|motions|questions|entries|documents|relationships)\b', source.split('{' + str(i) + '}', 1)[1], re.I)
                    if match:
                        value = 'total number of ' + match[1].lower() + ', not an ordinal'
                    else:
                        value = None
            if value in {'bail amount', 'outstanding balance', 'loan balance'} and re.search(r'\$\s*\{' + str(i) + r'\}', source):
                value += ' in dollars'
            kinds.append(value)
        if len(kinds) == 2 and kinds[0] is None and kinds[1] == 'expiration date':
            if re.search(r'\{0\}d\s*\(\{1\}\)',source):
                kinds[0] = 'number of days remaining until expiration'
        evidence.setdefault(source, set()).add(tuple(kinds))

    for node in nodes:
        if node.type != 'template_string': continue
        parsed = literal(node, data)
        if parsed is None or not parsed[1]: continue
        slots = [child.named_children[0] if child.named_children else None for child in node.named_children if child.type == 'template_substitution']
        observe(parsed[0], slots)
    return observe


def describe(entry, evidence):
    from slot_patterns import enrich
    source = entry.get('source', '')
    rows = evidence.get(source, set())
    if not rows:
        return enrich(entry, {}, set())
    count = len(_TOKEN.findall(source))
    if not count or any(len(row) != count for row in rows):
        return {}
    result, blocked = {}, set()
    for i in range(count):
        values = {row[i] for row in rows}
        if len(values) > 1 and values <= {'case number', 'case identifier', 'case number or case identifier'}:
            values = {'case number or case identifier'}
        key = '{' + str(i) + '}'
        if len(values) == 1 and None not in values:
            result[key] = values.pop()
        elif len(values) > 1:
            blocked.add(key)
    return enrich(entry, result, blocked)
