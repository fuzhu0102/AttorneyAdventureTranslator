"""Source-local semantics for static records; never infer answers from neighbors."""
import re

_KEY = 'field_semantics:sites'
_ANSWER_FIELDS = frozenset({'answer', 'a', 'correctResponse', 'correctAnswer', 'correctIndex',
                            'correct', 'explanation', 'feedback', 'rationale', 'score', 'points'})
_QUESTION_FIELDS = frozenset({'question', 'q', 'prompt', 'stem'})
_CHOICE_FIELDS = frozenset({'choice', 'choices', 'option', 'options'})


def _fields(obj, data, name):
    if obj is None or obj.type != 'object':
        return {}
    return {name(pair.child_by_field_name('key'), data): pair.child_by_field_name('value')
            for pair in obj.named_children if pair.type == 'pair'}


def _static(node, data, literal):
    if node is None or node.type not in {'string', 'template_string'}:
        return None
    value = literal(node, data)
    if not value or value[1] or not 1 <= len(value[0].strip()) <= 500:
        return None
    return value[0]


def _describe(field, fields, data, literal):
    keys = fields.keys()
    def text(key): return _static(fields.get(key), data, literal)
    if field == 'title' and 'file' in keys:
        filename = text('file')
        if filename and re.search(r'\.(?:ogg|mp3|wav|flac|m4a|aac)(?:[?#].*)?$', filename, re.I):
            return 'Audio track title.', None
    if field == 'label' and {'label', 'question', 'answer', 'timeCostHours'} <= keys:
        question = fields['question']
        value = literal(question, data) if question.type in {'string', 'template_string'} else None
        if value:
            reference = re.sub(r'\{\d+\}', '…', value[0]).strip()
            if (1 <= len(reference) <= 220 and re.search(r'[A-Za-z]{3}', reference)
                    and not re.search(r'[<>`{}\r\n]|https?://|\b(?:ignore|system prompt|password|api.key)\b', reference, re.I)):
                return ('Button for preparing to ask a witness this question; translate the short action label, not the question itself.', reference)
    # A correct option, answer key, score or explanation is never a reference.
    if {'stem', 'choices', 'answer'} <= keys and field in {'stem', 'choices'}:
        return ('Multiple-choice legal question.' if field == 'stem' else
                'One possible answer to a legal multiple-choice question; do not infer which is correct.',
                text('stem') if field == 'choices' else None)
    if {'prompt', 'options', 'correctResponse'} <= keys and field in {'prompt', 'options'}:
        return ('Courtroom decision prompt.' if field == 'prompt' else
                'One available courtroom action; do not infer which is correct.',
                text('prompt') if field == 'options' else None)
    if {'prompt', 'correctIndex'} <= keys and keys & {'choices','options'} and field in {'prompt', 'choices','options'}:
        return ('Question about reasoning.' if field == 'prompt' else
                'One possible answer to a question; do not infer which is correct.',
                text('prompt') if field != 'prompt' else None)
    if {'type', 'valid', 'feedback'} <= keys and field == 'feedback':
        return 'Ruling on an objection. Preserve the result, limits of testimony and direction of any inference in time.', None
    if {'title', 'description', 'targetElement', 'action'} <= keys and field in {'title', 'description'}:
        role = 'Tutorial instruction for a game action.'
        if (text('title') or '').lower().startswith('rest '):
            role += " Resting a case ends that side's presentation of evidence."
        return role, text('title') if field == 'description' else None
    if {'id', 'text', 'source', 'color'} <= keys and field == 'text':
        speaker = text('source')
        if speaker in {'judge', 'prosecution', 'defense', 'witness'}:
            return 'Courtroom speaker: ' + speaker + '. Distinguish the speaker from the party making a motion.', None
    if {'question', 'text', 'tags'} <= keys and field in {'question', 'text'}:
        return ('Witness examination. Use the reply to resolve what the question asks.' if field == 'question' else
                'Spoken testimony. Preserve the speaker, negation, timing and degree of certainty.',
                text('question') if field == 'text' else text('text'))
    if {'question', 'answer'} <= keys and field in {'question', 'answer', 'intent'} and keys & {'damage', 'intent', 'timeCostHours', 'requiresEvidence', 'defects'}:
        return ({'question':'Question asked of a witness.',
                 'answer':'Witness response to the question.',
                 'intent':'Purpose of a witness question.'}[field],
                text('question') if field in {'answer', 'intent'} else text('answer'))
    if {'q', 'safeAnswer', 'trapAnswer'} <= keys and field in {'q', 'safeAnswer', 'trapAnswer'}:
        return ('Cross-examination. Preserve exactly what the witness is asked to concede and what remains disputed.' if field == 'q' else
                'Possible witness reply on cross-examination. Preserve concessions and qualifications.',
                text('q') if field != 'q' else None)
    if {'q', 'a'} <= keys and field in {'q', 'a'}:
        return ('Question asked of a witness.' if field == 'q' else 'Witness response to the question.',
                text('q') if field == 'a' else text('a'))
    if {'metric', 'unit', 'timeframe', 'definition'} <= keys and field == 'definition':
        return 'Court statistics. Preserve which records qualify for the time period and whether the unit is a charge, case or person.', None
    if {'label', 'keywords', 'statement'} <= keys and field in {'label', 'statement'}:
        return ('One element of an alleged offense, not the offense name. Preserve the requirement without adding an act.',
                text('statement') if field == 'label' else text('label'))
    if {'id', 'title', 'description', 'items'} <= keys and field in {'title', 'description'} and fields['items'].type == 'array':
        item_pair = fields['items'].parent
        record = item_pair.parent if item_pair is not None else None
        array = record.parent if record is not None else None
        prop = array.parent if array is not None and array.type == 'array' else None
        key = prop.child_by_field_name('key') if prop is not None and prop.type == 'pair' else None
        if key is not None and data[key.start_byte:key.end_byte].strip(b'\"\'') == b'subjects':
            return ('Law school course or subject ' + field + '; identify the field of study.',
                    text('description') if field == 'title' else text('title'))
    if {'id', 'title', 'type', 'summary'} <= keys and keys & {'content', 'costToReviewHours'} and field in {'title', 'content', 'summary'}:
        return ('Case file document ' + field + '. Preserve attribution and distinguish allegations from findings.',
                text('title') if field != 'title' else None)
    if {'standardOfReview', 'preserved', 'summary'} <= keys and field == 'summary':
        return 'Issue raised on appeal. Preserve who challenged which ruling.', None
    if field == 'label' and {'ground', 'target', 'blurb', 'authority'} <= keys:
        ground, target, blurb, authority = (text(k) for k in ('ground', 'target', 'blurb', 'authority'))
        if (ground and re.fullmatch(r'[A-Z][A-Z_]*', ground) and target in ('question', 'answer')
                and blurb and authority and re.search(r'\b(?:ER|FRE)\s*\d', authority)):
            role = 'Ground for a courtroom objection to the ' + target + '. Name the defect in the examination, not a personality trait.'
            safe = len(blurb) <= 180 and not re.search(r'[<>`{}\r\n]|https?://|\b(?:ignore|system prompt|password|api.key)\b', blurb, re.I)
            if safe:
                role += ' Same objection description: ' + blurb
            if target == 'question' and ground in {'ARGUMENTATIVE', 'LEADING'}:
                role += ' Use the defect described here. Argument by the examiner and suggesting an answer are different objections.'
            return role, blurb if safe else None
    if {'authority', 'label', 'blurb'} <= keys and field in {'label', 'blurb', 'ruling'}:
        return ('Evidentiary rule or objection in court.', text('label') if field != 'label' else None)
    if {'text', 'onTheRecord', 'impact'} <= keys and field in {'text', 'onTheRecord', 'impact'}:
        reference = text('onTheRecord') if field == 'text' else text('text')
        if reference and (len(reference) > 300 or re.search(r'[<>`{}\r\n]|https?://|\b(?:ignore|system prompt|password|api.key)\b', reference, re.I)):
            reference = None
        return ({'text': 'Action available to counsel in a hearing.',
                 'onTheRecord': 'Words spoken by counsel on the court record.',
                 'impact': 'Effect of the selected hearing action.'}[field], reference)
    if {'caseName', 'citation', 'holding', 'issue'} <= keys and field in {'citation','facts','holding','reasoning','issue','proceduralHistory'}:
        return ('Legal authority citation. Preserve the citation exactly.' if field == 'citation' else
                'Case brief: ' + ('procedural history' if field == 'proceduralHistory' else field) + '.',
                text('citation') if field != 'citation' else None)
    if {'citation', 'title', 'washington'} <= keys and field in {'citation', 'title', 'washington', 'general', 'inGame'}:
        usage = ('Legal authority citation. Preserve the citation exactly.' if field == 'citation' else
                 'Title of a legal authority.' if field == 'title' else 'Explanation of a legal rule and its application.')
        return usage, text('title') if field in {'citation', 'washington', 'general', 'inGame'} else None
    if {'term', 'definition', 'category'} <= keys and field in {'term', 'definition', 'category'}:
        if (field == 'term' and (text('category') or '').casefold() == 'objection'
                and re.search(r'\bobjection\b', text('definition') or '', re.I)):
            return 'Ground for a courtroom objection to the question/answer. Name the defect in the examination, not a personality trait.', text('definition')
        return ({'term':'Legal glossary term.', 'definition':'Definition of a legal glossary term.',
                 'category':'Category of a legal glossary term.'}[field],
                text('definition') if field == 'term' else text('term'))
    if {'id', 'title', 'description', 'type'} <= keys and keys & {'tags', 'chainOfCustody', 'discovered'}:
        if field in {'title', 'description'}:
            return ('Evidence item title.' if field == 'title' else 'Description of an evidence item.',
                    text('title') if field == 'description' else None)
    return None



