"""Display-only handling of the unified court docket."""
import re
import json

KEY = 'renderer/MasterDocumentViewer/docket hearing type'
TEMPLATES = ('STATE v. {0}', 'Hon. {0}')
SITE = re.compile(rb'children:(?P<n>[\w$]+)\?`\$\{(?P<row>[\w$]+)\.supervisorId\} - \$\{(?P=row)\.title\}`:(?P=row)\.title')
DOMAIN = re.compile(rb'(?P<name>[\w$]+)=(?P<array>\[(?:"[A-Za-z][A-Za-z ]*"(?:,|(?=\])))+\])(?P<body>.{0,1000}?)(?<![\w$])(?P=name)\[Math\.floor\([\w$]+\(\)\*(?P=name)\.length\)\]\+` - STATE v\. \$\{')

def labels(data, name):
    if not re.search(r'(?:^|/)MasterDocumentViewer-[\w-]+\.js$', name) or len(SITE.findall(data)) != 1:
        return ()
    matches=list(DOMAIN.finditer(data))
    if len(matches)!=1: return ()
    try:
        values=json.loads(matches[0].group('array'))
    except (ValueError, UnicodeDecodeError):
        return ()
    site=SITE.search(data)
    judge=b'children:'+site.group('n')+b'?'+site.group('row')+b'.approvalTicketId:'+site.group('row')+b'.description'
    if data.count(judge) != 1: return ()
    if not values or len(values)>30 or len(set(values))!=len(values) or any(len(x)>60 for x in values): return ()
    return tuple(values)

def present(data, name):
    return bool(labels(data, name))

def patch(data, name):
    if not present(data, name): return data
    m=SITE.search(data)
    data=data[:m.start()]+b'children:__aatDocketTitle('+m.group('row')+b','+m.group('n')+b')'+data[m.end():]
    judge=b'children:'+m.group('n')+b'?'+m.group('row')+b'.approvalTicketId:'+m.group('row')+b'.description'
    data=data.replace(judge,b'children:__aatDocketJudge('+m.group('row')+b','+m.group('n')+b')',1)
    return b'import {docketJudge as __aatDocketJudge,docketTitle as __aatDocketTitle} from "./attorney-adventure-localization.js";\n'+data

RENDERER = r'''
const docketHearingTypes = new Map(localization.docketHearingTypes || []);
const docketTemplates = new Map(localization.docketTemplates || []);
function docketJudge(row, own) {
  const value = own ? row?.approvalTicketId : row?.description;
  if (own && value === 'UNASSIGNED') return localization.docketUnassigned || value;
  if (!own && typeof value === 'string' && value.startsWith('Hon. ')) {
    const template = docketTemplates.get('Hon. {0}');
    if (template) return template.replace('{0}', () => value.slice(5));
  }
  return value;
}
function docketTitle(row, own) {
  if (!row || typeof row.title !== 'string') return row?.title;
  if (own) {
    const title = docketHearingTypes.get(row.title) ?? localize(row.title);
    const caseTitle = typeof row.supervisorId === 'string' ? localize(row.supervisorId) : row.supervisorId;
    return `${caseTitle} - ${title}`;
  }
  const marker = ' - STATE v. ';
  const at = row.title.indexOf(marker);
  if (at < 0) return row.title;
  const label = row.title.slice(0, at), translated = docketHearingTypes.get(label);
  if (translated === undefined) return row.title;
  const caption = docketTemplates.get('STATE v. {0}');
  const name = row.title.slice(at + marker.length);
  return translated + ' - ' + (caption ? caption.replace('{0}', () => name) : 'STATE v. ' + name);
}
'''
