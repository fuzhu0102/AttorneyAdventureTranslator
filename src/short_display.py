"""Scoped collection of verified career, witness and teaching display data."""
import re

_PHASES = frozenset({'ARRAIGNMENT','DISCOVERY','MOTIONS','VOIR_DIRE','OPENINGS','TRIAL','CLOSING','VERDICT','SENTENCING'})
_UNSAFE = re.compile(r'(?i)https?://|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b(?:password|secret|token|api[_ -]?key)\b|\bCR-\d')
_PERSON = re.compile(r'^(?:(?:Mr|Ms|Mrs|Dr|Judge|Officer)\.?\s+)?[A-Z][a-z]+(?:[ -][A-Z][a-z]+){1,3}$')


def _acceptable(source, *, education=False, short_safe=False):
    text=source.strip()
    return (len(text)>=8 and len(re.findall(r'[A-Za-z]{2,}',text)) >= (2 if short_safe else 3) and not _UNSAFE.search(text)
            and (education or not _PERSON.fullmatch(text)))


def collect(screen, root, data, walk, name, literal, record, dest, domains):
    if screen not in {'Main game','TrialView','LawSchoolDashboard','IRACExercise','VersusApp','ArraignmentOverlay','PreTrialView','TutorialManager','CaseWorkspaceView'}:return
    def add(field,node,kind=None,*,education=False,short_safe=False):
        if node is None or node.type not in ('string','template_string'):return
        parsed=literal(node,data)
        if not parsed or not _acceptable(parsed[0],education=education,short_safe=short_safe):return
        source,tokens=parsed
        if kind:domains.setdefault('cross_'+kind,set()).add(source)
        record(dest,source,f'{screen} • {field} display',f'renderer/{screen}/verified {field}',tokens,2,preserve_existing=True)
    for obj in walk(root):
        if obj.type=='template_string' and screen=='TrialView':
            raw=data[obj.start_byte:obj.end_byte]
            if raw.startswith(b'`DEFENSE: ${') and b'WITNESS: "${' in raw and raw.rstrip().endswith(b')`'):
                parsed=literal(obj,data)
                if parsed and len(parsed[1])==3:
                    record(dest,parsed[0],'TrialView • cross-examination result','renderer/TrialView/cross-examination result',parsed[1],2,preserve_existing=True)
            continue
        if obj.type!='object':continue
        fields={name(p.child_by_field_name('key'),data):p.child_by_field_name('value')
                for p in obj.named_children if p.type=='pair' and p.child_by_field_name('key') is not None}
        keys=set(fields)
        if screen=='Main game':
            if {'id','name','role','statements'}<=keys and keys.intersection({'crossExamination','deposition','prosecutionCross'}):add('witness role',fields.get('role'))
            if {'depQ','depA','crossOne','crossOneA','crossTwo','crossTwoA'}<=keys:
                for key in ('depQ','depA','crossOne','crossOneA','crossTwo','crossTwoA'):
                    add('witness testimony',fields.get(key),'question' if key in {'crossOne','crossTwo'} else 'response' if key in {'crossOneA','crossTwoA'} else None)
            if {'format','passLineNote','questions','passLine'}<=keys:
                for key in ('format','passLineNote'):add('education '+key,fields.get(key))
            if {'id','topic','claims','occurredAt','recorded','transcriptExcerpt'}<=keys:add('investigation transcript',fields.get('transcriptExcerpt'))
            if {'subject','channel','direction','summary','requiresFollowUp'}<=keys:add('correspondence subject',fields.get('subject'))
            if {'id','stem','answer','choices','explanation','subject'}<=keys:add('education subject',fields.get('subject'),education=True,short_safe=True)
            if {'id','title','topic','citation'}<=keys:add('legal education topic',fields.get('topic'),education=True,short_safe=True)
        elif screen=='TrialView':
            if {'success','damage','momentumDelta','witnessResponse','description'}<=keys:
                add('witness response',fields.get('witnessResponse'),'response')
                add('cross outcome',fields.get('description'),'description')
            if {'id','question','type'}<=keys:add('cross question',fields.get('question'),'question')
            if {'label','tip','tone'}<=keys:add('readiness tip',fields.get('tip'))
            if 'unavailable' in keys and b'aria-disabled' in data and b'.choices.map' in data:add('readiness unavailable',fields.get('unavailable'))
            if {'id','name','role','statements','prosecutionCross'}<=keys:add('witness role',fields.get('role'))
            if {'strict_constructionist','progressive_reformer','hardliner','pragmatic','wildcard'}<=keys:
                for value in fields.values():add('judge personality description',value,short_safe=True)
        elif screen=='LawSchoolDashboard':
            if {'professorName','topic','slides'}<=keys:add('lecture topic',fields.get('topic'),education=True,short_safe=True)
        elif screen=='ArraignmentOverlay':
            if {'effect','id','result','text','unavailable'}<=keys:add('hearing unavailable',fields.get('unavailable'))
        elif screen=='PreTrialView' and keys=={'harsh','standard','favorable','generous'}:
            for value in fields.values():add('offer assessment',value,short_safe=True)
        elif screen=='TutorialManager' and keys=={'objection','evidence','jury','stress','plea','special'}:
            for value in fields.values():add('tutorial help',value)
        elif screen=='CaseWorkspaceView':
            if keys=={'badge','hero','label'}:add('appeal result',fields.get('hero'),short_safe=True)
            if {'description','involvedCaseIds','involvedPersonIds','mitigation','severity','type'}<=keys:add('conflict mitigation',fields.get('mitigation'))
        elif screen=='VersusApp' and {'ARRAIGNMENT','DISCOVERY','MOTIONS','VOIR_DIRE','OPENINGS','TRIAL','SENTENCING'}<=keys:
            if all(re.fullmatch(r'[A-Z_]+',key) for key in keys):
                for value in fields.values():add('stage introduction',value)
        array_field=None
        if screen=='Main game' and {'choices','correctIndex','explanation','prompt'}<=keys:array_field='choices'
        if screen=='IRACExercise' and {'options','correctIndex','feedback','prompt'}<=keys:array_field='options'
        if screen=='Main game' and {'ALIBI','CHARACTER','EXPERT','EYEWITNESS','INFORMANT','POLICE','VICTIM'}<=keys:
            for role in ('ALIBI','CHARACTER','EXPERT','EYEWITNESS','INFORMANT','POLICE','VICTIM'):
                if fields[role].type=='array':
                    for child in fields[role].named_children:add('witness response',child)
        if screen=='Main game' and {'id','title','summary','focus','chargeFocus','specializationTags','badge'}<=keys:array_field='focus'
        if screen=='Main game' and {'success','consequences'}<=keys and keys<= {'success','consequences','newEvidence'}:array_field='consequences'
        if screen=='Main game' and keys=={'sabbaticalWarnings'}:array_field='sabbaticalWarnings'
        if array_field and fields[array_field].type=='array':
            for child in fields[array_field].named_children:add('education option' if array_field in {'choices','options'} else 'witness response' if array_field=='EXPERT' else 'career warning' if array_field=='sabbaticalWarnings' else 'career outcome' if array_field=='consequences' else 'career focus',child,education=array_field in {'choices','options'},short_safe=array_field in {'choices','options'})


