"""Scoped translations for verified status and suggestion displays."""
import re

KEY = 'renderer/status/display'
_IDENT = rb'[A-Za-z_$][\w$]*'
_MUSIC = re.compile(rb'(?P<prefix>title:(?P<owner>'+_IDENT+rb')\.track\.title,"aria-label":)`\$\{(?P<status>'+_IDENT+rb')\}: \$\{(?P=owner)\.track\.title\}`')
_MUSIC_TEXT = re.compile(rb'(className:"text-xs uppercase tracking-widest text-cyan-400 font-mono leading-none mb-0\.5",children:)(?P<status>'+_IDENT+rb')')
_OPTION = re.compile(rb'(id:"end-day-quick-action-select"[^{}]{0,350}?children:[\w$]+\.map\((?P<arg>'+_IDENT+rb')=>[\w$]+\.jsx\("option",\{value:(?P=arg)\.id,children:)(?P<expr>'+_IDENT+rb'\((?P=arg)\))')
_MILESTONE = re.compile(rb'("aria-label":"Where the case stands"[^;]{0,1000}?className:"sr-only",children:\[": ",)(?P<obj>'+_IDENT+rb')\.state(\])')
_SHORT = re.compile(rb'(data-testid":"case-practice-done"[^;]{0,600}?children:)("Case Practice \xc2\xb7 case over")')
_OBJECTION = re.compile(rb'(variant:"danger",size:"sm",children:)(?P<obj>'+_IDENT+rb')\.objectionType')


def collect(screen, root, data, walk, name, literal, record, dest, domains):
    if screen == 'Main game':
        if len(list(_MUSIC.finditer(data))) == 1 and b'"Now Playing"' in data and b'"Click to Start"' in data and b'"Paused"' in data:
            domains.setdefault('music',set()).update(('Now Playing','Click to Start','Paused'))
        if len(list(_OPTION.finditer(data))) == 1 and b'.defendant?.name||' in data and b'.title.includes(' in data:
            for node in walk(root):
                if node.type != 'object': continue
                fields={name(p.child_by_field_name('key'),data):p.child_by_field_name('value') for p in node.named_children if p.type=='pair' and p.child_by_field_name('key') is not None}
                if not {'id','consequence','title','detail','action'} <= fields.keys():continue
                stack=[fields['title']]
                while stack:
                    item=stack.pop()
                    if item.type=='ternary_expression':
                        stack.extend(x for x in (item.child_by_field_name('consequence'),item.child_by_field_name('alternative')) if x is not None)
                    elif item.type=='string':
                        value=literal(item,data)
                        if value and not value[1] and 1<=len(value[0])<=100:domains.setdefault('suggestions',set()).add(value[0])
    if screen == 'CaseWorkspaceView' and len(list(_MILESTONE.finditer(data))) == 1 and b'.milestones.map(' in data:
        domains.setdefault('milestones',set()).update(('current','upcoming','done'))
    if screen == 'CaseWorkspaceView' and len(list(_SHORT.finditer(data))) == 1:
        domains.setdefault('short',set()).add('Case Practice · case over')
    if screen == 'TrialView' and len(list(_OBJECTION.finditer(data))) == 1 and b'"Objection sustained"' in data and b'"No objection"' in data:
        for node in walk(root):
            if node.type != 'object': continue
            fields={name(p.child_by_field_name('key'),data):p.child_by_field_name('value') for p in node.named_children if p.type=='pair' and p.child_by_field_name('key') is not None}
            if not {'id','text','feedback','impact','objectionType'} <= fields.keys() or fields['objectionType'].type != 'string':continue
            value=literal(fields['objectionType'],data)
            if value and not value[1] and re.fullmatch(r'[A-Za-z][A-Za-z -]{1,60}',value[0]):domains.setdefault('objections',set()).add(value[0])
    for field,values in domains.items():
        for value in sorted(values):
            record(dest,value,f'Status • {field}',KEY,(),2,preserve_existing=True)


