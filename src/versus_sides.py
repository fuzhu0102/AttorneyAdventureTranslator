"""Narrow, opt-in display mapping for the two verified versus side labels."""
import re

KEY = 'renderer/VersusApp/span/children'
_DICTIONARY = re.compile(rb'(?P<map>[\w$]+)=\{defense:"Defense",prosecution:"The State"\}')
# The active-side header and the credibility meter each render this dictionary
# in a dedicated, color-coded span. Other uses of the dictionary are untouched.
_HEADER = re.compile(rb'(className:"text-lg font-black tracking-widest uppercase",style:\{color:[\w$]+\((?P<side>[\w$]+)\)\},children:)(?P<map>[\w$]+)\[(?P=side)\]')
_METER = re.compile(rb'(className:"text-xs uppercase tracking-widest",style:\{color:[\w$]+\((?P<side>[\w$]+)\)\},children:)(?P<map>[\w$]+)\[(?P=side)\]')

_EXAM_PAIR = re.compile(rb'(className:"text-xs uppercase tracking-widest text-\[var\(--color-text-muted\)\] mb-1",children:\[)(?P<map>[\w$]+)\[(?P<role>[\w$]+\.examiner)\](?P<tail>," to ",[\w$]+\.name\])')
_EXAM_SINGLE = re.compile(rb'(className:"text-xs uppercase tracking-widest text-\[var\(--color-text-muted\)\] mb-1",children:)(?P<map>[\w$]+)\[(?P<role>[\w$]+\.examiner)\]')
_PASS_HEADER = re.compile(rb'(className:"text-5xl font-black mb-4 tracking-widest",style:\{color:[\w$]+\((?P<side>[\w$]+)\)\},children:)(?P<map>[\w$]+)\[(?P=side)\]\.toUpperCase\(\)')
_PASS_COUNSEL = re.compile(rb'(children:\["I am ",)(?P<map>[\w$]+)\[(?P<side>[\w$]+)\](?P<tail>," counsel"\])')
_PEREMPTORY = re.compile(rb'(children:\["Peremptory \(",)(?P<map>[\w$]+)\[(?P<side>[\w$]+)\](?P<tail>,"\)"\])')
_SUBTITLE = re.compile(rb'(subtitle:`\$\{)(?P<map>[\w$]+)\[(?P<side>[\w$]+\.side)\](?P<tail>\} has (?:opened|closed)\.`)')
_MOVES = re.compile(rb'(className:"text-xs uppercase tracking-widest text-\[var\(--color-text-muted\)\] mb-1",children:\[)(?P<map>[\w$]+)\[(?P<side>[\w$]+)\](?P<tail>," moves"\])')
_SPEAKER_DICTIONARY = re.compile(rb'(?P<map>[\w$]+)=\{COURT:"var\(--color-warning\)",DEFENSE:"var\(--color-primary\)",STATE:"var\(--color-danger\)",WITNESS:"var\(--color-text-secondary\)",CLERK:"var\(--color-text-muted\)"\}')
_SPEAKER = re.compile(rb'(className:"font-bold",style:\{color:(?P<map>[\w$]+)\[(?P<obj>[\w$]+)\.speaker\]\},children:\[)(?P=obj)\.speaker(,": "\])')


def _locale_script(target):
    if not isinstance(target, str):
        return ''
    parts = target.lower().replace('_', '-').split('-')
    if not parts or parts[0] != 'zh':
        return ''
    if any(part in {'hant', 'tw', 'hk', 'mo'} for part in parts[1:]):
        return 'hant'
    return 'hans'


def aliases(entries, target):
    """Return mappings from verified same-screen labels; locked entries win."""
    if not _locale_script(target):
        return []
    if not isinstance(entries, list): return []
    result=[]
    for role, source, existing in (('defense','DEFENSE','Defense'),('prosecution','the State','The State')):
        related=[x for x in entries if isinstance(x,dict) and isinstance(x.get('source'),str) and x['source'].casefold() in {source.casefold(),existing.casefold()}]
        if any('locked' not in x or x['locked'] for x in related): continue
        values={x.get('translation') for x in related if x.get('key')==KEY and x['source']==source and isinstance(x.get('translation'),str) and x['translation'].strip()}
        if len(values)==1: result.append((role,next(iter(values))))
    return result