def aliases(translated, domains):
    available={}
    for item,value in translated:
        if not item.expanded:available.setdefault(item.source,set()).add(value)
    return [(kind+'\0'+source,next(iter(available[source]))) for kind in ('question','response','description')
            for source in sorted(domains.get('cross_'+kind,set())) if len(available.get(source,set()))==1]


_CROSS = re.compile(rb'(?P<call>[\w$]+)\(`DEFENSE: \$\{(?P<q>[\w$]+\.question)\}\r?\n\r?\nWITNESS: "\$\{(?P<w>[\w$]+\.witnessResponse)\}"\r?\n\r?\n\(\$\{(?P<d>[\w$]+\.description)\}\)`\)')

def patch(data,path):
    if not re.search(r'(?:^|/)TrialView-[\w-]{8}\.js$',path):return data
    hits=list(_CROSS.finditer(data))
    if len(hits)!=1:return data
    match=hits[0];value=match.group(0)
    for group,kind in (('q',b'question'),('w',b'response'),('d',b'description')):
        expression=match.group(group)
        token=b'${'+expression+b'}'
        if value.count(token)!=1:return data
        value=value.replace(token,b'${__aatCrossPart("'+kind+b'",'+expression+b')}',1)
    return b'import {crossPart as __aatCrossPart} from "./attorney-adventure-localization.js";\n'+data[:match.start()]+value+data[match.end():]


RENDERER=r'''
const crossParts = new Map(localization.crossParts || []);
function crossPart(kind, value) {
  if (!['question','response','description'].includes(kind) || typeof value !== 'string') return value;
  return crossParts.get(kind + '\0' + value) ?? value;
}
'''
