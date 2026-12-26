"""Find existing charge-name translations to use only as translation references."""
import re
from collections import defaultdict

_NAME_KEY = re.compile(r'^renderer/Main game/game data ([a-z0-9_]+)/name$')
_CASE_KEY = re.compile(r'^renderer/Main game/game data (?:case_[a-z0-9_]+/(?:description|summary|title)|ev_[a-z0-9_]+/description|doc_[a-z0-9_]*charging/summary)$')
_EXTENDED_CASE_KEY = re.compile(r'^renderer/Main game/game data (?:case|pba|ev|disc|doc)_[a-z0-9_]+/(?:description|summary|title)$')
_DOC_KEY = re.compile(r'^renderer/Main game/game data (?:doc|disc)_[a-z0-9_]+/(?:content|body)$')
_CASE_FIELDS = {'renderer/VersusApp/visible data/case summary',
                'renderer/VersusApp/visible data/case title',
                'renderer/VersusApp/visible data/case charge',
                'renderer/Main game/game data/name'}
_VALID = re.compile(r"[A-Za-z][A-Za-z0-9'() -]{2,119}\Z")
_DEGREE = re.compile(r'^(.*?) in the (First|Second|Third|Fourth) Degree$',re.I)
_ORDINAL = {'first':'1','second':'2','third':'3','fourth':'4'}
_SUFFIX = {'first':'1st','second':'2nd','third':'3rd','fourth':'4th'}


def _allowed(entry):
    key=entry.get('key',''); source=entry.get('source','')
    if isinstance(key,str) and _DOC_KEY.fullmatch(key):
        return isinstance(source,str) and 3<=len(source)<=20000 and not re.search(r'[{}]|https?://|[\w.+-]+@[\w.-]+',source)
    return (isinstance(key,str) and (key in _CASE_FIELDS or bool(_CASE_KEY.fullmatch(key)) or bool(_EXTENDED_CASE_KEY.fullmatch(key)))
            and isinstance(source,str) and 3<=len(source)<=800
            and not re.search(r'[{}\n\r]|https?://|[\w.+-]+@[\w.-]+',source))


def build(catalog, entries, pending):
    """Return {pending id: {literal English match: existing canonical translation}}.

    The inputs are read only. Ambiguous or absent references are omitted.
    """
    if not isinstance(catalog,list) or not isinstance(entries,list) or not isinstance(pending,list):return {}
    rows={x.get('id'):x for x in catalog if isinstance(x,dict) and isinstance(x.get('id'),str) and isinstance(x.get('name'),str)}
    def root(ident):
        visited=set()
        while ident in rows and rows[ident].get('aliasOf'):
            if ident in visited:return None
            visited.add(ident);ident=rows[ident]['aliasOf']
        return ident if ident in rows else None
    groups=defaultdict(list)
    for ident,row in rows.items():
        rid=root(ident)
        if rid:groups[rid].append(row)
    candidates={}
    for rid,group in groups.items():
        name=rows[rid]['name']
        if not _VALID.fullmatch(name) or len(name.split())<2:continue
        ids={x['id'] for x in group}; translations=defaultdict(set)
        for entry in entries:
            if not isinstance(entry,dict) or entry.get('source')!=name:continue
            key=entry.get('key','');match=_NAME_KEY.fullmatch(key) if isinstance(key,str) else None
            if key!='renderer/charge catalog/name' and not (match and match.group(1) in ids):continue
            value=entry.get('translation');ident=entry.get('id')
            if (isinstance(value,str) and value.strip() and len(value)<=120 and not re.search(r'[{}\r\n<>]|https?://|[\x00-\x1f]',value) and isinstance(ident,str)):
                translations[value].add(ident)
        if len(translations)!=1:continue
        translation,source_ids=next(iter(translations.items()))
        candidates[rid]=(translation,source_ids)
    aliases=defaultdict(set)
    document_aliases=set()
    for rid, group in groups.items():
        for row in group:
            variants=[row['name'],*(row.get('aliases') if isinstance(row.get('aliases'),list) else [])]
            degree=_DEGREE.fullmatch(row['name'])
            if degree:
                variants.append(degree.group(1)+' '+_ORDINAL[degree.group(2).casefold()])
                variants.append(degree.group(1)+' '+_SUFFIX[degree.group(2).casefold()]+' Degree')
                document_aliases.add(row['name'].casefold())
                document_aliases.add((degree.group(1)+' '+_SUFFIX[degree.group(2).casefold()]+' Degree').casefold())
            elif len(row['name'].split())>=2 and len(row['name'])>=12:
                document_aliases.add(row['name'].casefold())
            for alias in variants:
                if not isinstance(alias,str) or not _VALID.fullmatch(alias):continue
                # Short single-word aliases and acronyms are too broad in prose.
                if len(alias.split())<2 or (len(alias)<10 and not re.search(r'\d',alias)):continue
                aliases[alias.casefold()].add(rid)
    safe={alias:next(iter(ids)) for alias,ids in aliases.items() if len(ids)==1 and next(iter(ids)) in candidates}
    # An ungraded alias cannot safely inherit a graded canonical translation.
    # Preserve ambiguity checks above, even when a conflicting name is excluded here.
    for alias,rid in list(safe.items()):
        degree=_DEGREE.fullmatch(rows[rid]['name'])
        if degree:
            ordinal=degree.group(2).casefold()
            explicit=(r'(?<![A-Za-z0-9])(?:'+ordinal+r'\s+degree|'+_SUFFIX[ordinal]
                      +r'\s+degree|'+_ORDINAL[ordinal]+r')$')
            if not re.search(explicit,alias,re.I):
                del safe[alias]
    patterns=[(re.compile(r'(?<![A-Za-z0-9])'+re.escape(alias)+r'(?![A-Za-z0-9])',re.I),rid,alias) for alias,rid in sorted(safe.items(),key=lambda x:-len(x[0]))]
    output={}
    for entry in pending:
        if not isinstance(entry,dict) or not _allowed(entry) or not isinstance(entry.get('id'),str):continue
        found={};spans=[]
        is_document=bool(_DOC_KEY.fullmatch(entry['key']))
        expanded_scope=(not is_document and (len(entry['source'])>300 or
                        (entry['key'] not in _CASE_FIELDS and not _CASE_KEY.fullmatch(entry['key']))))
        for pattern,rid,alias in patterns:
            if is_document and alias not in document_aliases:continue
            if expanded_scope and not _DEGREE.fullmatch(rows[rid]['name']):continue
            value,source_ids=candidates[rid]
            if entry['id'] in source_ids:continue
            for match in pattern.finditer(entry['source']):
                if any(match.start()<end and start<match.end() for start,end in spans):continue
                spans.append(match.span());found[match.group()]=value
        if found:output[entry['id']]=found
    return output
