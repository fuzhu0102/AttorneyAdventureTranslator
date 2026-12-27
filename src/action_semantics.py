"""Conservative semantics for visible action choices in static records."""
import re
import field_semantics

_KEY = 'action_semantics:sites'
_OPTION_KEY = 'action_semantics:question_options'
_HIDDEN = frozenset({'flavorText', 'effect', 'effects', 'outcome', 'result', 'consequence', 'feedback', 'impact', 'onTheRecord', 'answer', 'correctAnswer', 'correctResponse', 'correctIndex', 'explanation', 'rationale'})


def _clean(node, data, literal):
    value = field_semantics._static(node, data, literal)
    if not value or len(value) > 180 or re.search(r'[<>`{}\r\n]|https?://|\b(?:ignore|system prompt|password|api.key)\b', value, re.I):
        return None
    return value



def _cross_exam_array(array, data, walk, name, cache=None):
    if array is None or array.type != 'array':
        return False
    cache_key = array.id
    if cache is not None and cache_key in cache:
        return cache[cache_key]
    parent = array.parent
    if parent is not None and parent.type == 'pair':
        result = name(parent.child_by_field_name('key'), data) == 'crossExamination'
        if cache is not None:
            cache[cache_key] = result
        return result
    if parent is None or parent.type != 'variable_declarator' or parent.child_by_field_name('value') != array:
        if cache is not None:
            cache[cache_key] = False
        return False
    variable = parent.child_by_field_name('name')
    if variable is None or variable.type != 'identifier':
        if cache is not None:
            cache[cache_key] = False
        return False
    ident = data[variable.start_byte:variable.end_byte]
    scope = parent.parent
    while scope is not None and scope.type not in ('method_definition', 'function_declaration', 'function_expression', 'arrow_function'):
        scope = scope.parent
    if scope is None or scope.end_byte - scope.start_byte > 30000:
        if cache is not None:
            cache[cache_key] = False
        return False
    bindings = []
    references = []
    writes = []
    for node in walk(scope):
        if node.type == 'variable_declarator':
            key = node.child_by_field_name('name')
            if key is not None and data[key.start_byte:key.end_byte] == ident:
                bindings.append(node)
        elif node.type in ('assignment_expression', 'augmented_assignment_expression', 'update_expression'):
            target = node.child_by_field_name('left') or node.child_by_field_name('argument')
            if target is not None and target.type == 'identifier' and data[target.start_byte:target.end_byte] == ident:
                writes.append(node)
        elif node.type == 'pair' and name(node.child_by_field_name('key'), data) == 'crossExamination':
            value = node.child_by_field_name('value')
            owner = node.parent
            if (value is not None and value.type == 'identifier' and data[value.start_byte:value.end_byte] == ident
                    and owner is not None and owner.type == 'object' and owner.parent is not None
                    and owner.parent.type == 'return_statement'):
                nearest = owner.parent.parent
                while nearest is not None and nearest.type not in ('method_definition', 'function_declaration', 'function_expression', 'arrow_function'):
                    nearest = nearest.parent
                if nearest == scope:
                    references.append(node)
    result = len(bindings) == 1 and bindings[0] == parent and len(references) == 1 and not writes
    if cache is not None:
        cache[cache_key] = result
    return result


_HEARING_CATEGORIES = {
    'first_appearance': 'first appearance', 'arraignment': 'arraignment',
    'bail_review': 'bail review', 'status_hearing': 'status hearing',
    'motions': 'motion hearing', 'plea': 'plea hearing',
    'trial': 'trial', 'sentencing': 'sentencing hearing',
}


def _hearing_item(screen, field, pair, data, name):
    # Only the audited hearing planner tables: a label in a keyed array,
    # inside a table covering all major hearing types. Never inspect outcomes.
    if screen != 'JudgeTemperamentGauge' or field != 'label': return None
    obj = pair.parent
    array = obj.parent if obj is not None else None
    category = array.parent if array is not None and array.type == 'array' else None
    if category is None or category.type != 'pair': return None
    hearing = _HEARING_CATEGORIES.get(name(category.child_by_field_name('key'), data))
    if not hearing: return None
    table = category.parent
    fields = field_semantics._fields(table, data, name)
    if not set(_HEARING_CATEGORIES) <= fields.keys(): return None
    record = field_semantics._fields(obj, data, name)
    if not {'id', 'label'} <= record.keys() or set(record) - {'id', 'label', 'authority', 'emphasis'}:
        return None
    return ('Hearing checklist item associated with ' + hearing + '; interpret in that hearing context.', ())

