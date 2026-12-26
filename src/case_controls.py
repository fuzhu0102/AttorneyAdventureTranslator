"""Restricted rendering of career case breadcrumbs, phase and hearing room."""

import re

KEY = 'renderer/career/case controls'
CASE = 'Case {0}'
ROOM = 'Courtroom {0}'
FIRST_ROOM = 'First Appearance Courtroom {0}'
TRIAL_DATE = 'Set by the court at the arraignment ({0})'


def collect(screen, data, record, dest):
    if screen == 'Main game' and all(x in data for x in (b'`Case ${', b'.caseNumber||"#"', b'breadcrumbs:', b'case_workspace')):
        record(dest, CASE, 'Career • case breadcrumb • case number', KEY, ('{0}',), 2, preserve_existing=True)
    if screen == 'Main game' and len(re.findall(rb'courtroom:`First Appearance Courtroom \${1\+Math\.floor\([\w$]+\(\)\*4\)}`', data)) == 1:
        record(dest, FIRST_ROOM, 'Career • first appearance • courtroom identifier', KEY, ('{0}',), 2, preserve_existing=True)
    if screen == 'PracticeDashboard' and len(re.findall(rb'([\w$]+)=([\w$]+)=>\2<0\?`\$\{Math\.abs\(\2\)\}d overdue`:\2===0\?"today":\2===1\?"tomorrow":`in \$\{\2\}d`', data)) == 1:
        for label in ('in {0}d', '{0}d overdue'):
            record(dest, label, 'Career • upcoming trial countdown', KEY, ('{0}',), 2, preserve_existing=True)
    if screen == 'ArraignmentOverlay' and len(re.findall(rb'defendant:"Defendant",plaintiff:"Plaintiff",appellant:"Appellant"', data)) == 1 and b'defendantRole:' in data:
        for label in ('Plaintiff', 'Appellant'):
            record(dest, label, 'Career • case list • party role', KEY, (), 2, preserve_existing=True)
    if screen == 'CaseWorkspaceView' and all(x in data for x in (b'.docketDate," - ",', b'.courtroom', b'First Appearance')):
        record(dest, ROOM, 'Career • first appearance • courtroom identifier', KEY, ('{0}',), 2, preserve_existing=True)


def rules(translated):
    result = [(item.source, value) for item, value in translated if item.source in (CASE, ROOM, FIRST_ROOM)]
    dates = {value for item, value in translated if item.source == TRIAL_DATE and item.expanded == ('{0}',)}
    if len(dates) == 1:
        result.append((TRIAL_DATE, next(iter(dates))))
    return result


def patch(data, name):
    if re.search(r'(?:^|/)PracticeDashboard-[\w-]+\.js$', name):
        pattern = rb'(\.jsxs\("span",\{)(children:\[([\w$]+)\.defendantName,\3\.defendantRole\?` \(\$\{\3\.defendantRole\}\)`:""," \xe2\x80\xa2 ",\3\.caseNumber\]\})'
        matches = list(re.finditer(pattern, data))
        if len(matches) == 1:
            data = re.sub(pattern, rb'\1"data-aat-case-list-role":true,\2', data, count=1)
        producer = re.compile(rb'([\w$]+)=([\w$]+)=>\2<0\?`\$\{Math\.abs\(\2\)\}d overdue`:\2===0\?"today":\2===1\?"tomorrow":`in \$\{\2\}d`')
        found = list(producer.finditer(data))
        if len(found) == 1:
            fn = re.escape(found[0].group(1))
            site = re.compile(rb'(\.jsx\("span",\{className:`font-mono text-xs font-bold w-20 text-right \$\{[\w$]+\([\w$]+\.daysOut\)\}`,)(children:' + fn + rb'\([\w$]+\.daysOut\)\})')
            if len(site.findall(data)) == 1:
                data = site.sub(rb'\1"data-aat-trial-countdown":true,\2', data, count=1)
        return data
    if not re.search(r'(?:^|/)CaseWorkspaceView-[\w-]+\.js$', name):
        return data
    pattern = rb'(title:"First appearance recorded",description:)([\w$]+\.firstAppearance\?\.courtroom\?[\w$]+\.firstAppearance\.courtroom:"Initial hearing logged\.")'
    matches = list(re.finditer(pattern, data))
    if len(matches) != 1:
        return data
    m = matches[0]
    return (b'import {caseControlRoom as __aatCaseControlRoom} from "./attorney-adventure-localization.js";\n'
            + data[:m.start(2)] + b'__aatCaseControlRoom(' + m.group(2) + b')' + data[m.end(2):])