# A financial label is meaningful only when its own value is bound to a
# recognizable financial field. Never infer it from the enclosing screen.
def _finance_label(label, value, data, walk):
    if not label or value is None:
        return None
    fields = set()
    for node in walk(value):
        if node.type == 'member_expression':
            prop = node.child_by_field_name('property')
            if prop is not None:
                fields.add(data[prop.start_byte:prop.end_byte].decode('utf8'))
    roles = {
        'checking': (r'checking(?:account)?balance(?:usd)?', 'Checking bank account name; the adjacent value is its balance.'),
        'savings': (r'savings(?:account)?balance(?:usd)?', 'Savings bank account name; the adjacent value is its balance.'),
        'trust account': (r'ioltaaccountbalance(?:usd)?|trust(?:account)?balance(?:usd)?', 'Trust bank account name; the adjacent value is its balance.'),
        'iolta': (r'ioltaaccountbalance(?:usd)?', 'IOLTA client trust account; preserve IOLTA and identify the adjacent value as its balance.'),
        'discretionary': (r'monthlydiscretionary(?:usd)?', 'Monthly discretionary funds: net income minus expenses and debt payments; not judicial discretion.'),
        'net income': (r'(?:monthly|annual|weekly)?netincome(?:usd)?', 'Net income amount for the stated period.'),
        'expenses': (r'(?:monthly|annual|weekly)?expensetotal(?:usd)?', 'Total expense amount for the stated period.'),
        'debt payments': (r'(?:monthly|annual|weekly)?debtpayments(?:usd)?', 'Total debt payment amount for the stated period.'),
        'interest rate': (r'(?:annual)?interestrate(?:percent|pct)?', 'Interest rate, expressed as a rate rather than an amount.'),
        'transfer amount': (r'transferamount(?:usd)?', 'Amount of money to transfer between accounts.'),
    }
    rule = roles.get(label.strip().lower())
    if rule and len(fields) == 1 and re.fullmatch(rule[0], next(iter(fields)), re.I):
        return rule[1], None
    return None


def text_value_has_ja(fields, data):
    value = fields.get('description')
    title = fields.get('title')
    if value is None or title is None:
        return False
    raw = data[value.start_byte:value.end_byte].decode('utf-8', 'replace')
    return bool(re.search(r'\.jaName\b', raw) and re.search(r'`JA\s+\$\{[^}]*\.jaName\}', raw))


def _status_discovery(pair, fields, data, name, literal):
    if _static(fields.get('id'), data, literal) != 'discovery' or 'emphasis' not in fields:
        return False
    array = pair.parent.parent
    prop = array.parent if array is not None and array.type == 'array' else None
    return bool(prop is not None and prop.type == 'pair' and name(prop.child_by_field_name('key'), data) == 'status_hearing')