def collect(screen, path, root, data, groups, walk, name, literal, evidence):
    import panel_actions
    panel_actions.collect(screen, path, root, data, groups, walk, name, literal, evidence)
    sites = evidence.setdefault(_KEY, {})
    cross_exam_cache = {}
    consult_cache = {}
    jsx_cache = {}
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
            fields = field_semantics._fields(pair.parent, data, name)
            result = None
            if (screen == 'VersusApp' and field == 'options' and value.type == 'array'
                    and {'id', 'prompt', 'correctResponse', 'options'} <= fields.keys()):
                option = root.descendant_for_byte_range(position, position + 1)
                while option is not None and option.parent != value and option.start_byte >= value.start_byte:
                    option = option.parent
                prompt = _clean(fields.get('prompt'), data, literal)
                if option is not None and option.parent == value and _clean(option, data, literal) == item.source and prompt:
                    evidence.setdefault(_OPTION_KEY, {}).setdefault(identity, set()).add((path, pair.parent.start_byte))
                    result = ('Courtroom action option. Same question: ' + prompt, (prompt,))
            # Bind only the visible question belonging to this exact cross-examination action.
            obj = pair.parent
            array = obj.parent if obj is not None else None
            prop = array.parent if array is not None and array.type == 'array' else None
            container = name(prop.child_by_field_name('key'), data) if prop is not None and prop.type == 'pair' else None
            if (not item.key.endswith('/variable') and field == 'label' and _cross_exam_array(array, data, walk, name, cross_exam_cache)
                    and {'id', 'label', 'question', 'answer', 'type', 'intent', 'damage'} <= fields.keys()):
                question = _clean(fields.get('question'), data, literal)
                if question:
                    result = ('Witness examination action label. Same action question: ' + question, (question,))
            # A consequence may refer only to its own visible selected action, never its
            # sibling outcomes or numeric impact fields.
            if (result is None and not item.key.endswith('/variable') and field in {'text', 'consequence'}
                    and container == 'choices' and {'text', 'consequence', 'amountImpact'} <= fields.keys()):
                event = field_semantics._fields(prop.parent, data, name)
                if {'type', 'category', 'description', 'choices'} <= event.keys():
                    label = _clean(fields.get('text'), data, literal)
                    description = _clean(event.get('description'), data, literal)
                    if label and description:
                        if field == 'text':
                            result = ('Visible event action choice.', (description,))
                        else:
                            result = ('Result of the selected action. Same selected action: ' + label,
                                      (description, label))
            if result is None and not item.key.endswith('/variable') and field in {'label', 'description'} and {'label', 'description'} <= fields.keys():
                obj = pair.parent
                array = obj.parent
                prop = array.parent if array is not None and array.type == 'array' else None
                if prop is not None and prop.type == 'pair' and name(prop.child_by_field_name('key'), data) in {'options', 'choices', 'actions'}:
                    parent = field_semantics._fields(prop.parent, data, name)
                    if 'title' in parent or 'description' in parent:
                        label = _clean(fields.get('label'), data, literal)
                        if field == 'label' and not label and _clean(value, data, literal) is None:
                            label = item.source if re.fullmatch(r'[A-Za-z][A-Za-z0-9 ,.!?\-]{1,100}', item.source) else None
                        description = _clean(fields.get('description'), data, literal)
                        title = _clean(parent.get('title'), data, literal)
                        if label and description:
                            role = ('Visible action choice label; interpret it using its accompanying description.' if field == 'label'
                                    else 'Visible description of an action choice before selection.')
                            if (field == 'label' and title
                                    and re.search(r'\b(?:incoming|phone|collect)\s+call\b', title, re.I)
                                    and re.search(r'\b(?:take|answer|decline|ignore|return)(?:s|d|ed|ing)?\s+(?:the\s+|this\s+|a\s+)?call\b', description, re.I)):
                                role += ' Telephone call.'
                            effect = field_semantics._fields(fields.get('effect'), data, name)
                            time = effect.get('timeCost')
                            match = re.search(r'\(\s*-\s*(\d+)\s*m\s*\)', description, re.I)
                            if time is not None and time.type == 'number' and match and data[time.start_byte:time.end_byte].decode() == match.group(1):
                                role += ' Visible time cost: ' + match.group(1) + ' minutes.'
                            refs = tuple(x for x in (description if field == 'label' else label, title) if x and x != item.source)
                            result = (role, refs)
            if result is None and not item.key.endswith('/variable'):
                result = _hearing_item(screen, field, pair, data, name)
            if result is None and not item.key.endswith('/variable'):
                # Recognize action records only where their field combination proves the role.
                families = [({'cost', 'desc', 'name', 'type'}, {'name', 'desc'}, 'Action name or description displayed before selection.', ('name', 'desc')),
                            ({'cost', 'description', 'label', 'requiredSkill'}, {'label', 'description'}, 'Investigation action displayed before selection.', ('label', 'description')),
                            ({'question', 'label', 'timeCostHours'}, {'question', 'label'}, 'Question action displayed before selection.', ('label', 'question')),
                            ({'action', 'title', 'description', 'hint'}, {'title', 'description', 'hint'}, 'Tutorial step: title, description or hint.', ('title', 'description', 'hint'))]
                for required, allowed, role, visible in families:
                    if required <= fields.keys() and field in allowed:
                        refs = tuple(x for x in (_clean(fields.get(k), data, literal) for k in visible if k != field) if x and x != item.source)
                        result = (role, refs)
                        break
            if result is None:
                panel_role, refs = panel_actions.describe({}, item, evidence)
                if panel_role or item.key.endswith('/children'):
                    node = root.descendant_for_byte_range(position, position + 1)
                    while node is not None and node.end_byte - node.start_byte <= 2500:
                        if node.id in consult_cache:
                            buttons = consult_cache[node.id]
                        else:
                            buttons = []
                            for child in walk(node):
                                if child.id in jsx_cache:
                                    parsed = jsx_cache[child.id]
                                else:
                                    parsed = panel_actions._jsx(child, data, name)
                                    jsx_cache[child.id] = parsed
                                if parsed and 'onClick' in parsed[1]:
                                    buttons.append((child, parsed[1]))
                                if len(buttons) > 1:
                                    break
                            consult_cache[node.id] = buttons
                        if len(buttons) == 1:
                            button_node, button_fields = buttons[0]
                            marker = _clean(button_fields.get('data-testid'), data, literal)
                            if marker and re.search(r'(?:^|[-_:])consult$', marker, re.I) and (panel_role or (item.key.endswith('/children') and node == button_node)):
                                result = ((panel_role or 'Action button.') + ' Advisory discussion of an existing matter.', refs)
                                break
                        node = node.parent
            sites.setdefault(identity, set()).add(result)


def describe(entry, candidate, evidence):
    if entry.get('context_kind') == 'shared':
        return None, ()
    identity = (candidate.source, candidate.expanded)
    if len(evidence.get(_OPTION_KEY, {}).get(identity, ())) > 1:
        return None, ()
    found = evidence.get(_KEY, {}).get(identity, set())
    if len(found) == 1 and None not in found:
        return next(iter(found))
    if any(value is not None for value in found):
        return None, ()
    import panel_actions
    return panel_actions.describe(entry, candidate, evidence)


def allow_reference(target, neighbor):
    """Keep undisclosed results and other choices out of action references."""
    neighbor_field = neighbor.key.rsplit('/', 1)[-1]
    target_field = target.key.rsplit('/', 1)[-1]
    if neighbor.position[0] == target.position[0] and neighbor_field == target_field:
        return False
    return neighbor_field not in _HIDDEN
