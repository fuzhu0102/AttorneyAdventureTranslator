"""Display-only rendering for verified generated prosecutor documents."""
import re

KEY = 'renderer/MasterDocumentViewer/portal display'
STATUS_KEY = 'renderer/MasterDocumentViewer/portal status'
TYPE_KEY = 'renderer/MasterDocumentViewer/portal document type'
AGENCY_KEY = 'renderer/MasterDocumentViewer/referring agency'
HEADER = '{0} charges {1}, arising from incident {2} referred by the {3}:'
COUNT = 'Count {0}: {1}.'
STATUTE = 'Count {0}: {1}, contrary to {2}.'
CLOSE = 'Contrary to the statutes cited and against the peace and dignity of the {0}.'
CLOSE_NO_STATUTE = 'Against the peace and dignity of the {0}.'
STATE = 'State of Blorshington'
AGENCIES = ('Ambicity Police Department', 'Ambicity County Sheriff’s Office', 'Blorshington State Patrol',
 'Joint Narcotics Task Force', 'Ambicity Police Department, Financial Crimes Unit',
 'Ambicity County Sheriff’s Office, Economic Crimes Detail', 'Ambicity Police Department, Computer Crimes Unit',
 'Blorshington State Patrol, Criminal Investigation Division', 'Blorshington State Auditor, Fraud Investigations',
 'Blorshington Gambling Commission', 'Ambicity Police Department, Major Crimes Unit',
 'Ambicity County Sheriff’s Office, Major Crimes Unit')
STATUSES = ('arraignment', 'pretrial', 'plea-negotiated', 'trial-ready', 'trial', 'sentencing', 'completed')
AUTHOR_TEMPLATES = ('Agent {0}', 'Tpr. {0}', 'Dep. {0}', 'Ofc. {0}', 'Det. {0}')
TYPES = ('charging', 'affidavit', 'motion', 'order', 'transcript')
_IDENT = rb'[A-Za-z_$][\w$]*'
_CONTENT = re.compile(rb'text:(?P<var>' + _IDENT + rb')\.content\|\|""(?![\w$])')
_AUTHOR = re.compile(rb'(?P<var>' + _IDENT + rb')\.author\|\|"PRO SE"(?![\w$])')
_STATUS = re.compile(rb'children:(?P<var>' + _IDENT + rb')\.status(?=[,}])')
_TYPE = re.compile(rb'children:(?P<var>' + _IDENT + rb')\.type(?=[,}])')

def _sites(data):
    if b'Official Court Record' not in data:
        return None
    found = [list(pattern.finditer(data)) for pattern in (_CONTENT, _AUTHOR, _STATUS, _TYPE)]
    if any(len(items) != 1 for items in found):
        return None
    content, author, status, dtype = (items[0] for items in found)
    if content.group('var') != author.group('var'):
        return None
    return content, author, status, dtype

def collect(screen, data, record, dest):
    if screen != 'MasterDocumentViewer' or not _sites(data):
        return
    for source, slots in ((HEADER, ('{0}','{1}','{2}','{3}')), (COUNT, ('{0}','{1}')),
                          (STATUTE, ('{0}','{1}','{2}')), (CLOSE, ('{0}',)), (CLOSE_NO_STATUTE, ('{0}',))) + tuple((x, ('{0}',)) for x in AUTHOR_TEMPLATES):
        record(dest, source, 'MasterDocumentViewer • generated charging document', KEY, slots, 2, preserve_existing=True)
    for source in (STATE,) + AGENCIES:
        record(dest, source, 'MasterDocumentViewer • prosecuting authority or referring agency', AGENCY_KEY, (), 2, preserve_existing=True)
    # record uses source as a temporary dictionary key, so isolate the categories
    # and keep any already-recorded entry for the same category.
    for key, entries in ((STATUS_KEY, STATUSES), (TYPE_KEY, TYPES)):
        for source in entries:
            temporary = {}
            record(temporary, source, 'MasterDocumentViewer • '+('case status' if key == STATUS_KEY else 'document type'), key, (), 2, preserve_existing=True)
            for candidate in temporary.values():
                dest.setdefault((source, candidate.key), candidate)

def aliases(translated):
    allowed = {KEY:set((HEADER,COUNT,STATUTE,CLOSE,CLOSE_NO_STATUTE)+AUTHOR_TEMPLATES), AGENCY_KEY:set((STATE,)+AGENCIES), STATUS_KEY:set(STATUSES), TYPE_KEY:set(TYPES)}
    groups = {}
    for item, value in translated:
        key = getattr(item,'key',''); source = item.source
        if key not in allowed or source not in allowed[key] or not isinstance(value,str) or not value.strip():
            continue
        slots = re.findall(r'\{\d+\}',source)
        if sorted(re.findall(r'\{\d+\}',value)) != sorted(slots):
            continue
        kind = {KEY:'template',AGENCY_KEY:'agency',STATUS_KEY:'status',TYPE_KEY:'type'}[key]
        groups.setdefault((kind,source),set()).add(value)
    return [[kind,source,next(iter(values))] for (kind,source),values in groups.items() if len(values)==1]