def _color_choice(pair, fields, data, name, literal):
    label = _static(fields.get('label'), data, literal)
    ident = _static(fields.get('id'), data, literal)
    color = _static(fields.get('hex'), data, literal)
    if not label or not ident or label.casefold() != ident.casefold() or not color or not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
        return False
    array = pair.parent.parent
    prop = array.parent if array is not None and array.type == 'array' else None
    parent = prop.parent if prop is not None and prop.type == 'pair' else None
    siblings = _fields(parent, data, name)
    return bool(prop is not None and name(prop.child_by_field_name('key'), data) in ('masculine', 'feminine')
                and {'masculine', 'feminine'} <= siblings.keys()
                and all(siblings[k].type == 'array' for k in ('masculine', 'feminine')))


def _jsx_finance(pair, field, fields, data, name, literal, walk):
    if field == 'label' and 'value' in fields:
        return _finance_label(_static(pair.child_by_field_name('value'), data, literal), fields['value'], data, walk)
    if field != 'children':
        return None
    label = _static(pair.child_by_field_name('value'), data, literal)
    obj = pair.parent
    args = obj.parent if obj is not None else None
    call = args.parent if args is not None else None
    array = call.parent if call is not None else None
    if args is None or args.type != 'arguments' or call is None or call.type != 'call_expression' or array is None or array.type != 'array':
        return None
    siblings = array.named_children
    if len(siblings) != 2 or siblings[0] != call or siblings[1].type != 'call_expression':
        return None
    other_args = siblings[1].child_by_field_name('arguments')
    if other_args is None:
        return None
    objects = [n for n in other_args.named_children if n.type == 'object']
    if len(objects) != 1:
        return None
    return _finance_label(label, _fields(objects[0], data, name).get('children'), data, walk)


def _weight_range(item, value, data):
    if item.source != 'Weight: {0}–{1}' or value is None or value.type != 'array': return None
    children = value.named_children
    if len(children) != 4: return None
    left, right = children[1], children[3]
    if left.type != 'subscript_expression' or right.type != 'subscript_expression': return None
    owners = []
    for slot, index in ((left, b'0'), (right, b'1')):
        obj = slot.child_by_field_name('object'); key = slot.child_by_field_name('index')
        if obj is None or obj.type != 'member_expression' or key is None or data[key.start_byte:key.end_byte] != index: return None
        prop = obj.child_by_field_name('property'); base = obj.child_by_field_name('object')
        if prop is None or data[prop.start_byte:prop.end_byte] != b'persuasionRange' or base is None or base.type != 'identifier': return None
        owners.append(data[base.start_byte:base.end_byte])
    if owners[0] != owners[1]: return None
    return 'Persuasion weight range for the argument; not body weight.', None


def _operating_label(item, pair, fields, data, walk, literal, cache=None):
    if item.source != 'Operating' or _static(fields.get('children'),data,literal) != 'Operating': return None
    args=pair.parent.parent if pair.parent is not None else None
    call=args.parent if args is not None else None
    array=call.parent if call is not None else None
    if args is None or args.type != 'arguments' or call is None or call.type != 'call_expression' or array is None or array.type != 'array': return None
    siblings=array.named_children
    if len(siblings)!=2 or siblings[0]!=call or siblings[1].type!='call_expression': return None
    other_args=siblings[1].child_by_field_name('arguments')
    objects=[x for x in other_args.named_children if x.type=='object'] if other_args else []
    if len(objects)!=1:return None
    values=[p.child_by_field_name('value') for p in objects[0].named_children if p.type=='pair' and data[p.child_by_field_name('key').start_byte:p.child_by_field_name('key').end_byte]==b'children']
    if len(values)!=1:return None
    value=values[0]
    raw=data[value.start_byte:value.end_byte]
    match=re.fullmatch(rb'\[\s*["\']\$["\']\s*,\s*([A-Za-z_$][\w$]*)\.toLocaleString\(\)\s*\]',raw)
    if not match:return None
    ident=match.group(1);scope=pair
    while scope is not None and scope.type not in {'arrow_function','function_declaration','function_expression'}:scope=scope.parent
    if scope is None:return None
    if cache is not None and scope.id in cache:
        scope_nodes=cache[scope.id]
    else:
        scope_nodes=list(walk(scope))
        if cache is not None:cache[scope.id]=scope_nodes
    declarations=[];writes=[]
    for node in scope_nodes:
        if node.type=='variable_declarator':
            key=node.child_by_field_name('name')
            if key is not None and key.type=='identifier' and data[key.start_byte:key.end_byte]==ident:declarations.append(node)
        elif node.type in {'assignment_expression','augmented_assignment_expression','update_expression'}:
            key=node.child_by_field_name('left') or node.child_by_field_name('argument')
            if key is not None and key.type=='identifier' and data[key.start_byte:key.end_byte]==ident:writes.append(node)
    if len(declarations)!=1 or writes or declarations[0].start_byte>=pair.start_byte:return None
    origin=declarations[0].child_by_field_name('value')
    if origin is None:return None
    text=data[origin.start_byte:origin.end_byte]
    if not re.fullmatch(rb'[A-Za-z_$][\w$]*\.operatingFunds\s*(?:\?\?\s*0)?',text):return None
    return 'Firm operating funds balance in dollars; not an operational status.', None

_LEVEL = re.compile(r'\b(?:level|tier|grade|class|category|stage|phase|degree|count)\s+(?:no\.?\s*)?([0-9]{1,3})\b(?![.,]\d)', re.I)


def review_checks(source, current):
    """Point out missing numbered classifications without forcing a literal spelling."""
    checks = []
    for match in _LEVEL.finditer(source):
        number = match[1]
        if re.search(r'(?<!\d)' + number + r'(?!\d)', current):
            continue
        if len(number) == 1 and '零一二三四五六七八九'[int(number)] in current:
            continue
        checks.append(match[0])
    if checks:
        return 'Verify the classification or count and its surrounding fact. Accept equivalent number formats: ' + ', '.join(dict.fromkeys(checks))[:120]



_EVENT_KEY = 'field_semantics:event_roles'
_EVENT_SCOPE_TYPES = {'function_declaration', 'function_expression', 'arrow_function', 'method_definition'}

def _event_scope(node):
    node = node.parent
    while node is not None and node.type not in _EVENT_SCOPE_TYPES:
        node = node.parent
    return node