def speaker_aliases(entries, target):
    """Use only complete role-label entries with a unique, unlocked translation."""
    if not _locale_script(target) or not isinstance(entries,list):return []
    sources={'COURT':'Court','DEFENSE':'DEFENSE','STATE':'PROSECUTION','WITNESS':'WITNESS','CLERK':'Clerk'}
    result=[]
    for role, source in sources.items():
        related_names={role.casefold(),source.casefold()}
        if role=='STATE': related_names.update(('the state','prosecution','state'))
        related=[x for x in entries if isinstance(x,dict) and isinstance(x.get('source'),str) and x['source'].casefold() in related_names]
        if any('locked' not in x or x['locked'] for x in related):continue
        values={x.get('translation') for x in related if x['source']==source and isinstance(x.get('translation'),str) and x['translation'].strip()}
        if len(values)==1:result.append((role,next(iter(values))))
    return result

def patch(data, name):
    if not re.search(r'(?:^|/)VersusApp-[\w-]+\.js$',name):return data
    dictionaries=list(_DICTIONARY.finditer(data));headers=list(_HEADER.finditer(data));meters=list(_METER.finditer(data))
    changes=[]; imports=[]
    if len(dictionaries)==len(headers)==len(meters)==1:
        mapping=dictionaries[0].group('map')
        if all(m.group('map')==mapping for m in (headers[0],meters[0])):
            for m in (headers[0],meters[0]):
                changes.append((m.start(),m.end(),m.group(1)+b'__aatVersusSide('+m.group('side')+b','+mapping+b'['+m.group('side')+b'])'))
            pair=list(_EXAM_PAIR.finditer(data)); single=list(_EXAM_SINGLE.finditer(data))
            if len(pair)==len(single)==1 and pair[0].group('map')==single[0].group('map')==mapping:
                m=pair[0];changes.append((m.start(),m.end(),b'"data-aat-versus-examiner":true,'+m.group(1)+b'__aatVersusSide('+m.group('role')+b','+mapping+b'['+m.group('role')+b'])'+m.group('tail')))
                m=single[0];changes.append((m.start(),m.end(),m.group(1)+b'__aatVersusSide('+m.group('role')+b','+mapping+b'['+m.group('role')+b'])'))
            for pattern in (_PASS_HEADER, _PASS_COUNSEL, _PEREMPTORY, _MOVES):
                matches=list(pattern.finditer(data))
                if len(matches)==1 and matches[0].group('map')==mapping:
                    m=matches[0];original=mapping+b'['+m.group('side')+b']'+(b'.toUpperCase()' if pattern is _PASS_HEADER else b'')
                    tail=m.groupdict().get('tail') or b''
                    changes.append((m.start(),m.end(),m.group(1)+b'__aatVersusSide('+m.group('side')+b','+original+b')'+tail))
            for m in _SUBTITLE.finditer(data):
                if m.group('map')==mapping:
                    changes.append((m.start(),m.end(),m.group(1)+b'__aatVersusSide('+m.group('side')+b','+mapping+b'['+m.group('side')+b'])'+m.group('tail')))
            imports.append(b'versusSide as __aatVersusSide')
    speakers=list(_SPEAKER_DICTIONARY.finditer(data));sites=list(_SPEAKER.finditer(data))
    if len(speakers)==len(sites)==1 and speakers[0].group('map')==sites[0].group('map'):
        m=sites[0];changes.append((m.start(),m.end(),m.group(1)+b'__aatVersusSpeaker('+m.group('obj')+b'.speaker)'+m.group(4)))
        imports.append(b'versusSpeaker as __aatVersusSpeaker')
    if not changes:return data
    for start,end,value in sorted(changes,reverse=True):data=data[:start]+value+data[end:]
    return b'import {'+b','.join(imports)+b'} from "./attorney-adventure-localization.js";\n'+data

RENDERER = r'''
const versusSpeakers = new Map(localization.versusSpeakers || []);
function versusSpeaker(speaker) { return versusSpeakers.get(speaker) ?? speaker; }
function versusExaminerProps(tag, props) {
  if (!props?.['data-aat-versus-examiner']) return undefined;
  const clean={...props}; delete clean['data-aat-versus-examiner'];
  const children=props.children;
  if (tag==='div' && Array.isArray(children) && children.length===3 &&
      children.every(value=>typeof value==='string') && children[1]===' to ') {
    clean.children=children.map(value=>localize(value));
  }
  return clean;
}
const versusSides = new Map(localization.versusSides || []);
function versusSide(side, original) {
  return versusSides.get(side) ?? original;
}
'''
