"""Display-only handling for verified career and courtroom composite fields."""
import re
from functools import lru_cache

from tree_sitter import Language, Parser
import tree_sitter_javascript

CAPTION_KEY = 'renderer/career/generated case caption'


@lru_cache(maxsize=1)
def _language():
    return Language(tree_sitter_javascript.language())


def _parser():
    return Parser(_language())


def _walk(node):
    todo = [node]
    while todo:
        current = todo.pop()
        yield current
        todo.extend(reversed(current.named_children))


def _raw(data, node):
    return data[node.start_byte:node.end_byte]


def _string_value(data, node):
    if node is None or node.type != 'string':
        return None
    raw = _raw(data, node)
    if len(raw) < 2 or raw[:1] not in (b'"', b"'") or raw[-1:] != raw[:1]:
        return None
    if b'\\' in raw[1:-1]:
        return None
    return raw[1:-1]


def _patch_index(data):
    parser = _parser()
    root = parser.parse(data).root_node
    if root.has_error:
        return data
    sites = []
    for node in _walk(root):
        if node.type != 'object':
            continue
        pairs = []
        for pair in node.named_children:
            if pair.type != 'pair':
                continue
            key, value = pair.child_by_field_name('key'), pair.child_by_field_name('value')
            if key is None or value is None:
                continue
            pairs.append((pair, _raw(data, key), value))
        for index in range(len(pairs) - 1):
            pair, key, value = pairs[index]
            next_pair, next_key, children = pairs[index + 1]
            if key != b'className' or next_key != b'children':
                continue
            if _string_value(data, value) != b'text-xs text-[var(--color-text-secondary)]':
                continue
            if children.type != 'call_expression':
                continue
            function = children.child_by_field_name('function')
            args = children.child_by_field_name('arguments')
            if function is None or function.type != 'identifier' or args is None or \
                    len(args.named_children) != 2:
                continue
            charges, severity = args.named_children
            if charges.type != 'member_expression' or severity.type != 'member_expression':
                continue
            charges_prop = charges.child_by_field_name('property')
            severity_prop = severity.child_by_field_name('property')
            if charges_prop is None or severity_prop is None or \
                    _raw(data, charges_prop) != b'charges' or _raw(data, severity_prop) != b'severity':
                continue
            sites.append(next_pair)
    if len(sites) != 1:
        return data
    target = sites[0]
    result = data[:target.start_byte] + b'"data-aat-career-display":"severity",' + data[target.start_byte:]
    return result if not parser.parse(result).root_node.has_error else data
CAPTION_SOURCE = 'State of Blorshington v. {0}'


def collect(screen, data, record, dest):
    if screen == 'Main game' and b'Blorshington' in data and re.search(rb'\$\{\w+\} v\. \$\{\w+\?\.trim\(\)\|\|"John Doe"\}', data):
        record(dest, CAPTION_SOURCE, 'Career • generated case caption', CAPTION_KEY, ('{0}',), 2, preserve_existing=True)


def rules(translated):
    return [value for item, value in translated if item.key == CAPTION_KEY and item.source == CAPTION_SOURCE]


def patch(data, path):
    """Mark specific JSX props; leave all stored values and inputs untouched."""
    base = path.rsplit('/', 1)[-1]
    if re.fullmatch(r'index-[\w-]+\.js', base):
        return _patch_index(data)
    patterns = []
    ident = rb'[A-Za-z_$][\w$]*'
    if re.fullmatch(r'CaseWorkspaceView-[\w-]+\.js', base):
        patterns += [
            (rb'(className:"text-slate-200",)(children:' + ident + rb'\.charges\.join\(" \xc2\xb7 "\)\|\|"None filed")', b'charges'),
            (rb'(className:"font-serif text-2xl font-semibold text-slate-100",)(children:' + ident + rb'\.caption)', b'caption'),
        ]
    if re.fullmatch(r'PracticeDashboard-[\w-]+\.js', base):
        patterns.append((rb'(className:"text-slate-200",)(children:' + ident + rb'\.suggestedCharges\.join\(", "\))', b'charges'))
    if re.fullmatch(r'TrialView-[\w-]+\.js', base):
        patterns.append((rb'(className:"trialview-modal__charges",)(children:' + ident + rb'\.charges\.map\([^)]*\)\.join\(", "\))', b'charges'))
    if re.fullmatch(r'VersusApp-[\w-]+\.js', base):
        patterns.append((rb'(\.jsxs\("li",\{)(children:\[[^\[\]]{0,300}?" \xe2\x80\x94 ",' + ident + rb'\.name,", ",' + ident + rb'\.occupation\])', b'juror'))
    for pattern, kind in patterns:
        data = re.sub(pattern, lambda m: m.group(1) + b'"data-aat-career-display":"' + kind + b'",' + m.group(2), data)
    return data


