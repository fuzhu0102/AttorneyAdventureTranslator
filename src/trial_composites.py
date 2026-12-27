"""Proven trial display sources which are assembled indirectly by the game."""
import json
import re

KEY = 'renderer/trial/composite display'
PEOPLE = ('Charged with {0}.', 'Held in the county jail.', 'Not in custody.')
_ID = rb'[A-Za-z_$][\w$]*'


def collect(screen, root, data, walk, name, literal, record, dest):
    """Collect the two source tables actually merged into the visible glossary."""
    if screen != 'Main game':
        return
    if all(x in data for x in (b'Charged with ${', b'Held in the county jail.', b'Not in custody.', b'.filter(Boolean).join(" ")')):
        for source in PEOPLE:
            record(dest, source, 'Career • defendant background', KEY,
                   ('{0}',) if '{0}' in source else (), 2, preserve_existing=True)
    # The merger normalizes terms and retains the longer of the two definitions.
    pattern = (rb'for\(const (' + _ID + rb') of (' + _ID + rb')\)[^;]{0,160};'
               rb'for\(const (' + _ID + rb') of (' + _ID + rb')\)\{'
               rb'(?=[\s\S]{0,300}?\.definition\.length>[\s\S]{0,100}?\.definition\.length)')
    matches = list(re.finditer(pattern, data))
    if len(matches) != 1:
        return
    table_names = {matches[0].group(2).decode(), matches[0].group(4).decode()}
    arrays = {}
    for node in walk(root):
        if node.type != 'variable_declarator':
            continue
        key = name(node.child_by_field_name('name'), data)
        value = node.child_by_field_name('value')
        if key in table_names and value is not None and value.type == 'array':
            arrays.setdefault(key, []).append(value)
    if set(arrays) != table_names or any(len(value) != 1 for value in arrays.values()):
        return
    for table in arrays.values():
        for obj in table[0].named_children:
            if obj.type != 'object':
                continue
            fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                      for p in obj.named_children if p.type == 'pair'}
            if not {'term', 'definition', 'category'} <= fields.keys():
                continue
            values = {}
            for field in ('term', 'definition', 'category'):
                node = fields[field]
                value = literal(node, data) if node.type == 'string' else None
                if value is None or value[1] or not value[0].strip():
                    break
                values[field] = value[0]
            if len(values) != 3:
                continue
            for field, value in values.items():
                record(dest, value, 'Trial glossary • ' + field, KEY, (), 2, preserve_existing=True)


def rules(translated):
    return [(item.source, value) for item, value in translated if item.source in PEOPLE]


def patch(data, path, parse, walk, facade):
    """Patch only the proven glossary component, preserving its original keys."""
    if not re.fullmatch(r'index-[\w-]+\.js', path.rsplit('/', 1)[-1]):
        return data
    root = parse(data, path).root_node
    matches = []
    for node in walk(root):
        if node.type != 'variable_declarator':
            continue
        value = node.child_by_field_name('value')
        if value is None or value.type != 'arrow_function':
            continue
        raw = data[value.start_byte:value.end_byte]
        if b'glossary-term' in raw and b'.term.toLowerCase()' in raw and b'.split(' in raw:
            matches.append((value, raw))
    if len(matches) != 1:
        return data
    value, raw = matches[0]
    split = re.search(rb'(' + _ID + rb')=(' + _ID + rb')\?\2\.split\((' + _ID + rb')\):\[\]', raw)
    find = re.search(rb'(' + _ID + rb')\.find\((' + _ID + rb')=>\2\.term\.toLowerCase\(\)===(' + _ID + rb')\)', raw)
    titles = list(re.finditer(rb'title:(' + _ID + rb')\((' + _ID + rb')\.definition,\2\.term\)', raw))
    if not split or not find or len(titles) != 2:
        return data
    helper = b'__attorneyTrialGlossary'
    while re.search(rb'(?<![\w$])' + helper + rb'(?![\w$])', data):
        helper += b'_'
    changes = []
    changes.append((split.start(), split.end(), split.group(1) + b'=' + helper + b'Parts(' + split.group(2) + b',' + find.group(1) + b',' + split.group(3) + b')'))
    changes.append((find.start(), find.end(), helper + b'Find(' + find.group(1) + b',' + find.group(3) + b')'))
    for match in titles:
        changes.append((match.start(), match.end(), b'title:' + match.group(1) + b'(' + helper + b'Text(' + match.group(2) + b'.definition),' + match.group(2) + b'.term)'))
    for start, end, replacement in sorted(changes, reverse=True):
        raw = raw[:start] + replacement + raw[end:]
    result = data[:value.start_byte] + raw + data[value.end_byte:]
    people = rb'(className:"text-base leading-relaxed",style:\{color:"var\(--color-text-primary\)"\},children:)(' + _ID + rb'\.about)'
    if b'Charged with ${' in result and b'Held in the county jail.' in result:
        result = re.sub(people, lambda m: m.group(1) + helper + b'People(' + m.group(2) + b')', result)
    imports = (b'import {trialGlossaryParts as ' + helper + b'Parts,trialGlossaryFind as ' + helper + b'Find,trialPeopleDescription as ' + helper + b'People,searchLocalize as ' + helper + b'Text} from ' + json.dumps('./' + facade).encode() + b';\n')
    result = imports + result
    try:
        parsed = parse(result, path)
    except ValueError:
        return data
    return data if parsed.root_node.has_error else result