RENDERER = r'''
function caseControlRoom(value) {
  if (typeof value !== 'string') return value;
  const match=/^Courtroom ([1-9][0-9]{0,2}[A-Z]?)$/.exec(value) || /^First Appearance Courtroom ([1-9][0-9]{0,2})$/.exec(value);
  const key=value.startsWith('First Appearance Courtroom ') ? 'First Appearance Courtroom {0}' : 'Courtroom {0}';
  const rule=new Map(localization.caseControlRules || []).get(key);
  return match && typeof rule==='string' && (rule.match(/\{0\}/g)||[]).length===1
    ? rule.replace('{0}',()=>match[1]) : value;
}
let caseControlExactIndex;
function caseControlChildren(tag, props) {
  if (tag!=='span' && tag!=='p') return undefined;
  const classes=typeof props?.className==='string' ? props.className.split(/\s+/) : [];
  const original=props.children;
  if (tag==='span' && props['data-aat-trial-countdown']===true && typeof original==='string') {
    if (/^(?:in [0-9]{1,5}d|[0-9]{1,5}d overdue)$/.test(original) && typeof template==='function') {
      const value=template(original,1);
      if (value!==original) return value;
    }
    if (original==='today' || original==='tomorrow') return exact.get(original);
  }
  if (tag==='span' && props['data-aat-case-list-role']===true && Array.isArray(original) && original.length===4
      && typeof original[0]==='string' && typeof original[1]==='string' && original[2]===' • '
      && typeof original[3]==='string') {
    const role=/^ \((Defendant|Plaintiff|Appellant|Client)\)$/.exec(original[1]);
    const translated=role && exact.get(role[1]);
    if (typeof translated==='string' && translated) return [original[0],` (${translated})`,original[2],original[3]];
  }
  const rules=new Map(localization.caseControlRules || []);
  const format=(key, value)=>{
    const rule=rules.get(key);
    return typeof rule==='string' && (rule.match(/\{0\}/g)||[]).length===1 ? rule.replace('{0}',()=>value) : undefined;
  };
  if (tag==='p' && props['data-testid']==='arraignment-set-for'
      && /^zh(?:-|$)/i.test(localization.targetLocale || '')
      && Array.isArray(original) && original.length===3
      && original[0]==='The court has set the arraignment for ' && original[2]==='. It is held on that day.'
      && typeof original[1]==='string' && typeof __aatDate==='function' && typeof template==='function') {
    const date=/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(original[1]);
    const months=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
    if (date && Number(date[1])>=1 && Number(date[1])<=12) {
      const dated=__aatDate(months[Number(date[1])-1]+' '+date[2]+', '+date[3]);
      if (typeof dated==='string' && /^\d{4}年\d{1,2}月\d{1,2}日$/.test(dated)) {
        // JSX children use mode 2; the same sentence may also exist as a
        // mode-1 source, so prefer the display rule and retain that fallback.
        const source=original[0]+dated+original[2];
        let rendered=template(source,2);
        if (rendered===source) rendered=template(source,1);
        if (rendered!==source) return rendered;
      }
    }
  }
  if (tag==='span' && !props.className && Array.isArray(original) && original.length===4 && original[0]==='Scheduled: ' && original[2]===' - '
      && typeof original[1]==='string' && /^\d{4}-\d{2}-\d{2}$/.test(original[1]) && typeof original[3]==='string') {
    const translated=caseControlRoom(original[3]);
    if (translated!==original[3]) return [localize(original[0]),original[1],original[2],translated];
  }
  if (((tag==='span' && props.className==='text-slate-300') || (tag==='p' && props['data-testid']==='days-to-trial-at-arraignment'))
      && Array.isArray(original) && original.length===3 && original[0]==='Set by the court at the arraignment (' && original[2]===')'
      && typeof original[1]==='string' && /^(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{1,2}$/.test(original[1])
      && /^zh(?:-|$)/i.test(localization.targetLocale || '') && typeof __aatDate==='function') {
    const dated=__aatDate(original[1]+', 2000');
    const localized=typeof dated==='string' && /^2000年/.test(dated) ? dated.slice('2000年'.length) : undefined;
    if (localized) return format('Set by the court at the arraignment ({0})',localized);
  }
  if (tag==='span' && classes.includes('breadcrumb__text') && typeof original==='string') {
    const match=/^Case ((?:[A-Z]{1,8}-\d{4}-\d+|#[A-Za-z0-9-]{1,4}))$/.exec(original);
    if(match) return format('Case {0}',match[1]);
  }
  if (tag==='p' && props.className==='text-lg font-semibold text-purple-200 uppercase' && typeof original==='string' && /^[A-Za-z][A-Za-z _-]{0,79}$/.test(original)) {
    if (!caseControlExactIndex) {
      caseControlExactIndex=new Map();
      for (const [key,translation] of exact) {
        const folded=key.toLowerCase();
        if(!caseControlExactIndex.has(folded)) caseControlExactIndex.set(folded,new Set());
        caseControlExactIndex.get(folded).add(translation);
      }
    }
    const values=caseControlExactIndex.get(original.toLowerCase());
    if(values?.size===1) return [...values][0];
  }
  if (tag==='p' && props.className==='text-sm text-[var(--color-text-primary)] leading-relaxed' && Array.isArray(original) && original.length===3 && original[1]===' - ' && typeof original[0]==='string' && typeof original[2]==='string') {
    const date=/^(?:\d{1,2}\/\d{1,2}\/\d{4}|\d{4}-\d{2}-\d{2})$/.test(original[0]);
    const translated=date ? caseControlRoom(original[2]) : original[2];
    if(translated!==original[2]) return [original[0],original[1],translated];
  }
  return undefined;
}
'''
