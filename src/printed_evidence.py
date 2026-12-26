"""Scoped display-only localization for printed receipt and breath-ticket labels."""
import re

KEY = 'renderer/ExhibitArtView/printed label'
def _breath_labels(root, data, walk, name, literal):
    """Trace the ticket row producer to the actual breath-ticket component."""
    fields = set()
    for obj in walk(root):
        if obj.type != 'object': continue
        pairs = {name(p.child_by_field_name('key'),data):p.child_by_field_name('value') for p in obj.named_children if p.type=='pair'}
        if 'kind' not in pairs or name(pairs['kind'],data) != 'breathTicket' or 'ticket' not in pairs or pairs['ticket'].type != 'object': continue
        fields.update(name(p.child_by_field_name('key'),data) for p in pairs['ticket'].named_children if p.type=='pair')
    fields.discard('signature')
    if not fields: return set()
    producers = {}
    components = []
    for decl in walk(root):
        if decl.type != 'variable_declarator': continue
        ident, fn = decl.child_by_field_name('name'), decl.child_by_field_name('value')
        if ident is None or ident.type != 'identifier' or fn is None or fn.type != 'arrow_function': continue
        body = fn.child_by_field_name('body')
        param = fn.child_by_field_name('parameter')
        if param is not None and param.type=='identifier' and body is not None and body.type=='array':
            producers.setdefault(name(ident,data),[]).append((name(param,data),body))
        params = fn.child_by_field_name('parameters')
        if params is not None and body is not None and b'data-testid":"breath-ticket"' in data[body.start_byte:body.end_byte]:
            for pair in walk(params):
                if pair.type!='pair_pattern' or name(pair.child_by_field_name('key'),data)!='ticket':continue
                val=pair.child_by_field_name('value')
                if val is not None and val.type=='identifier':components.append((name(val,data),body))
    labels=set()
    for ticket, body in components:
        for call in walk(body):
            if call.type!='call_expression':continue
            callee,args=call.child_by_field_name('function'),call.child_by_field_name('arguments')
            if callee is None or callee.type!='identifier' or args is None or len(args.named_children)!=1 or name(args.named_children[0],data)!=ticket:continue
            found=producers.get(name(callee,data),[])
            if len(found)!=1:continue
            parameter, array=found[0]
            for value in array.named_children:
                if value.type=='template_string':
                    subs=[x for x in value.named_children if x.type=='template_substitution']
                    if not subs:continue
                    valid=True
                    for sub in subs:
                        if len(sub.named_children)!=1 or sub.named_children[0].type!='member_expression':valid=False;break
                        member=sub.named_children[0]
                        if name(member.child_by_field_name('object'),data)!=parameter or name(member.child_by_field_name('property'),data) not in fields:valid=False;break
                    parsed=literal(value,data) if valid else None
                    if parsed:
                        prefix=re.match(r'^([A-Z][A-Z0-9 /-]{1,35}:)\s*\{0\}',parsed[0])
                        if prefix:labels.add(prefix.group(1))
                elif value.type=='string':
                    parsed=literal(value,data)
                    if parsed:
                        prefix=re.match(r'^([A-Z][A-Z0-9 /-]{1,35}:)(?:\s|$)',parsed[0])
                        if prefix:labels.add(prefix.group(1))
            for pair in walk(body):
                if pair.type!='pair' or name(pair.child_by_field_name('key'),data)!='text':continue
                value=pair.child_by_field_name('value')
                parsed=literal(value,data) if value is not None and value.type=='string' else None
                if parsed and re.fullmatch(r'[A-Z][A-Z /:-]{3,60}',parsed[0]):labels.add(parsed[0])
    return labels


def candidates(screen, root, data, walk, name, literal):
    if screen != 'ExhibitArtView' or not _find_renderer(data):return set()
    labels=set()
    labels.update(_breath_labels(root,data,walk,name,literal))
    for node in walk(root):
        if node.type != 'object':continue
        fields={name(p.child_by_field_name('key'),data):p.child_by_field_name('value')
                for p in node.named_children if p.type=='pair'}
        if 'kind' not in fields or name(fields['kind'],data)!='slip' or 'lines' not in fields or fields['lines'].type!='array':continue
        for row in fields['lines'].named_children:
            if row.type!='object':continue
            pairs={name(p.child_by_field_name('key'),data):p.child_by_field_name('value')
                   for p in row.named_children if p.type=='pair'}
            for field in ('text','right','label'):
                value=pairs.get(field)
                if value is None or value.type!='string':continue
                parsed=literal(value,data)
                if not parsed or parsed[1]:continue
                text=parsed[0]
                prefix=re.match(r'^([A-Z][A-Z /-]{1,28}:)(?:\s|$)',text)
                if prefix:
                    labels.add(prefix.group(1));continue
                if re.fullmatch(r'[A-Z][A-Z ,/-]{3,70}',text) and not (field=='text' and 'center' in pairs and not re.search(r'\b(?:RECEIPT|PURCHASE|CASH|REPORT|TEST)\b',text)):
                    labels.add(text)
    return labels


