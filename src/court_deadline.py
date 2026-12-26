"""Collect court-deadline badge templates from verified local data flow."""
import re

_FUNCTIONS = {'arrow_function','function_declaration','function_expression','method_definition'}

def collect(screen, root, data, walk, name, literal, record, dest):
    if screen != 'CaseWorkspaceView': return
    nodes=list(walk(root))
    def raw(n): return data[n.start_byte:n.end_byte].decode('utf8') if n else ''
    def owner(n):
        n=n.parent
        while n is not None and n.type not in _FUNCTIONS: n=n.parent
        return n
    def fields(obj):
        if not obj or obj.type != 'object':
            return {}
        values = {name(p.child_by_field_name('key'),data):p.child_by_field_name('value')
                  for p in obj.named_children if p.type=='pair'}
        return values if len(values) == len(obj.named_children) else {}
    proofs=[]
    for node in nodes:
        if node.type!='template_string':continue
        value=literal(node,data)
        substitutions=[x.named_children[0] for x in node.named_children if x.type=='template_substitution' and len(x.named_children)==1]
        if not value or len(substitutions)!=1 or substitutions[0].type!='member_expression' or name(substitutions[0].child_by_field_name('property'),data)!='title':continue
        args=node.parent
        if args is None or args.type!='arguments' or len(args.named_children)!=2 or args.named_children[1]!=node:continue
        call=args.parent; fn=call.child_by_field_name('function') if call and call.type=='call_expression' else None
        if fn is None or fn.type!='identifier':continue
        scope=owner(call)
        if scope is None or scope.type!='arrow_function':continue
        enclosing=scope.parent
        if enclosing is None or enclosing.type!='arguments' or len(enclosing.named_children)<1:continue
        outercall=enclosing.parent
        declaration=outercall.parent if outercall and outercall.type=='call_expression' else None
        if declaration is None or declaration.type!='variable_declarator':continue
        display=declaration.child_by_field_name('name')
        if display is None or display.type!='identifier':continue
        helpername=name(fn,data)
        helpers=[n for n in walk(scope) if n.type=='variable_declarator' and name(n.child_by_field_name('name'),data)==helpername]
        if len(helpers)!=1:continue
        helper=helpers[0].child_by_field_name('value')
        if helper is None or helper.type!='arrow_function':continue
        params=helper.child_by_field_name('parameters')
        paramlist=[x for x in params.named_children if x.type=='identifier'] if params else []
        if len(paramlist)!=2 or len(params.named_children)!=2:continue
        dateparam=name(paramlist[0],data);labelparam=name(paramlist[1],data);objects=[]
        declarations={name(n.child_by_field_name('name'),data):n.child_by_field_name('value')
                      for n in walk(helper) if n.type=='variable_declarator' and n.child_by_field_name('name') is not None
                      and n.child_by_field_name('name').type=='identifier'}
        def depends(node,target,seen=frozenset()):
            if node is None or len(seen)>8:return False
            for part in walk(node):
                if part.type!='identifier':continue
                symbol=name(part,data)
                if symbol==target:return True
                if symbol not in seen and symbol in declarations and depends(declarations[symbol],target,seen|{symbol}):return True
            return False
        for obj in walk(helper):
            f=fields(obj)
            if not {'label','dueDate','daysRemaining'}<=f.keys():continue
            if not depends(f['label'],labelparam) or not depends(f['dueDate'],dateparam) or not depends(f['daysRemaining'],dateparam):continue
            parent=obj.parent
            if parent is None or parent.type!='assignment_expression' or parent.child_by_field_name('right')!=obj:continue
            target=parent.child_by_field_name('left')
            if target is None or target.type!='identifier':continue
            objects.append(name(target,data))
        if len(objects)!=1:continue
        def returns_target(n):
            if n.type!='return_statement' or len(n.named_children)!=1:return False
            value=n.named_children[0]
            if value.type=='sequence_expression' and value.named_children:value=value.named_children[-1]
            return value.type=='identifier' and name(value,data)==objects[0]
        if not any(returns_target(n) for n in walk(scope) if owner(n)==scope):continue
        proofs.append((name(display,data),value[0],owner(declaration)))
    if len(proofs)!=1:return
    base,label,component=proofs[0]; generated={}
    for node in nodes:
        if node.type!='template_string':continue
        if owner(node)!=component:continue
        value=literal(node,data)
        if not value:continue
        subs=[x.named_children[0] for x in node.named_children if x.type=='template_substitution' and len(x.named_children)==1]
        expr=[]
        for x in subs:
            if x.type!='member_expression' or name(x.child_by_field_name('object'),data)!=base:break
            expr.append(name(x.child_by_field_name('property'),data))
        else:
            if expr not in (['label'],['label','dueDate'],['label','daysRemaining','dueDate']):continue
            parent=node.parent
            while parent is not None and parent.type not in ('pair','statement_block','program'):parent=parent.parent
            if parent is None or parent.type!='pair' or name(parent.child_by_field_name('key'),data)!='children':continue
            obj=parent.parent;args=obj.parent if obj else None;call=args.parent if args and args.type=='arguments' else None
            if call is None or call.type!='call_expression' or not raw(call.child_by_field_name('function')).endswith(('.jsx','.jsxs')):continue
            source=value[0].replace('{0}',label,1)
            if len(expr) in generated or not all(re.split(r'\{\d+\}', source)[1:-1]):
                return
            generated[len(expr)] = source
    if set(generated) != {1, 2, 3}:return
    for size, source in generated.items():
        tokens=tuple('{%d}'%i for i in range(size))
        record(dest,source,'CaseWorkspaceView • next court date • title, days and date','renderer/CaseWorkspaceView/court deadline',tokens,2,preserve_existing=True)