def aliases(translated, domains):
    result={}
    for field,values in domains.items():
        grouped={}
        for item,value in translated:
            if not item.expanded and any(item.source.casefold()==source.casefold() for source in values):
                grouped.setdefault(item.source.casefold(),set()).add(value)
        result[field]={source:next(iter(grouped[source.casefold()])) for source in sorted(values)
                       if len(grouped.get(source.casefold(),set()))==1}
    return result


def patch(data, path):
    base=path.rsplit('/',1)[-1];changes=[];imports=[]
    if re.fullmatch(r'index-[\w-]{8}\.js',base):
        music=list(_MUSIC.finditer(data))
        if len(music)==1 and b'"Now Playing"' in data and b'"Click to Start"' in data:
            m=music[0];prefix=m.group('prefix').replace(b'"aria-label":',b'"data-aat-status-music":true,"aria-label":');changes.append((m.start(),m.end(),prefix+b'__aatMusic('+m.group('status')+b','+m.group('owner')+b'.track.title)'));imports.append('statusMusic as __aatMusic')
            labels=[x for x in _MUSIC_TEXT.finditer(data) if x.group('status')==m.group('status') and 0 < m.start()-x.end() < 300]
            if len(labels)==1:
                x=labels[0];changes.append((x.start('status'),x.end('status'),b'__aatStatusLabel('+x.group('status')+b')'));imports.append('statusLabel as __aatStatusLabel')
        option=list(_OPTION.finditer(data))
        if len(option)==1 and b'.defendant?.name||' in data and b'.title.includes(' in data:
            m=option[0];at=m.start('expr')-len(b'children:');changes.append((at,at,b'"data-aat-status-quick":true,'));changes.append((m.start('expr'),m.end('expr'),b'__aatStatusSuggestion('+m.group('expr')+b')'));imports.append('statusSuggestion as __aatStatusSuggestion')
    if re.fullmatch(r'CaseWorkspaceView-[\w-]{8}\.js',base):
        milestones=list(_MILESTONE.finditer(data))
        if len(milestones)==1 and b'.milestones.map(' in data:
            m=milestones[0];changes.append((m.start(),m.end(),m.group(1)+b'__aatMilestone('+m.group('obj')+b'.state)'+m.group(3)));imports.append('statusMilestone as __aatMilestone')
        short=list(_SHORT.finditer(data))
        if len(short)==1:
            m=short[0];changes.append((m.start(2),m.end(2),b'__aatStatusShort('+m.group(2)+b')'));imports.append('statusShort as __aatStatusShort')
    if re.fullmatch(r'TrialView-[\w-]{8}\.js',base) and b'"Objection sustained"' in data and b'"No objection"' in data:
        objection=list(_OBJECTION.finditer(data))
        if len(objection)==1:
            m=objection[0];changes.append((m.start(),m.end(),m.group(1)+b'__aatStatusObjection('+m.group('obj')+b'.objectionType)'));imports.append('statusObjection as __aatStatusObjection')
    for start,end,replacement in sorted(changes,reverse=True):data=data[:start]+replacement+data[end:]
    if imports:data=('import {'+', '.join(imports)+'} from "./attorney-adventure-localization.js";\n').encode()+data
    return data


RENDERER = r'''
const statusDomains = localization.statusDomains || {};
function statusLabel(value) { return statusDomains.music?.[value] ?? value; }
function statusMusic(status, title) {
  const label = statusDomains.music?.[status] ?? status;
  return label + ': ' + title;
}
function statusMilestone(value) {
  return ['current','upcoming','done'].includes(value) ? (statusDomains.milestones?.[value] ?? value) : value;
}
function statusShort(value) { return statusDomains.short?.[value] ?? value; }
function statusObjection(value) { return statusDomains.objections?.[value] ?? value; }
function statusSuggestion(value) {
  if (typeof value !== 'string') return value;
  const rules = Object.entries(statusDomains.suggestions || {}).sort((a,b)=>b[0].length-a[0].length);
  for (const [source, translated] of rules) {
    if (value === source) return translated;
    if (value.startsWith(source + ' — ') && value.length > source.length+3)
      return translated + value.slice(source.length);
  }
  return value;
}
'''
