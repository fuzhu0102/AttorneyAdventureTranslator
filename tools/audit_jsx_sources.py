"""Read-only heuristic JSX inventory, not proof of missing translations.

Usage: python tools/audit_jsx_sources.py <original-game-root-or-app.asar> [--examples]
Requires the project's normal Python dependencies. Does not write or call a model.
Counters are candidate expression occurrences, may overlap and include non-text
subexpressions. Dictionary samples ignore ambiguous bindings; matching a scanned
literal proves collection only, not that a runtime combination is translated.
"""
import argparse, collections, re, sys
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import game
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game',help='Original game root or app.asar (read only)')
    parser.add_argument('--examples',action='store_true',help='Print short source examples for local review')
    args=parser.parse_args()
    p=game._archive_path(args.game)
    s=game.scan(str(p)); sources={e['source'] for e in s.entries}; a=s._archive
    print('SCAN',len(s.entries),len(sources),flush=True)
    print('HEURISTIC CANDIDATES: not verified missing translations; categories overlap.')
    out=collections.defaultdict(collections.Counter); examples=collections.defaultdict(list)
    with p.open('rb') as f:
        for path in sorted(a.files):
            if not path.startswith('release/build/assets/') or not path.endswith('.js') or game._VENDOR.match(path.rsplit('/',1)[-1]):continue
            d=a.read(f,path);root=game._parse(d,path).root_node; aliases,_=game._jsx_imports(root,d)
            screen=game._CHUNK.sub('',path.rsplit('/',1)[-1]);screen='Main game' if screen=='index' else screen
            nodes=list(game._walk(root)); decl={}
            for n in nodes:
                if n.type!='variable_declarator':continue
                ident=n.child_by_field_name('name');v=n.child_by_field_name('value')
                if ident is not None and ident.type=='identifier' and v is not None:decl.setdefault(game._name(ident,d),[]).append(v)
            def exprwalk(node):
                yield node
                if node.type=='call_expression' and game._jsx_parts(node,d,aliases): return
                for child in node.named_children: yield from exprwalk(child)
            for n in nodes:
                jsx=game._jsx_parts(n,d,aliases) if n.type=='call_expression' else None
                if not jsx or jsx[1].type!='object':continue
                for pair in jsx[1].named_children:
                    if pair.type!='pair':continue
                    k=game._name(pair.child_by_field_name('key'),d); v=pair.child_by_field_name('value')
                    if k not in ('children','title','aria-label','aria-description','alt') or v is None:continue
                    parts=list(exprwalk(v)); raw=b' '.join(d[x.start_byte:x.end_byte] for x in parts if x.type in ('member_expression','subscript_expression','call_expression','identifier')); tags=[]
                    if b'.replace(/_/g' in raw:tags.append('underscore')
                    if b'.toUpperCase(' in raw or b'.toLowerCase(' in raw:tags.append('case')
                    if any(x.type=='subscript_expression' for x in parts):tags.append('lookup')
                    if v.type=='identifier' and any(x.type=='ternary_expression' for item in decl.get(game._name(v,d),[]) for x in game._walk(item)):tags.append('local_ternary')
                    if v.type=='array':tags.append('array')
                    for category in tags:
                        out[screen][category]+=1
                        if len(examples[screen,category])<6 and v.type != 'array':examples[screen,category].append(d[v.start_byte:v.end_byte][:200].decode('utf8','replace'))
                    if 'lookup' in tags:
                        for sub in parts:
                            if sub.type!='subscript_expression':continue
                            obj=sub.child_by_field_name('object')
                            if obj is None or obj.type!='identifier':continue
                            vals=decl.get(game._name(obj,d),[])
                            if len(vals)!=1 or vals[0].type!='object':continue
                            texts=[]
                            for member in vals[0].named_children:
                                if member.type=='pair':
                                    z=member.child_by_field_name('value');lit=game._literal(z,d) if z is not None else None
                                    if lit and not lit[1]:texts.append(lit[0])
                            if not texts:continue
                            out[screen]['dict_literals']+=len(texts);out[screen]['dict_seen']+=sum(t in sources for t in texts)
                            missing=[t for t in texts if t not in sources]
                            if missing and len(examples[screen,'missing'])<10 and all('var(' not in t and not t.startswith(('bg-','text-','border-','court-simulator__')) for t in missing):examples[screen,'missing'].append((game._name(obj,d),missing[:8],d[v.start_byte:v.end_byte][:160].decode('utf8','replace')))
    for screen,c in sorted(out.items(),key=lambda x:-sum(x[1][k] for k in ('underscore','case','lookup','local_ternary','array'))):
        print('\nSCREEN',screen,dict(c))
        if not args.examples:continue
        for k in ('underscore','case','lookup','local_ternary','array','missing'):
            if examples[screen,k]:print(k,repr(examples[screen,k]))


if __name__ == '__main__':
    main()
