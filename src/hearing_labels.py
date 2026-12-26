"""Display-only labels generated for case hearings and clerk tasks."""
from collections import defaultdict
import re
KEY = 'renderer/CaseWorkspaceView/hearing and clerk labels'
_SITES = tuple(re.compile(rb'(className:"' + re.escape(cls) + rb'",children:[\w$]+\.' + field + rb'(?![\w$.])(?=\}))') for cls,field in (
    (b'font-semibold text-slate-100 text-sm',b'title'),
    (b'text-[color:var(--color-text-primary)] text-xs font-medium',b'title'),
    (b'text-[color:var(--color-text-primary)]',b'label'),
    (b'timeline-entry-title',b'title')))

def collect(screen,data,record,dest,root=None):
    if screen != 'Main game': return
    import game
    if root is None: root=game._parse(data,'hearing-labels.js').root_node
    nodes=list(game._walk(root))
    def raw(n): return data[n.start_byte:n.end_byte] if n else b''
    def text(n):
        value=game._literal(n,data) if n and n.type=='string' else None
        return value[0] if value and not value[1] else None
    def props(n):
        if not n or n.type != 'object' or any(p.type != 'pair' for p in n.named_children):
            return {}
        result = {game._name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                  for p in n.named_children}
        return result if len(result) == len(n.named_children) else {}
    def modified(fun, ident):
        for node in game._walk(fun):
            if node.type in ('assignment_expression', 'augmented_assignment_expression', 'update_expression'):
                left = node.child_by_field_name('left') or node.child_by_field_name('argument')
                if left and left.type == 'identifier' and raw(left) == raw(ident):
                    return True
        return False
    def scope(n): return game._scope(n)
    def parent_scope(n): return scope(n.parent) if n and n.parent else None
    bindings={}
    for n in nodes:
        if n.type=='variable_declarator':
            ident=n.child_by_field_name('name'); value=n.child_by_field_name('value')
            if ident and ident.type=='identifier' and value: bindings.setdefault((scope(n).id,raw(ident)),[]).append((n,value))
    def resolve(n):
        if not n or n.type!='identifier': return None
        cur=scope(n)
        while cur:
            params=cur.child_by_field_name('parameters') or cur.child_by_field_name('parameter')
            if params and any(x.type=='identifier' and raw(x)==raw(n) for x in game._walk(params)): return None
            vals=bindings.get((cur.id,raw(n)),[])
            if vals: return vals[0] if len(vals)==1 else None
            cur=parent_scope(cur)
        return None
    def function_of(n):
        while n and n.type not in ('arrow_function','function_declaration','function_expression'): n=n.parent
        return n
    def args(call):
        a=call.child_by_field_name('arguments')
        return a.named_children if a else []
    def member(n,property): return n and n.type=='member_expression' and game._name(n.child_by_field_name('property'),data)==property
    def record_values(values):
        for value in values or ():
            if isinstance(value, str) and value.strip() and len(value) <= 100:
                record(dest,value,'Case calendar • hearing or clerk task label',KEY,(),2,preserve_existing=True)
    # Map lookup -> argument of the lexically bound calendar writer. The
    # writer must push the very object containing that parameter as its title.
    helpers={}
    for call in nodes:
        if call.type!='call_expression':continue
        fn=call.child_by_field_name('function')
        if not member(fn,'push') or not member(fn.child_by_field_name('object'),'calendar'):continue
        aa=args(call)
        if len(aa)!=1:continue
        bound=resolve(aa[0]); obj=bound[1] if bound else aa[0]; f=props(obj)
        if text(f.get('category'))!='court' or not {'title','date','status'}<=f.keys():continue
        fun=function_of(call);params=fun.child_by_field_name('parameters') if fun else None
        if not params or f['title'].type != 'identifier': continue
        indices = [i for i, param in enumerate(params.named_children)
                   if param.type == 'identifier' and raw(param) == raw(f['title'])]
        if len(indices) != 1 or modified(fun, f['title']): continue
        if function_of(obj)!=fun or any(n.type=='variable_declarator' and raw(n.child_by_field_name('name'))==raw(f['title']) for n in game._walk(fun)):continue
        decl=fun.parent
        if not decl or decl.type!='variable_declarator':continue
        helpers[decl.id]=indices[0]
    map_sets=[]
    for call in nodes:
        if call.type!='call_expression':continue
        bound=resolve(call.child_by_field_name('function')); aa=args(call)
        if not bound or bound[0].id not in helpers or len(aa)<=helpers[bound[0].id]:continue
        lookup=resolve(aa[helpers[bound[0].id]]); expr=lookup[1] if lookup else None
        if lookup and modified(function_of(call) or root, aa[helpers[bound[0].id]]): continue
        if not expr or expr.type!='binary_expression' or raw(expr.child_by_field_name('operator'))!=b'||':continue
        left=expr.child_by_field_name('left'); fallback=text(expr.child_by_field_name('right'))
        obj=left.child_by_field_name('object') if left and left.type=='subscript_expression' else None
        fields=props(obj)
        vals=[text(v) for v in fields.values()]
        if obj and 2<=len(fields)<=20 and len(fields)==len(obj.named_children):
            map_sets.append([value for value in vals+[fallback] if value is not None])
    if len(map_sets)==1: record_values(map_sets[0])
    # A formatter switch is eligible only when the same lexical function is
    # used both to produce a task-summary label and inside JSX children.
    switches={}
    for decl,val in (v for values in bindings.values() for v in values):
        if val.type!='arrow_function':continue
        switches_in=[n for n in game._walk(val) if n.type=='switch_statement' and function_of(n)==val]
        if len(switches_in)!=1:continue
        switch=switches_in[0]
        params=val.child_by_field_name('parameters') or val.child_by_field_name('parameter')
        param_list=params.named_children if params and params.type=='formal_parameters' else ([params] if params else [])
        selector=switch.child_by_field_name('value')
        if selector and selector.type=='parenthesized_expression' and len(selector.named_children)==1: selector=selector.named_children[0]
        if len(param_list)!=1 or not selector or selector.type!='identifier' or raw(selector)!=raw(param_list[0]) or modified(val,selector):continue
        cases=[n for n in switch.named_children if n.type=='switch_body']
        if not cases:continue
        rows=[x for x in cases[0].named_children if x.type=='switch_case']; vals=[]
        for row in rows:
            returns=[x for x in row.named_children if x.type=='return_statement']
            if len(returns)!=1 or len(returns[0].named_children)!=1: continue
            v=text(returns[0].named_children[0])
            if v is not None: vals.append(v)
        if 2<=len(rows)<=20 and vals:switches[decl.id]=vals
    calls={k:[] for k in switches}
    for call in nodes:
        if call.type!='call_expression':continue
        bound=resolve(call.child_by_field_name('function')); aa=args(call)
        if bound and bound[0].id in calls and len(aa)==1 and member(aa[0],'type'):calls[bound[0].id].append(call)
    found=[]
    for ident,sites in calls.items():
        has_jsx=False;has_summary=False
        for call in sites:
            node=call.parent
            while node and node.type not in ('arrow_function','function_declaration','function_expression'):
                if node.type=='pair' and game._name(node.child_by_field_name('key'),data)=='children':
                    obj=node.parent
                    outer=obj.parent if obj else None
                    render=outer.parent if outer and outer.type=='arguments' else None
                    renderer=render.child_by_field_name('function') if render and render.type=='call_expression' else None
                    if props(obj).get('children') == node.child_by_field_name('value') and (member(renderer,'jsx') or member(renderer,'jsxs')): has_jsx=True
                if node.type=='variable_declarator':
                    binding=node.child_by_field_name('name'); fun=function_of(node)
                    if binding and fun and any(x.type=='pair' and game._name(x.child_by_field_name('key'),data)=='label' and raw(x.child_by_field_name('value'))==raw(binding) and resolve(x.child_by_field_name('value')) and resolve(x.child_by_field_name('value'))[0].id==node.id for x in game._walk(fun)):
                        has_summary=True
                node=node.parent
        if has_jsx and has_summary:found.append(switches[ident])
    if len(found)==1:record_values(found[0])
def aliases(translated):
    groups=defaultdict(set)
    for item,value in translated:
        if item.key==KEY and value:groups[item.source].add(value)
    return [[k,next(iter(v))] for k,v in groups.items() if len(v)==1]
def patch(data,name):
    if '/CaseWorkspaceView-' not in name.replace('\\','/'): return data
    for site in _SITES:
        matches = list(site.finditer(data))
        if len(matches) == 1:
            m = matches[0]
            data = data[:m.start()] + b'"data-aat-hearing-label":true,' + data[m.start():]
    return data
RENDERER = r"""
const hearingLabelMap = new Map(localization.hearingLabels || []);
function hearingLabelChildren(tag, props) {
 if (!props || props['data-aat-hearing-label'] !== true || typeof props.children !== 'string') return;
 return hearingLabelMap.get(props.children);
}
"""