def patch(data, name):
    if not re.search(r'(?:^|/)MasterDocumentViewer-[\w-]+\.js$',name):
        return data
    matches = _sites(data)
    if not matches:
        return data
    content, author, status, dtype = matches
    edits = [(content.start(), content.end(), b'text:__aatPortalContent('+content.group('var')+b'.content||"")'),
             (author.start(), author.end(), b'__aatPortalAuthor('+author.group('var')+b')'),
             (status.start(), status.end(), b'children:__aatPortalEnum("status",'+status.group('var')+b'.status)'),
             (dtype.start(), dtype.end(), b'children:__aatPortalEnum("type",'+dtype.group('var')+b'.type)')]
    for start, end, replacement in sorted(edits,reverse=True):
        data = data[:start]+replacement+data[end:]
    return b'import {portalContent as __aatPortalContent, portalEnum as __aatPortalEnum, portalAuthor as __aatPortalAuthor} from "./attorney-adventure-localization.js";\n'+data

RENDERER = r'''
const portalDisplay = new Map((localization.portalDisplay || []).map(([kind,source,value]) => [kind+'\0'+source,value]));
const portalGet = (kind,source) => portalDisplay.get(kind+'\0'+source);
function portalEnum(kind,value) {
  if (typeof value !== 'string') return value;
  return portalGet(kind,value.toLowerCase()) ?? value;
}
function portalAuthor(doc) {
  const value=doc?.author || 'PRO SE';
  if (doc?.type !== 'affidavit' || typeof doc?.id !== 'string' || !/^doc-.+-referral$/.test(doc.id) || typeof value !== 'string') return value;
  const found=/^(Agent|Tpr\.|Dep\.|Ofc\.|Det\.) (.+)$/.exec(value);
  if (!found) return portalGet('agency',value) ?? value;
  const pattern=portalGet('template',found[1]+' {0}');
  return typeof pattern === 'string' ? pattern.replace('{0}',()=>found[2]) : value;
}
function portalContent(value) {
  if (typeof value !== 'string' || (typeof exact !== 'undefined' && exact.has(value))) return value;
  const lines=value.split('\n'); if (lines.length<3) return value;
  const head=/^(State of Blorshington) charges (.+), arising from incident (.+) referred by the (.+):$/.exec(lines[0]);
  const end=/^(Contrary to the statutes cited and against|Against) the peace and dignity of the (State of Blorshington)\.$/.exec(lines[lines.length-1]);
  if (!head || !end) return value;
  const counts=[];
  for (const line of lines.slice(1,-1)) {
    const match=/^Count (\d+): (.+?)(?:, contrary to (RCW [A-Za-z0-9.()\-]+(?: (?:and|or) [A-Za-z0-9.()\-]+)*))?\.$/.exec(line);
    if (!match || Number(match[1])!==counts.length+1) return value;
    counts.push(match);
  }
  if (!counts.length || (end[1].startsWith('Contrary') !== counts.every(c=>!!c[3]))) return value;
  const templates=['{0} charges {1}, arising from incident {2} referred by the {3}:',
    'Count {0}: {1}.','Count {0}: {1}, contrary to {2}.',
    'Contrary to the statutes cited and against the peace and dignity of the {0}.',
    'Against the peace and dignity of the {0}.'];
  const format=(template,args)=>{const p=portalGet('template',template);return typeof p==='string' ? p.replace(/\{(\d+)\}/g,(_,i)=>args[Number(i)] ?? '') : undefined;};
  const agency=s=>portalGet('agency',s) ?? s;
  const charge=s=>{
    if (typeof chargeCatalog==='undefined') return s;
    const found=new Set(); for(const row of chargeCatalog) if(row.translation && [row.name,...(row.aliases||[])].some(x=>typeof x==='string' && x.toLowerCase()===s.toLowerCase())) found.add(row.translation);
    return found.size===1 ? [...found][0] : s;
  };
  const header=format(templates[0],[agency(head[1]),head[2],head[3],agency(head[4])]);
  const parts=counts.map(c=>format(c[3]?templates[2]:templates[1],[c[1],charge(c[2]),c[3]]));
  const closing=format(end[1].startsWith('Contrary')?templates[3]:templates[4],[agency(end[2])]);
  if (header===undefined || closing===undefined || parts.some(x=>x===undefined)) return value;
  return [header,...parts,closing].join('\n');
}
'''