RENDERER = r'''
function trialPeopleDescription(value) {
  if (typeof value!=='string') return value;
  const match=/^Charged with (.+)\. (Held in the county jail\.|Not in custody\.)$/.exec(value);
  if (!match) return value;
  const rules=new Map(localization.trialPeopleRules || []);
  const charge=typeof careerDisplayProps==='function' ? careerDisplayProps('span',{'data-aat-career-display':'charges',children:match[1]}).children : match[1];
  const format=rules.get('Charged with {0}.');
  const left=typeof format==='string' && (format.match(/\{0\}/g)||[]).length===1 ? format.replace('{0}',()=>charge) : 'Charged with '+charge+'.';
  return left+' '+(rules.get(match[2]) ?? match[2]);
}
function trialGlossaryTranslatedTerm(item) {
  if (!item || typeof item.term !== 'string') return undefined;
  const value=searchLocalize(item.term);
  if (typeof value!=='string' || value===item.term || value.trim().length<2) return undefined;
  return value;
}
const trialGlossaryCache=new WeakMap();
function trialGlossaryData(terms) {
  const cached=trialGlossaryCache.get(terms);
  if (cached!==undefined) return cached;
  const entries=new Map(), lookup=new Map();
  const add=(key,item)=>{
    let items=lookup.get(key);
    if (!items) { items=[]; lookup.set(key,items); }
    if (!items.includes(item)) items.push(item);
  };
  for (const item of terms) {
    if (!item || typeof item.term!=='string') continue;
    add(item.term.toLowerCase(),item);
    const word=trialGlossaryTranslatedTerm(item);
    if (!word) continue;
    const key=word.toLowerCase();
    add(key,item);
    if (!entries.has(key)) entries.set(key,[]);
    entries.get(key).push(word);
  }
  const words=[...entries].filter(([,v])=>v.length===1).map(([,v])=>v[0]).sort((a,b)=>b.length-a.length);
  let regex=null;
  if (words.length) {
    const escaped=words.map(x=>x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'));
    regex=new RegExp('('+escaped.join('|')+')','gi');
  }
  const data={regex,lookup};
  trialGlossaryCache.set(terms,data);
  return data;
}
function trialGlossaryParts(text, terms, originalPattern) {
  if (typeof text!=='string' || !text || !Array.isArray(terms)) return text ? String(text).split(originalPattern) : [];
  const translated=searchLocalize(text);
  if (typeof translated!=='string' || translated===text) return text.split(originalPattern);
  const regex=trialGlossaryData(terms).regex;
  if (!regex) return [translated];
  return translated.split(regex);
}
function trialGlossaryFind(terms, word) {
  if (!Array.isArray(terms) || typeof word!=='string') return undefined;
  const found=trialGlossaryData(terms).lookup.get(word.toLowerCase());
  return found && found.length===1 ? found[0] : undefined;
}
'''
