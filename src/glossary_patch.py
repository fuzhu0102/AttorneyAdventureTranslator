"""Preserve glossary interaction while translating known parent sentences."""
import json
import re
from functools import lru_cache
from tree_sitter import Language, Parser
import tree_sitter_javascript


@lru_cache(maxsize=1)
def _language():
    return Language(tree_sitter_javascript.language())


def _parser():
    return Parser(_language())

FALLBACK = [
    {'parent':'Standard practice. The affidavit is the record; if it holds, the court makes the finding and moves on to release.', 'pieces':['Standard practice. The ','affidavit',' is the record; if it holds, the court makes the finding and moves on to release.'], 'translated':['标准做法。','宣誓书','是案卷依据；如果内容成立，法庭将作出认定并继续处理释放事宜。']},
    {'parent':'Shores up a thin affidavit, but everything you read in is something the defense can cross-examine later, and it costs docket time now.', 'pieces':['Shores up a thin ','affidavit',', but everything you read in is something the defense can cross-examine later, and it costs docket time now.'], 'translated':['可以补强内容单薄的','宣誓书','，但你当庭宣读的内容日后都可能受到辩方交叉询问，而且这会占用当前庭审时间。']},
    {'parent':'Argue a substantial risk of failure to appear, and ask for bail in a stated amount', 'pieces':['Argue a substantial risk of failure to appear, and ask for ','bail',' in a stated amount'], 'translated':['主张存在重大不出庭风险，并请求法庭设定','保释金','金额。']},
    {'parent':'Needs something concrete - prior FTAs, no verified address. Money bail on an indigent defendant is a detention order, and the court has to justify it as one.', 'pieces':['Needs something concrete - prior FTAs, no verified address. Money ','bail',' on an indigent defendant is a detention order, and the court has to justify it as one.'], 'translated':['需要具体依据，例如此前未出庭或住址未核实。对无力支付的被告设置','保释金','等同于羁押令，法庭必须就此说明理由。']},
]


def javascript(target):
    locale = target.lower().split('-')
    simplified = locale[0] == 'zh' and not any(x in {'hant','tw','hk','mo'} for x in locale[1:])
    payload=json.dumps(FALLBACK if simplified else [], ensure_ascii=True).replace('<','\\u003c')
    return r'''
const glossaryFragments = __DATA__;
export function localizeGlossaryPart(parent, part, parts, terms) {
  try {
    if (typeof parent !== 'string' || !Array.isArray(parts) || parts.length !== 3 || !Array.isArray(terms)) return part;
    const translated = searchLocalize(parent);
    if (typeof translated === 'string' && translated !== parent && parts.join('') === translated) return part;
    const index = parts.indexOf(part);
    if (index < 0 || parts.lastIndexOf(part) !== index) return part;
    const term = terms.find(item => typeof item.term === 'string' && item.term.toLowerCase() === String(parts[1]).toLowerCase());
    if (!term) return part;
    const translatedTerm = searchLocalize(term.term);
    if (translated !== parent && translatedTerm !== term.term && translatedTerm && translated.indexOf(translatedTerm) >= 0 && translated.indexOf(translatedTerm) === translated.lastIndexOf(translatedTerm)) {
      const at = translated.indexOf(translatedTerm);
      return [translated.slice(0,at), translatedTerm, translated.slice(at+translatedTerm.length)][index];
    }
    const row = glossaryFragments.find(item => item.parent === parent && item.pieces.every((piece,i) => piece === parts[i]));
    return row ? row.translated[index] : part;
  } catch (_) { return part; }
}
'''.replace('__DATA__',payload)


def patch(data, name, facade_name):
    original = data
    if not re.fullmatch(r'index-[\w-]+\.js',name.rsplit('/',1)[-1]): return data
    parser=_parser()
    root=parser.parse(data).root_node
    if root.has_error:return data
    stack=[root];found=[]
    while stack:
        node=stack.pop();stack.extend(reversed(node.named_children))
        if node.type!='variable_declarator':continue
        value=node.child_by_field_name('value')
        if value is None or value.type!='arrow_function':continue
        raw=data[value.start_byte:value.end_byte]
        if b'glossary-term' not in raw or b'.split(' not in raw or b'.term.toLowerCase()' not in raw:continue
        args=value.child_by_field_name('parameters')
        match=re.search(rb'\btext\s*:\s*([A-Za-z_$][\w$]*)\s*,\s*interactive\s*:',data[args.start_byte:args.end_byte] if args else b'')
        if not match:continue
        parent=match.group(1)
        split=re.search(rb'([A-Za-z_$][\w$]*)='+re.escape(parent)+rb'\?'+re.escape(parent)+rb'\.split\(',raw)
        term=re.search(rb'([A-Za-z_$][\w$]*)\.find\([A-Za-z_$][\w$]*=>[A-Za-z_$][\w$]*\.term\.toLowerCase\(\)',raw)
        if not split or not term:continue
        pieces,terms=split.group(1),term.group(1)
        children=[];todo=[value]
        while todo:
            child=todo.pop();todo.extend(reversed(child.named_children))
            if child.type!='pair':continue
            key=child.child_by_field_name('key');v=child.child_by_field_name('value')
            if key is not None and v is not None and data[key.start_byte:key.end_byte]==b'children' and v.type=='identifier':
                c=data[v.start_byte:v.end_byte]
                if re.search(rb'\.map\(\('+re.escape(c)+rb',',raw):children.append(v)
        if len(children)==3:found.append((parent,pieces,terms,children))
    if len(found)!=1:return data
    parent,pieces,terms,children=found[0];alias=b'__attorneyGlossaryPart'
    while re.search(rb'(?<![\w$])'+alias+rb'(?![\w$])',data):alias+=b'_'
    for child in sorted(children,key=lambda x:x.start_byte,reverse=True):
        part=data[child.start_byte:child.end_byte]
        data=data[:child.start_byte]+alias+b'('+b','.join([parent,part,pieces,terms])+b')'+data[child.end_byte:]
    result=b'import {localizeGlossaryPart as '+alias+b'} from '+json.dumps('./'+facade_name).encode()+b';\n'+data
    return original if parser.parse(result).root_node.has_error else result