RENDERER = r'''
let careerDisplayExactIndex, careerDisplaySeverityIndex, careerDisplayTerms;
function careerCaptionSpacing(value) {
  if (!/^zh(?:-|$)/i.test(localization.targetLocale || '')) return value;
  const cjk='[\\p{Script=Han}\\p{Script=Hiragana}\\p{Script=Katakana}\\p{Script=Hangul}]';
  return value.replace(new RegExp('(\\p{Script=Latin})('+cjk+')','gu'),'$1 $2')
    .replace(new RegExp('('+cjk+')(\\p{Script=Latin})','gu'),'$1 $2');
}
function careerDisplayProps(tag, props, localizedChildren=props?.children) {
  const kind=props?.['data-aat-career-display'];
  if (!kind) return undefined;
  const clean={...props,children:localizedChildren}; delete clean['data-aat-career-display'];
  const original=props.children;
  const exactFold=value => {
    if (typeof value !== 'string') return undefined;
    if (!careerDisplayExactIndex) {
      careerDisplayExactIndex=new Map();
      for (const [key,translation] of exact) {
        const lower=key.toLowerCase(); if(!careerDisplayExactIndex.has(lower)) careerDisplayExactIndex.set(lower,new Set());
        careerDisplayExactIndex.get(lower).add(translation);
      }
    }
    const values=careerDisplayExactIndex.get(value.toLowerCase()) ?? new Set();
    return values.size===1 ? [...values][0] : undefined;
  };
  if (kind==='juror' && tag==='li' && Array.isArray(original) && original.length===5 &&
      original[1]===' — ' && original[3]===', ' && typeof original[2]==='string' && typeof original[4]==='string') {
    const occupation=exactFold(original[4]);
    if (occupation!==undefined) {
      const first=Array.isArray(localizedChildren) && localizedChildren.length ? localizedChildren[0] : original[0];
      clean.children=[first,...original.slice(1,4),occupation];
    }
    return clean;
  }
  if (typeof original!=='string') return clean;
  const aliases=new Map();
  if (!careerDisplayTerms && typeof chargeCatalog !== 'undefined') for (const row of chargeCatalog) {
    if (!row.translation) continue;
    for (const term of [row.name,...(row.aliases||[])]) {
      if (!term) continue;
      const key=term.toLowerCase(); if (!aliases.has(key)) aliases.set(key,new Set());
      aliases.get(key).add(row.translation);
    }
  }
  if (!careerDisplayTerms) careerDisplayTerms=[...aliases].filter(([,v])=>v.size===1).map(([k,v])=>[k,[...v][0]]).sort((a,b)=>b[0].length-a[0].length);
  const terms=careerDisplayTerms;
  const severity=value=>{
    if (!careerDisplaySeverityIndex) {
      careerDisplaySeverityIndex=new Map();
      for (const [key,translation] of (localization.versusEnums || [])) {
        const parts=key.split('\0');
        if (parts.length!==2 || parts[0].toLowerCase()!=='severity') continue;
        const label=parts[1].toLowerCase();
        if (!careerDisplaySeverityIndex.has(label)) careerDisplaySeverityIndex.set(label,new Set());
        careerDisplaySeverityIndex.get(label).add(translation);
      }
    }
    const values=new Set(careerDisplaySeverityIndex.get(value.toLowerCase()) || []);
    exactFold(value); // Initialize the case-folded exact index once.
    for (const translation of (careerDisplayExactIndex.get(value.toLowerCase()) || [])) values.add(translation);
    return values.size===1 ? [...values][0] : undefined;
  };
  const chinese=typeof chargeLocale!=='undefined' && /^zh(?:-|$)/i.test(chargeLocale);
  const list=value=>{
    const sep=/^(?: · |, |; | \+ )/; let result='', rest=value;
    while(rest) {
      const lower=rest.toLowerCase();
      const found=terms.find(([key])=>lower.startsWith(key) && (rest.length===key.length || sep.test(rest.slice(key.length))));
      if(found) { result+=found[1]; rest=rest.slice(found[0].length); }
      else { const at=rest.search(/ · |, |; | \+ /); if(at<0) {result+=rest;break;} result+=rest.slice(0,at); rest=rest.slice(at); }
      const delimiter=sep.exec(rest);
      if(delimiter) {
        const after=rest.slice(delimiter[0].length), lowerAfter=after.toLowerCase();
        const nextKnown=terms.some(([key])=>lowerAfter.startsWith(key) && (after.length===key.length || sep.test(after.slice(key.length))));
        result+=chinese && delimiter[0]===', ' && (found || nextKnown) ? '、' : delimiter[0];
        rest=after;
      } else if(rest) {result+=rest;break;}
    }
    return result;
  };
  if(kind==='charges') { const localized=list(original); if(localized!==original) clean.children=localized; }
  else if(kind==='severity') {
    const match=/^(.*?)( · )(felony|misdemeanor)$/i.exec(original);
    if(match) {
      const title=/^([^\r\n—]{1,100} — )(.*)$/.exec(match[1]);
      const charges=title ? title[2] : match[1];
      const localized=list(charges);
      const rendered=(title ? title[1] : '')+localized+match[2]+(severity(match[3])??match[3]);
      if(rendered!==original) clean.children=rendered;
    }
  } else if(kind==='caption') {
    const match=/^(State of Blorshington v\. )([^\r\n]{1,160})$/.exec(original);
    const rules=localization.careerCaptionRules || [];
    if(match && rules.length===1 && typeof rules[0]==='string' && (rules[0].match(/\{0\}/g)||[]).length===1)
      clean.children=careerCaptionSpacing(rules[0].replace('{0}',()=>match[2]));
  }
  return clean;
}
function careerDisplayText(value) {
  if (typeof value !== 'string') return undefined;
  let kind;
  if (/^State of Blorshington v\. [^\r\n]{1,160}$/.test(value)) kind='caption';
  else if (/^.{1,300} · (?:felony|misdemeanor)$/i.test(value)) kind='severity';
  else return undefined;
  const output=careerDisplayProps('div',{'data-aat-career-display':kind,children:value}).children;
  return output===value ? undefined : output;
}
'''