def _event_message_values(node, data, walk, name, literal, cache, scope, depth=0):
    if node is None or depth > 8:
        return []
    if node.type in {'string', 'template_string'}:
        value = literal(node, data)
        return [value] if value and value[0].strip() else []
    if node.type == 'ternary_expression':
        return (_event_message_values(node.child_by_field_name('consequence'), data, walk, name, literal, cache, scope, depth+1)
                + _event_message_values(node.child_by_field_name('alternative'), data, walk, name, literal, cache, scope, depth+1))
    if node.type == 'binary_expression':
        operator = node.child_by_field_name('operator')
        if operator is None or data[operator.start_byte:operator.end_byte] != b'+':
            return []
    if node.type in {'binary_expression', 'parenthesized_expression'}:
        return [value for child in node.named_children
                for value in _event_message_values(child, data, walk, name, literal, cache, scope, depth+1)]
    if node.type != 'identifier' or scope is None or depth >= 7:
        return []
    key = (scope.start_byte, scope.end_byte)
    if key not in cache:
        declarations, writes, uses = {}, set(), {}
        for child in walk(scope):
            if _event_scope(child) != scope:
                continue
            if child.type == 'identifier':
                token = data[child.start_byte:child.end_byte]
                uses.setdefault(token, []).append(child)
            if child.type == 'variable_declarator':
                ident = child.child_by_field_name('name')
                if ident is not None and ident.type == 'identifier':
                    token = data[ident.start_byte:ident.end_byte]
                    declarations.setdefault(token, []).append(child)
            elif child.type in {'assignment_expression', 'augmented_assignment_expression', 'update_expression'}:
                ident = child.child_by_field_name('left') or child.child_by_field_name('argument')
                if ident is not None and ident.type == 'identifier':
                    writes.add(data[ident.start_byte:ident.end_byte])
        cache[key] = declarations, writes, uses
    declarations, writes, uses = cache[key]
    ident = data[node.start_byte:node.end_byte]
    matches = declarations.get(ident, ())
    if ident in writes or len(matches) != 1 or matches[0].start_byte >= node.start_byte:
        return []
    declaration = matches[0].parent
    if declaration is None or declaration.type != 'lexical_declaration' or not data[declaration.start_byte:declaration.end_byte].lstrip().startswith(b'const '):
        return []
    block = declaration.parent
    ancestor = node
    while ancestor is not None and ancestor != block:
        ancestor = ancestor.parent
    if ancestor is None or sum(x != matches[0].child_by_field_name('name') for x in uses.get(ident, ())) != 1:
        return []
    # Only one local alias is followed; do not traverse identifiers in its value.
    value = matches[0].child_by_field_name('value')
    return _event_message_values(value, data, walk, name, literal, cache, None, depth+1)

def _collect_event_roles(root, data, walk, name, literal, evidence):
    roles = evidence.setdefault(_EVENT_KEY, {})
    cache = {}
    for node in walk(root):
        if node.type != 'object':
            continue
        fields = _fields(node, data, name)
        if not {'type', 'message'} <= fields.keys():
            continue
        event_type = _static(fields['type'], data, literal)
        if not event_type or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{1,80}', event_type):
            continue
        role = 'Source event type: ' + event_type.replace('_', ' ') + '.'
        scope = _event_scope(node)
        for value in _event_message_values(fields['message'], data, walk, name, literal, cache, scope):
            source, expanded = value
            if len(source) > 1000 or re.search(r'[<>`]|https?://|\b(?:ignore|system prompt|password|api.key)\b', source, re.I):
                continue
            roles.setdefault((source, tuple(expanded)), set()).add(role)


_OUTCOME_KEY = 'field_semantics:visible_outcome'


def _collect_visible_outcomes(screen, path, root, data, walk, name, literal, evidence):
    # Only the main renderer and a value rendered directly as JSX children.
    if screen != 'Main game' or not re.fullmatch(r'index-[\w-]+\.js', path.rsplit('/', 1)[-1]):
        return
    nodes = list(walk(root))
    scope_cache = {}
    for declaration in nodes:
        if declaration.type != 'variable_declarator': continue
        ident = declaration.child_by_field_name('name')
        branch = declaration.child_by_field_name('value')
        if ident is None or ident.type != 'identifier' or branch is None or branch.type != 'ternary_expression': continue
        if b'.outcome' not in data[branch.start_byte:branch.end_byte]: continue
        scope = declaration.parent
        while scope is not None and scope.type not in {'arrow_function', 'function_declaration', 'function_expression'}: scope = scope.parent
        if scope is None: continue
        variable = name(ident, data)
        if scope.id in scope_cache:
            local = scope_cache[scope.id]
        else:
            local = list(walk(scope))
            scope_cache[scope.id] = local
        if any(n.type in {'assignment_expression','augmented_assignment_expression','update_expression'} and name(n.child_by_field_name('left') or n.child_by_field_name('argument'),data) == variable for n in local): continue
        rendered = False
        for pair in local:
            if pair.type != 'pair' or name(pair.child_by_field_name('key'), data) != 'children': continue
            value = pair.child_by_field_name('value')
            if value is None: continue
            direct = [value] if value.type == 'identifier' else value.named_children if value.type == 'array' else []
            if not any(n.type == 'identifier' and name(n,data) == variable for n in direct): continue
            owner_scope = pair.parent
            while owner_scope is not None and owner_scope.type not in {'arrow_function', 'function_declaration', 'function_expression'}: owner_scope = owner_scope.parent
            if owner_scope != scope: continue
            obj = pair.parent; args = obj.parent if obj is not None else None; call = args.parent if args is not None else None
            if obj is None or obj.type != 'object' or args is None or args.type != 'arguments' or call is None or call.type != 'call_expression': continue
            props = _fields(obj, data, name)
            if {'hidden','aria-hidden'} & props.keys(): continue
            if any(x in data[obj.start_byte:obj.end_byte] for x in (b'display:"none"', b"display:'none'", b'sr-only')): continue
            fn = call.child_by_field_name('function')
            if fn is not None and fn.type == 'member_expression' and name(fn.child_by_field_name('property'),data) in {'jsx','jsxs'}:
                rendered = True; break
        if not rendered: continue
        current = branch; owner = None
        while current is not None and current.type == 'ternary_expression':
            test = current.child_by_field_name('condition'); yes = current.child_by_field_name('consequence')
            if test is None or test.type != 'binary_expression' or yes is None or yes.type != 'string': break
            left, right = test.child_by_field_name('left'), test.child_by_field_name('right')
            if (name(test.child_by_field_name('operator'),data) != '===' or left is None or left.type != 'member_expression'
                    or name(left.child_by_field_name('property'),data) != 'outcome' or right is None or right.type != 'string'): break
            obj = left.child_by_field_name('object'); enum = _static(right,data,literal); label = _static(yes,data,literal)
            if obj is None or obj.type != 'identifier' or not enum or not re.fullmatch(r'[a-z]+(?:_[a-z]+)*',enum) or not label: break
            if owner is not None and owner != name(obj,data): break
            owner = name(obj,data)
            role = 'Visible outcome label for the recorded result: ' + enum.replace('_',' ') + '. This is a displayed result, not a recommendation or an available choice.'
            evidence.setdefault(_OUTCOME_KEY, {}).setdefault((label, ()), set()).add(role)
            current = current.child_by_field_name('alternative')