def aliases(translated, domain):
    result=[]
    for source in sorted(domain):
        exact={value for item,value in translated if not item.expanded and item.source==source}
        variants={value for item,value in translated if not item.expanded and item.source.casefold()==source.casefold()}
        chosen=exact or variants
        if len(chosen)==1:result.append((source,next(iter(chosen))))
    return result


_RENDERER = re.compile(rb'(?P<fn>[\w$]+)=\(\{text:(?P<t>[\w$]+),top:(?P<top>[\w$]+),left:(?P<left>[\w$]+),columns:(?P<cols>[\w$]+),type:(?P<typ>[\w$]+),centre:(?P<centre>[\w$]+)\}\)=>\{const (?P<line>[\w$]+)=(?P=t)\.slice\(0,(?P=cols)\),(?P<x>[\w$]+)=(?P=centre)===void 0\?(?P=left):(?P=centre)-(?P=line)\.length\*(?P=typ)\.pitch/2,(?P<y>[\w$]+)=(?P=top)\+(?P=typ)\.cap;')

def _find_renderer(data):
    matches=list(_RENDERER.finditer(data))
    return matches[0] if len(matches)==1 else None


def patch(data, path):
    if not re.search(r'(?:^|/)ExhibitArtView-[\w-]{8}\.js$',path):return data
    original=data
    m=_find_renderer(data)
    if m is None:return original
    g=m.groupdict();line,t,cols,typ,x=(g[k] for k in ('line','t','cols','typ','x'))
    # Verify all changes inside the one proven printed-type component.
    end=data.find(b'},gt=',m.end())
    if end<0:return data
    part=data[m.start():end]
    a=b'Array.from('+line+b').map';b=x+b'+u*'+typ+b'.pitch+'+typ+b'.pitch/2'
    c=b'Is[o]??1'
    if any(part.count(v)!=1 for v in (a,b,c)):return data
    prefix=m.group(0)
    prefix=prefix.replace(t+b'.slice(0,'+cols+b')',b'__aatPrintedLayout('+t+b','+cols+b','+typ+b'.pitch,'+typ+b'.fontSize)')
    prefix=prefix.replace(line+b'.length*'+typ+b'.pitch/2',line+b'.width/2')
    part=part.replace(m.group(0),prefix,1).replace(a,b'Array.from('+line+b'.text).map',1)
    part=part.replace(b,x+b'+u*'+line+b'.pitch+'+line+b'.pitch/2',1).replace(c,b'__aatPrintedScale(o,Is[o]??1,'+line+b')',1)
    data=data[:m.start()]+part+data[end:]
    # Receipt left column must be localized before its original slice, and
    # measured against remaining columns so a right-hand amount stays intact.
    pat=re.compile(rb'(?P<u>[\w$]+)=(?P<row>[\w$]+)\.text\.slice\(0,(?P<available>[\w$]+)\);return [\w$]+\.jsxs\("g",\{children:\[')
    matches=list(pat.finditer(data))
    if len(matches)!=1:return original  # No unsafe changes to receipt positioning.
    q=matches[0];start=q.start();tail=data.find(b'data-testid":"paper-slip"',q.end())
    if tail<0:return original
    segment=data[start:tail];v=q.groupdict()
    left=v['row']+b'.text.slice(0,'+v['available']+b')'
    arg=b'text:'+v['u']+b',top:'
    if segment.count(left)!=1 or segment.count(arg)!=2:return original
    segment=segment.replace(left,b'__aatPrintedFit('+v['row']+b'.text,'+v['available']+b')',1)
    segment=re.sub(rb'(text:'+re.escape(v['u'])+rb',top:[\w$]+,left:[\w$]+,columns:)[\w$]+',lambda m:m.group(1)+v['available'],segment,count=2)
    data=data[:start]+segment+data[tail:]
    return b'import {printedLayout as __aatPrintedLayout,printedFit as __aatPrintedFit,printedScale as __aatPrintedScale} from "./attorney-adventure-localization.js";\n'+data


RENDERER = r'''
const printedLabels = new Map(localization.printedLabels || []);
function printedTranslate(value) {
  if (typeof value !== 'string') return value;
  const direct = printedLabels.get(value);
  if (direct !== undefined) return direct;
  const candidates = [...printedLabels].filter(([source]) => source.endsWith(':') && value.startsWith(source));
  candidates.sort((a,b) => b[0].length - a[0].length);
  if (!candidates.length) return value;
  const [source, translated] = candidates[0];
  return translated + value.slice(source.length);
}
function printedFit(value, columns) {
  const translated = printedTranslate(value);
  return translated === value ? value.slice(0, columns) : translated;
}
function printedLayout(value, columns, pitch, fontSize) {
  const translated = printedTranslate(value);
  const recognized = translated !== value || [...printedLabels.values()].some(label => value === label || value.startsWith(label + ' '));
  const text = recognized ? translated : value.slice(0, columns);
  const length = Array.from(text).length;
  const ratio = recognized && length > columns && columns > 0 ? columns / length : 1;
  return {text, pitch:pitch*ratio, width:length*pitch*ratio, ratio, fontSize};
}
function printedScale(character, base, layout) {
  return /[\u3400-\u9fff]/.test(character) ? Math.min(base*layout.ratio, layout.pitch/layout.fontSize*.94) : base*layout.ratio;
}
'''
