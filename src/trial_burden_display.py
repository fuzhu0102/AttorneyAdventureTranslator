"""Scoped display values for proven TrialView burden templates."""
import re

KEY = 'renderer/TrialView/burden display value'
DOMAINS = ({'the plaintiff', 'the state'}, {'a preponderance of the evidence', 'beyond a reasonable doubt'})
def indexes(source):
    if not isinstance(source, str): return ()
    if (source.startswith('The law begins with a presumption:')
            and ' proves every element ' in source and source.count('{') == 2):
        return (0, 1)
    if (source.startswith('The defendant is presumed innocent.')
            and ' proves every element of ' in source and ' bears that burden' in source
            and source.count('{') == 4):
        return (0, 2, 3)
    return ()


def sites(root, data, walk, name, literal):
    nodes=list(walk(root)); found=[]
    for template in nodes:
        if template.type != 'template_string': continue
        value=literal(template,data)
        if value is None or not indexes(value[0]): continue
        owner=template.parent
        while owner is not None and owner.type not in {'arrow_function','function_declaration','function_expression'}: owner=owner.parent
        if owner is None: continue
        local=list(walk(owner))
        for part in template.named_children:
            if part.type != 'template_substitution' or len(part.named_children)!=1: continue
            expr=part.named_children[0]
            if expr.type != 'identifier': continue
            ident=name(expr,data)
            origins={ident}
            declarations=[n for n in local if n.type=='variable_declarator' and name(n.child_by_field_name('name'),data)==ident]
            if len(declarations)!=1: continue
            d=declarations[0]; val=d.child_by_field_name('value')
            if d.start_byte>=expr.start_byte or val is None: continue
            # Capitalized party comes only from the verified local party binding.
            if val.type == 'binary_expression':
                text=data[val.start_byte:val.end_byte].decode('utf8')
                m=re.fullmatch(r'([A-Za-z_$][\w$]*)\.charAt\(0\)\.toUpperCase\(\)\+\1\.slice\(1\)',text)
                if not m: continue
                origins.add(m[1])
                origin=[n for n in local if n.type=='variable_declarator' and name(n.child_by_field_name('name'),data)==m[1]]
                if len(origin)!=1 or origin[0].start_byte>=d.start_byte: continue
                val=origin[0].child_by_field_name('value')
            if val is None or val.type!='ternary_expression': continue
            arms=[val.child_by_field_name(x) for x in ('consequence','alternative')]
            if any(a is None or a.type!='string' for a in arms): continue
            vals=[literal(a,data) for a in arms]
            if any(v is None or v[1] for v in vals) or {v[0].lower() for v in vals} not in DOMAINS: continue
            if any(n.type in {'assignment_expression','augmented_assignment_expression','update_expression'} and name(n.child_by_field_name('left') or n.child_by_field_name('argument'),data) in origins for n in local): continue
            found.append((expr, {v[0].lower() for v in vals}))
    return found

def collect(screen,root,data,walk,name,literal,record,dest):
    if screen != 'TrialView': return
    values=set().union(*(v for _,v in sites(root,data,walk,name,literal)))
    for value in sorted(values): record(dest,value,'TrialView • burden display',KEY,(),2,preserve_existing=True)

def rules(translated):
    values={}
    allowed=set().union(*DOMAINS)
    for item,value in translated:
        if item.key == KEY and item.source in allowed and not item.expanded: values.setdefault(item.source,set()).add(value)
    return [(source,next(iter(text))) for source,text in values.items() if len(text)==1]

def templates(translated):
    result=[]
    for item, _ in translated:
        if not item.key.startswith('renderer/TrialView/'): continue
        indexes_for_source=indexes(item.source)
        if indexes_for_source and len(item.expanded) == item.source.count('{'):
            result.append((re.split(r'\{\d+\}',item.source), indexes_for_source))
    return result

RENDERER = """
let trialBurdenMap;
function trialBurdenValue(value) {
  if (!trialBurdenMap) trialBurdenMap = new Map(localization.trialBurdenValues || []);
  return typeof value === 'string' ? (trialBurdenMap.get(value.toLowerCase()) ?? value) : value;
}
"""