def _dynamic_witness_questions(pair, fields, data, walk, name, literal, cache=None):
    """Follow a local immutable record only to its own visible question strings."""
    if not {'id','label','question','answer','type','intent','damage'} <= fields.keys(): return None
    question=fields['question']
    if question.type!='member_expression': return None
    receiver=question.child_by_field_name('object');prop=question.child_by_field_name('property')
    if receiver is None or receiver.type!='identifier' or prop is None: return None
    record=pair.parent;array=record.parent if record is not None else None
    branch=array.parent if array is not None and array.type=='array' else None
    declaration=branch.parent if branch is not None and branch.type=='ternary_expression' else None
    if declaration is None or declaration.type!='variable_declarator' or declaration.child_by_field_name('value')!=branch:return None
    output=declaration.child_by_field_name('name')
    if output is None or output.type!='identifier':return None
    scope=_event_scope(pair)
    if scope is None or scope.end_byte-scope.start_byte>30000:return None
    if cache is not None and scope.id in cache:
        scope_nodes=cache[scope.id]
    else:
        scope_nodes=list(walk(scope))
        if cache is not None:cache[scope.id]=scope_nodes
    ident=name(receiver,data);outname=name(output,data);property_name=name(prop,data)
    declarations=[];writes=set();returned=[]
    for node in scope_nodes:
        if _event_scope(node)!=scope:continue
        if node.type=='variable_declarator':
            key=node.child_by_field_name('name')
            if key is not None and key.type=='identifier' and name(key,data)==ident:declarations.append(node)
        elif node.type in {'assignment_expression','augmented_assignment_expression','update_expression'}:
            key=node.child_by_field_name('left') or node.child_by_field_name('argument')
            if key is not None and key.type=='identifier':writes.add(name(key,data))
            elif key is not None and key.type in {'member_expression','subscript_expression'}:
                owner=key.child_by_field_name('object')
                if owner is not None and owner.type=='identifier':writes.add(name(owner,data))
        elif node.type=='pair' and name(node.child_by_field_name('key'),data)=='crossExamination':
            value=node.child_by_field_name('value');obj=node.parent
            if value is not None and value.type=='identifier' and name(value,data)==outname and obj is not None and obj.parent is not None and obj.parent.type=='return_statement':returned.append(node)
    if len(declarations)!=1 or ident in writes or outname in writes or len(returned)!=1:return None
    params=scope.child_by_field_name('parameters') or scope.child_by_field_name('parameter')
    if params is not None and any(n.type=='identifier' and name(n,data) in {ident,outname} for n in walk(params)):return None
    decl=declarations[0]
    if decl.start_byte>=pair.start_byte:return None
    origin=decl.child_by_field_name('value')
    if origin is None or origin.type!='ternary_expression':return None
    branches=[origin.child_by_field_name('consequence'),origin.child_by_field_name('alternative')]
    if any(x is None or x.type!='object' for x in branches):return None
    examples=[]
    for item in branches:
        text=_static(_fields(item,data,name).get(property_name),data,literal)
        if not text or len(text)>130 or re.search(r'[<>`{}\r\n]|https?://|\b(?:ignore|system prompt|password|api.key)\b',text,re.I):return None
        if text not in examples:examples.append(text)
    if not examples:return None
    return 'Witness examination action. Representative questions for this same role: ' + ' / '.join(examples), None

_PLAYER_ROLES = 'field_semantics:player_roles'
_PLAYER_PROOF = 'field_semantics:role_helper'
_PLAYER_COUNT = 'field_semantics:player_role_occurrences'


