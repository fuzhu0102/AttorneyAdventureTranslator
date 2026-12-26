"""Display-only appellate issue categories and standards."""
import re
CATEGORY_KEY = 'renderer/CaseWorkspaceView/appellate issue category'
STANDARD_KEYS = {'de novo':'renderer/career/visible enum/standardOfReview',
                 'abuse of discretion':'renderer/career/visible enum/standardOfReview',
                 'harmless error reasonable probability':'renderer/career/visible enum/standardOfReview',
                 'plain error':'renderer/CaseWorkspaceView/span/children',
                 'sufficiency':'renderer/career/visible evidence tag'}
_SITE = re.compile(rb'children:\[(?P<obj>[\w$]+)\.category\.replace\(/_/g," "\)," \xc2\xb7 reviewed under ",(?P=obj)\.standardOfReview\.replace\(/_/g," "\)\]')

def collect(root, data, walk, name, literal, domains):
    for node in walk(root):
        if node.type != 'object': continue
        fields={name(p.child_by_field_name('key'),data):p.child_by_field_name('value') for p in node.named_children if p.type=='pair'}
        if not {'id','category','standardOfReview'} <= fields.keys() or not ({'preserved','meritStrength'} & fields.keys()): continue
        for field, domain in (('category','appeal_category'),('standardOfReview','appeal_standard')):
            value=fields[field]
            found=literal(value,data) if value is not None and value.type=='string' else None
            if found and not found[1] and re.fullmatch(r'[a-z]+(?:_[a-z]+)*',found[0]):
                domains.setdefault(domain,set()).add(found[0].replace('_',' '))

def rules(translated, categories, standards):
    result=({}, {})
    for domain, lookup in ((categories,result[0]),(standards,result[1])):
        for value in domain:
            key=CATEGORY_KEY if lookup is result[0] else STANDARD_KEYS.get(value)
            if key is None: continue
            matches={text for item,text in translated if item.source==value and item.key==key and not item.expanded}
            if len(matches)==1:lookup[value]=next(iter(matches))
    return result

def patch(data,path):
    if not re.search(r'(?:^|/)CaseWorkspaceView-[\w-]+\.js$',path):return data
    matches=list(_SITE.finditer(data))
    if len(matches)!=1:return data
    m=matches[0]; obj=m.group('obj')
    value=(b'children:[__aatAppealField('+obj+b'.category,"category")," \xc2\xb7 reviewed under ",'
           b'__aatAppealField('+obj+b'.standardOfReview,"standard")]')
    return b'import {appealField as __aatAppealField} from "./attorney-adventure-localization.js";\n'+data[:m.start()]+value+data[m.end():]

RENDERER = r'''
function appealField(value, kind) {
  if (typeof value !== 'string') return value;
  const label = value.replace(/_/g, ' ');
  const table = kind === 'category' ? localization.appealCategories : kind === 'standard' ? localization.appealStandards : null;
  return table && Object.prototype.hasOwnProperty.call(table, label) ? table[label] : label;
}
'''
