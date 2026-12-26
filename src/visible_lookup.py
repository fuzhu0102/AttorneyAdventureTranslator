"""Static lookup and component-property values proven to reach JSX text."""
_VISIBLE = {'children', 'title', 'aria-label', 'aria-description', 'alt'}

def candidates(root, data, walk, name, literal, scope, jsx_parts, aliases):
    nodes = list(walk(root))
    declarations = {}
    for node in nodes:
        if node.type != 'variable_declarator': continue
        ident, value = node.child_by_field_name('name'), node.child_by_field_name('value')
        if ident is not None and ident.type == 'identifier' and value is not None:
            declarations.setdefault((scope(node).id, name(ident,data)), []).append(value)
    def resolve(node):
        if node is None: return None
        if node.type != 'identifier': return node
        current=scope(node)
        while current is not None:
            matches=declarations.get((current.id,name(node,data)),[])
            params=current.child_by_field_name('parameters') or current.child_by_field_name('parameter')
            shadowed=params is not None and any(x.type=='identifier' and name(x,data)==name(node,data) for x in walk(params))
            if matches: return matches[0] if len(matches)==1 else None
            if shadowed or current.parent is None: return None
            current=scope(current.parent)
        return None
    components={}
    for (scope_id, ident), values in declarations.items():
        if len(values)!=1 or values[0].type!='arrow_function': continue
        fn=values[0]; params=fn.child_by_field_name('parameters')
        if params is None or len(params.named_children)!=1 or params.named_children[0].type!='object_pattern': continue
        bindings={name(p.child_by_field_name('value'),data):name(p.child_by_field_name('key'),data)
                  for p in params.named_children[0].named_children if p.type=='pair_pattern' and p.child_by_field_name('value') is not None and p.child_by_field_name('value').type=='identifier'}
        for child in walk(fn):
            jsx=jsx_parts(child,data,aliases) if child.type=='call_expression' else None
            if jsx is None or jsx[1].type!='object': continue
            for pair in jsx[1].named_children:
                if pair.type!='pair' or name(pair.child_by_field_name('key'),data) not in _VISIBLE: continue
                val=pair.child_by_field_name('value')
                if val is not None and val.type=='identifier' and name(val,data) in bindings:
                    components.setdefault((scope_id,ident),set()).add(bindings[name(val,data)])
    def branch_lookups(node):
        """Visit only expression positions that can contribute rendered text."""
        if node is None: return
        if node.type == 'subscript_expression':
            yield node
        elif node.type == 'ternary_expression':
            yield from branch_lookups(node.child_by_field_name('consequence'))
            yield from branch_lookups(node.child_by_field_name('alternative'))
        elif node.type in ('parenthesized_expression', 'array'):
            for child in node.named_children:
                yield from branch_lookups(child)
        elif node.type == 'binary_expression':
            operator = node.child_by_field_name('operator')
            op = data[operator.start_byte:operator.end_byte] if operator is not None else b''
            if op == b'??':
                yield from branch_lookups(node.child_by_field_name('left'))
                yield from branch_lookups(node.child_by_field_name('right'))
            elif op in (b'&&', b'||'):
                yield from branch_lookups(node.child_by_field_name('right'))
    def lookup_values(value):
        table=resolve(value.child_by_field_name('object'))
        if table is None or table.type!='object' or not table.named_children: return []
        values=[p.child_by_field_name('value') for p in table.named_children if p.type=='pair']
        if len(values)!=len(table.named_children) or not all(v is not None and v.type=='string' and literal(v,data) and len(literal(v,data)[0])<=240 for v in values): return []
        return values
    for node in nodes:
        jsx=jsx_parts(node,data,aliases) if node.type=='call_expression' else None
        if jsx is None or jsx[1].type!='object': continue
        tag,props=jsx
        component_fields=set()
        if tag.type=='identifier':
            current=scope(node)
            while current is not None:
                component_fields=components.get((current.id,name(tag,data)),set())
                if component_fields or current.parent is None: break
                current=scope(current.parent)
        for pair in props.named_children:
            if pair.type!='pair': continue
            key=name(pair.child_by_field_name('key'),data); value=pair.child_by_field_name('value')
            if value is None: continue
            if (key in _VISIBLE or key in component_fields) and value.type=='subscript_expression':
                for v in lookup_values(value): yield ('display lookup instruction' if key == 'instruction' and key not in _VISIBLE else 'display lookup'), v
            elif key in _VISIBLE or key in component_fields:
                for branch in branch_lookups(value):
                    for v in lookup_values(branch): yield 'display branch label', v
            if key in component_fields and value.type=='ternary_expression':
                for v in (value.child_by_field_name('consequence'),value.child_by_field_name('alternative')):
                    if v is not None and v.type=='string' and literal(v,data): yield 'display property',v