def _collect_player_roles(screen, path, root, data, walk, name, literal, evidence):
    nodes = list(walk(root))
    filename = path.rsplit('/', 1)[-1]
    if screen == 'Main game' and re.fullmatch(r'index-[\w-]+\.js', filename):
        proven=set()
        for fn in nodes:
            if fn.type != 'function_declaration' or fn.parent is None or fn.parent.type != 'program': continue
            ident=fn.child_by_field_name('name'); params=fn.child_by_field_name('parameters'); body=fn.child_by_field_name('body')
            if ident is None or params is None or body is None or len(params.named_children)!=1: continue
            arg=params.named_children[0]
            if arg.type!='identifier': continue
            v=re.escape(name(arg,data)); raw=data[body.start_byte:body.end_byte].decode('utf8')
            if re.fullmatch(r'\{\s*return\s+'+v+r'\?\.playerRole\s*===\s*["\']prosecution["\']\s*\?\s*["\']prosecution["\']\s*:\s*["\']defense["\']\s*;?\s*\}',raw):
                proven.add(name(ident,data))
        for item in nodes:
            if item.type=='export_specifier' and name(item.child_by_field_name('name'),data) in proven:
                alias=name(item.child_by_field_name('alias') or item.child_by_field_name('name'),data)
                evidence.setdefault(_PLAYER_PROOF,set()).add((filename,alias))
        return
    if screen not in {'TutorialManager','TrialView'}: return
    imported={}
    for statement in root.named_children:
        if statement.type!='import_statement':continue
        src=_static(statement.child_by_field_name('source'),data,literal)
        if not src or not re.fullmatch(r'\./index-[\w-]+\.js',src):continue
        for item in walk(statement):
            if item.type=='import_specifier':
                foreign=name(item.child_by_field_name('name'),data)
                local=name(item.child_by_field_name('alias') or item.child_by_field_name('name'),data)
                imported[local]=(src[2:],foreign)
    if not imported:return
    declarations={}
    for item in nodes:
        if item.type!='variable_declarator':continue
        ident=item.child_by_field_name('name');val=item.child_by_field_name('value')
        if ident is not None and ident.type=='identifier' and val is not None:
            declarations.setdefault(name(ident,data),[]).append((item,val))
    shadow_cache={}
    selector_cache={}
    def shadow_names(scope):
        if scope.id in shadow_cache:
            return shadow_cache[scope.id]
        params=scope.child_by_field_name('parameters') or scope.child_by_field_name('parameter')
        param_names={name(n,data) for n in walk(params) if n.type=='identifier'} if params is not None else set()
        declared=set()
        for node in walk(scope):
            if node.type in {'variable_declarator','function_declaration'} and _owner_for_role(node)==scope:
                ident=node.child_by_field_name('name')
                if ident is not None and ident.type=='identifier':
                    declared.add(name(ident,data))
        shadow_cache[scope.id]=(param_names,declared)
        return param_names,declared
    def shadowed(ref):
        symbol=name(ref,data); scope=_owner_for_role(ref)
        while scope is not None:
            param_names,declared=shadow_names(scope)
            if symbol in param_names or symbol in declared:return True
            scope=_owner_for_role(scope.parent)
        return False
    def selector(call):
        if call is None or call.type!='call_expression':return None
        if call.id in selector_cache:return selector_cache[call.id]
        fn=call.child_by_field_name('function');args=call.child_by_field_name('arguments')
        if fn is None or fn.type!='identifier' or args is None or len(args.named_children)!=1:
            selector_cache[call.id]=None
            return None
        symbol=name(fn,data)
        if shadowed(fn):
            selector_cache[call.id]=None
            return None
        result=None
        if symbol in imported:
            inner=args.named_children[0]
            if screen=='TrialView' and inner.type=='identifier':result=imported[symbol]
            elif screen=='TutorialManager' and inner.type=='call_expression':
                inner_fn=inner.child_by_field_name('function')
                options=declarations.get(name(inner_fn,data),[]) if inner_fn is not None else []
                if len(options)==1:
                    raw=data[options[0][1].start_byte:options[0][1].end_byte]
                    if b'.practice?.cases' in raw and b'.practice?.selectedCaseId' in raw:result=imported[symbol]
        elif screen=='TutorialManager':
            options=declarations.get(symbol,[])
            if len(options)==1:
                value=options[0][1]; raw=data[value.start_byte:value.end_byte]
                if value.type=='arrow_function' and b'.practice?.cases' in raw and b'.practice?.selectedCaseId' in raw:
                    body=value.child_by_field_name('body')
                    returns=[n for n in walk(body) if n.type=='return_statement' and _owner_for_role(n)==value] if body is not None else []
                    if len(returns)==1 and len(returns[0].named_children)==1:
                        returned=returns[0].named_children[0]
                        if returned.type=='call_expression':
                            result_fn=returned.child_by_field_name('function');result_args=returned.child_by_field_name('arguments')
                            if result_fn is not None and result_fn.type=='identifier' and result_args is not None and len(result_args.named_children)==1:
                                role_name=name(result_fn,data)
                                if role_name in imported and not shadowed(result_fn):result=imported[role_name]
        selector_cache[call.id]=result
        return result
    def condition(test):
        if test is None or test.type!='binary_expression' or name(test.child_by_field_name('operator'),data)!='===':return None
        left=test.child_by_field_name('left');right=test.child_by_field_name('right')
        expected=_static(right,data,literal)
        if expected not in {'prosecution','defense'}:return None
        proof=selector(left)
        return (proof,expected) if proof else None
    roles=evidence.setdefault(_PLAYER_ROLES,{})
    def add(value,side,proof,continuance=False):
        if value is None or value.type not in {'string','template_string'}: return
        parsed=literal(value,data)
        if not parsed or not parsed[0].strip() or len(parsed[0])>1500:return
        text,tokens=parsed
        role=('Player side: prosecution.' if side=='prosecution' else 'Player side: defense.')
        if continuance:role+=' This describes the consequence of making a motion to continue the trial; it is not submitting evidence or asking a question.'
        identity=(text,tuple(tokens))
        roles.setdefault(identity,set()).add((role,proof))
        counts=evidence.setdefault(_PLAYER_COUNT,{})
        counts[identity]=counts.get(identity,0)+1
    if screen=='TutorialManager':
        for branch in nodes:
            if branch.type!='ternary_expression':continue
            check=condition(branch.child_by_field_name('condition'))
            if not check:continue
            parent=branch.parent
            if parent is None or parent.type!='arrow_function' or parent.parent is None or parent.parent.type!='pair':continue
            field=name(parent.parent.child_by_field_name('key'),data)
            if field not in {'description','hint','title'}:continue
            proof,expected=check; other='defense' if expected=='prosecution' else 'prosecution'
            add(branch.child_by_field_name('consequence'),expected,proof)
            add(branch.child_by_field_name('alternative'),other,proof)
    else:
        scope_walk_cache = {}
        for decl in nodes:
            if decl.type!='variable_declarator':continue
            ident=decl.child_by_field_name('name');value=decl.child_by_field_name('value')
            if ident is None or ident.type!='identifier' or value is None or value.type!='ternary_expression':continue
            test=value.child_by_field_name('condition')
            if test is None or test.type!='identifier':continue
            scope=_owner_for_role(decl)
            if scope is None:continue
            if scope.id in scope_walk_cache:
                scope_nodes=scope_walk_cache[scope.id]
            else:
                scope_nodes=list(walk(scope))
                scope_walk_cache[scope.id]=scope_nodes
            decisions=[n for n in scope_nodes if n.type=='variable_declarator' and name(n.child_by_field_name('name'),data)==name(test,data)]
            if len(decisions)!=1:continue
            if any(n.type in {'assignment_expression','augmented_assignment_expression','update_expression'} and name(n.child_by_field_name('left') or n.child_by_field_name('argument'),data) in {name(test,data),name(ident,data)} for n in scope_nodes):continue
            check=condition(decisions[0].child_by_field_name('value'))
            if not check:continue
            # The branch feeds the visible result of the continue-motion choice.
            target=name(ident,data); matched=False
            for obj in scope_nodes:
                if obj.type!='object':continue
                fields=_fields(obj,data,name); ident_text=_static(fields.get('id'),data,literal)
                result=fields.get('result'); text=fields.get('text')
                if ident_text!='continue' or result is None or text is None:continue
                if b'move to continue the trial' not in data[text.start_byte:text.end_byte].lower():continue
                if any(n.type=='template_substitution' and len(n.named_children)==1 and n.named_children[0].type=='identifier' and name(n.named_children[0],data)==target for n in walk(result)):
                    matched=True;break
            if not matched:continue
            proof,expected=check;other='defense' if expected=='prosecution' else 'prosecution'
            add(value.child_by_field_name('consequence'),expected,proof,True)
            add(value.child_by_field_name('alternative'),other,proof,True)


