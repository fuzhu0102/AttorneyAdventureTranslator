"""Restricted rendering of career case breadcrumbs, phase and hearing room."""

KEY = 'renderer/career/case controls'
CASE = 'Case {0}'
ROOM = 'Courtroom {0}'


def collect(screen, data, record, dest):
    if screen == 'Main game' and all(x in data for x in (b'`Case ${', b'.caseNumber||"#"', b'breadcrumbs:', b'case_workspace')):
        record(dest, CASE, 'Career • case breadcrumb • case number', KEY, ('{0}',), 2, preserve_existing=True)
    if screen == 'CaseWorkspaceView' and all(x in data for x in (b'.docketDate," - ",', b'.courtroom', b'First Appearance')):
        record(dest, ROOM, 'Career • first appearance • courtroom identifier', KEY, ('{0}',), 2, preserve_existing=True)


def rules(translated):
    return [(item.source, value) for item, value in translated if item.source in (CASE, ROOM)]


RENDERER = r'''
let caseControlExactIndex;
function caseControlChildren(tag, props) {
  if (tag!=='span' && tag!=='p') return undefined;
  const classes=typeof props?.className==='string' ? props.className.split(/\s+/) : [];
  const original=props.children;
  const rules=new Map(localization.caseControlRules || []);
  const format=(key, value)=>{
    const rule=rules.get(key);
    return typeof rule==='string' && (rule.match(/\{0\}/g)||[]).length===1 ? rule.replace('{0}',()=>value) : undefined;
  };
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
    const room=/^Courtroom ([A-Za-z0-9-]{1,12})$/.exec(original[2]);
    const date=/^(?:\d{1,2}\/\d{1,2}\/\d{4}|\d{4}-\d{2}-\d{2})$/.test(original[0]);
    const translated=room && date ? format('Courtroom {0}',room[1]) : undefined;
    if(translated!==undefined) return [original[0],original[1],translated];
  }
  return undefined;
}
'''