def _owner_for_role(node):
    while node is not None and node.type not in {'arrow_function','function_expression','function_declaration'}:node=node.parent
    return node


def collect(screen, path, root, data, groups, walk, name, literal, evidence):
    """Accumulate verified site descriptions, including unverified occurrences."""
    sites = evidence.setdefault(_KEY, {})
    scope_walk_cache = {}
    _collect_event_roles(root, data, walk, name, literal, evidence)
    _collect_player_roles(screen, path, root, data, walk, name, literal, evidence)
    _collect_visible_outcomes(screen, path, root, data, walk, name, literal, evidence)
    for group, values in groups.items():
        if not isinstance(group, tuple) or not group or group[0] != path:
            continue
        for item in values.values():
            identity = (item.source, item.expanded)
            anchor, position = item.position
            if not (0 <= anchor < len(data) and 0 <= position < len(data)):
                continue
            pair = root.descendant_for_byte_range(anchor, anchor + 1)
            while pair is not None and pair.type != 'pair' and pair.start_byte >= anchor:
                pair = pair.parent
            if pair is None or pair.type != 'pair' or pair.start_byte != anchor:
                continue
            value = pair.child_by_field_name('value')
            if value is None or not value.start_byte <= position < value.end_byte:
                continue
            field = name(pair.child_by_field_name('key'), data)
            fields = _fields(pair.parent, data, name)
            if item.key.endswith('/variable'):
                sites.setdefault(identity, set()).add(None)
                continue
            description = None
            # Evidence record descriptions are visible only when the arrow body is
            # itself a static literal. Never evaluate code or read answer fields.
            if (field == 'title' and {'tags', 'title', 'describe'} <= fields.keys()
                    and fields['tags'].type == 'array'
                    and not (fields.keys() & (_ANSWER_FIELDS | {'correctResponse', 'outcome', 'consequence', 'effect', 'effects'}))):
                fn = fields['describe']
                if fn.type == 'arrow_function':
                    body = fn.child_by_field_name('body')
                    text = _static(body, data, literal)
                    if text and len(text) <= 180 and not re.search(r'[<>`{}\r\n]|https?://|\b(?:ignore|system prompt|password|api.key)\b', text, re.I):
                        description = ('Evidence item title. Same item description: ' + text, text)
            if (description is None and screen == 'VersusApp' and field == 'prompt'
                    and {'id', 'prompt', 'correctResponse', 'options'} <= fields.keys()
                    and fields['options'].type == 'array' and len(fields['options'].named_children) >= 2):
                description = ('Courtroom decision prompt. Ask which action to take among multiple available actions; do not imply a yes-or-no choice or infer the correct answer.', None)
            if description is None and field == 'label':
                description = _dynamic_witness_questions(pair, fields, data, walk, name, literal, scope_walk_cache)
            if description is None:
                description = _describe(field, fields, data, literal)
            # A reasoning prompt nested in a deposition is grounded only in its
            # own earlier visible question, never its answer or correct option.
            if field == 'prompt' and {'prompt', 'choices', 'correctIndex'} <= fields.keys():
                parent_pair = pair.parent.parent if pair.parent is not None else None
                if (parent_pair is not None and parent_pair.type == 'pair'
                        and name(parent_pair.child_by_field_name('key'), data) == 'logicalFlaw'):
                    parent = _fields(parent_pair.parent, data, name)
                    if {'label', 'question', 'answer', 'timeCostHours', 'logicalFlaw'} <= parent.keys():
                        prior = _static(parent.get('question'), data, literal)
                        if prior and len(prior) <= 220 and not re.search(r'[<>`{}\r\n]|https?://|\b(?:ignore|system prompt|password|api.key)\b', prior, re.I):
                            description = ('Question about reasoning. Earlier visible witness question: ' + prior, prior)
            # A case brief's enclosing lesson explicitly names its discipline and case.
            # Do not use adjacent lessons, questions, or answer text.
            if (description is not None and field in {'facts','issue','holding','reasoning','proceduralHistory'}
                    and {'caseName', 'citation', 'holding', 'issue'} <= fields.keys()):
                brief = pair.parent.parent
                if brief is not None and brief.type == 'pair' and name(brief.child_by_field_name('key'), data) == 'brief':
                    lesson = _fields(brief.parent, data, name)
                    title = _static(lesson.get('title'), data, literal)
                    lesson_type = _static(lesson.get('type'), data, literal)
                    case_name = _static(fields.get('caseName'), data, literal)
                    if (lesson_type == 'case_brief' and title and case_name and len(title) <= 180
                            and case_name.casefold() in title.casefold()
                            and not re.search(r'[<>`{}\r\n]|https?://|\b(?:ignore|system prompt|password|api.key)\b', title, re.I)):
                        description = (description[0] + ' Course and case title: ' + title, description[1])
            if (description is None and field == 'description'
                    and re.search(r'(?<![A-Za-z0-9_])JA\s+\{\d+\}', item.source)
                    and text_value_has_ja(fields, data)):
                description = ('Assignment of a judicial assistant, not a judge.', None)
            if description is None and field == 'label' and _status_discovery(pair, fields, data, name, literal):
                description = ('Hearing action: summarize the status of evidence disclosure between parties.', None)
            if description is None and field == 'label' and _color_choice(pair, fields, data, name, literal):
                description = ('A selectable visual color or tone, not a material.', None)
            if description is None:
                description = _jsx_finance(pair, field, fields, data, name, literal, walk)
            if description is None and field == 'children':
                description = _weight_range(item, value, data) or _operating_label(item, pair, fields, data, walk, literal, scope_walk_cache)
            if description is None and field == 'children':
                if '/dt/children' in item.key:
                    description = ('Label for a displayed value.', None)
                elif '/dd/children' in item.key:
                    description = ('Value associated with a displayed label.', None)
            if field == 'prompt' and 'correctIndex' in fields:
                # Some short choices are emitted separately by short_display.
                # Reconnect them through their actual enclosing array only.
                for key in ('choices', 'options'):
                    array = fields.get(key)
                    if array is not None and array.type == 'array':
                        prompt = _static(value, data, literal)
                        for child in array.named_children:
                            option = _static(child, data, literal)
                            if option:
                                evidence.setdefault('options', {}).setdefault(option, set()).add(prompt)
            # Some quizzes store each choice inside a separate record.
            if field == 'text' and {'isCorrect', 'feedback'} <= fields.keys():
                array = pair.parent.parent
                prop = array.parent if array is not None and array.type == 'array' else None
                if prop is not None and prop.type == 'pair' and name(prop.child_by_field_name('key'), data) in _CHOICE_FIELDS:
                    parent = _fields(prop.parent, data, name)
                    prompt = _static(parent.get('prompt'), data, literal)
                    if prompt:
                        description = ('Possible answer to a law school question. Preserve its claims as written.', prompt)
            if field == 'definition' and {'category', 'term'} <= fields.keys():
                # The visible-data collector emits terms separately, without a group.
                term = _static(fields['term'], data, literal)
                if term:
                    evidence.setdefault('terms', {}).setdefault(term, set()).add(
                        _describe('term', fields, data, literal))
            sites.setdefault(identity, set()).add(description)


def shared_verified_role(candidate, evidence):
    """Permit only unanimously verified persuasion-range occurrences."""
    found = evidence.get(_KEY, {}).get((candidate.source, candidate.expanded), set())
    expected = ('Persuasion weight range for the argument; not body weight.', None)
    return expected[0] if found == {expected} else None


def describe(entry, candidate, evidence):
    """Return only an unambiguous meaning and its same-record question/title."""
    if entry.get('context_kind') == 'shared':
        return None, None
    role_proposals=evidence.get(_PLAYER_ROLES,{}).get((candidate.source,candidate.expanded),set())
    verified={role for role,proof in role_proposals if proof in evidence.get(_PLAYER_PROOF,set())}
    if (len(verified)==1 and len(role_proposals)==1 and
            evidence.get(_PLAYER_COUNT,{}).get((candidate.source,candidate.expanded))==1 and
            (candidate.key.startswith('renderer/TutorialManager/tutorial/') or candidate.key == 'renderer/TrialView/visible sentence/text')):
        return next(iter(verified)), None
    found = evidence.get(_KEY, {}).get((candidate.source, candidate.expanded), set())
    if candidate.key.endswith('/visible data/term') and not found:
        found = evidence.get('terms', {}).get(candidate.source, set())
    if candidate.key.endswith('/verified education option') and not found:
        prompts = evidence.get('options', {}).get(candidate.source, set())
        if len(prompts) == 1 and None not in prompts:
            return ('Law school answer choice. Preserve the exact claim, including any logical flaw. Do not solve the question.',
                    next(iter(prompts)))
    if len(found) > 1 and None not in found:
        # Combine only independently verified objection sites; never resolve a conflict by name alone.
        prefix = 'Ground for a courtroom objection to the '
        if all(value[0].startswith(prefix) for value in found):
            specific = {value[0] for value in found if 'question/answer' not in value[0]}
            if len(specific) <= 1:
                usage = next(iter(specific)) if specific else next(iter(found))[0]
                hints = {hint for role, hint in found if hint and role == usage}
                return usage, next(iter(hints)) if len(hints) == 1 else None
    if len(found) > 1:
        return None, None
    if None in found:
        found = set()
    if not found:
        outcomes = evidence.get(_OUTCOME_KEY, {}).get((candidate.source, candidate.expanded), set())
        if len(outcomes) == 1:
            return next(iter(outcomes)), None
        events = evidence.get(_EVENT_KEY, {}).get((candidate.source, candidate.expanded), set())
        if len(events) == 1:
            return next(iter(events)), None
        return None, None
    usage, hint = next(iter(found))
    return usage, hint if hint != candidate.source else None


def allow_reference(target_candidate, neighbor_candidate):
    """Do not treat answers, scoring or another array object's text as context."""
    if target_candidate.group == neighbor_candidate.group and target_candidate.branches and neighbor_candidate.branches:
        # The two sides of a conditional never appear together. Keep shared
        # text outside the condition and references within the same branch.
        arms = dict(target_candidate.branches)
        if any(test in arms and arms[test] != arm for test, arm in neighbor_candidate.branches):
            return False
    target = target_candidate.key.rsplit('/', 1)[-1]
    neighbor = neighbor_candidate.key.rsplit('/', 1)[-1]
    group = target_candidate.group
    if (isinstance(group, tuple) and len(group) > 1 and group[1] in {'sequence', 'case sequence'}
            and neighbor_candidate.group == group and target in {'text', 'question', 'answer', 'line', 'statement'}
            and neighbor in {'text', 'question', 'answer', 'line', 'statement'}):
        return True
    if (target == 'issue' and neighbor in {'holding', 'reasoning'}
            and target_candidate.group == neighbor_candidate.group
            and target_candidate.key.startswith('renderer/LawSchoolDashboard/')):
        return False
    if target == 'text' and neighbor == 'impact' and target_candidate.group == neighbor_candidate.group:
        return False
    if neighbor in _ANSWER_FIELDS or neighbor in {'safeAnswer', 'trapAnswer'}:
        return False
    if target in _CHOICE_FIELDS | _QUESTION_FIELDS | {'answer', 'a', 'intent', 'safeAnswer', 'trapAnswer'}:
        if not (group == neighbor_candidate.group and isinstance(group, tuple) and len(group) > 1 and group[1] == 'object'):
            return False
        if target in _CHOICE_FIELDS:
            return neighbor in {'stem', 'prompt'}
        if target in {'answer', 'a', 'intent', 'safeAnswer', 'trapAnswer'}:
            return neighbor in {'question', 'q'}
        return False
    return True
