"""Conservative bilingual search augmentation for known renderer search sites."""
from __future__ import annotations

import json
import re

from tree_sitter import Language, Parser
import tree_sitter_javascript


def patch(data: bytes, name: str, facade_name: str) -> bytes:
    """Augment known searches without changing input state, identifiers or stored data.

    A complete, unique search expression must be present. Unknown versions and
    ambiguous anchors are left unchanged. The transformed script must parse.
    """
    base = name.rsplit("/", 1)[-1]
    if not re.fullmatch(r"(?:CaseWorkspaceView|PracticeDashboard|index)-[\w-]+\.js", base):
        return data
    parser = Parser(Language(tree_sitter_javascript.language()))
    tree = parser.parse(data)
    if tree.root_node.has_error:
        return data
    alias = "__attorneySearchLocalize"
    identifiers = set(re.findall(rb"[A-Za-z_$][\w$]*", data))
    while alias.encode() in identifiers:
        alias += "_"
    local = alias.encode()
    cases = []
    if base.startswith("CaseWorkspaceView-"):
        cases.append((b'S.title.toLowerCase().includes(a.toLowerCase())||S.description.toLowerCase().includes(a.toLowerCase())',
                      b'S.title.toLowerCase().includes(a.toLowerCase())||S.description.toLowerCase().includes(a.toLowerCase())||' + local + b'(S.title).toLowerCase().includes(a.toLowerCase())||' + local + b'(S.description).toLowerCase().includes(a.toLowerCase())',
                      b'evidence-catalog-search'))
    elif base.startswith("PracticeDashboard-"):
        cases.append((b'g.name.toLowerCase().includes(i)||g.title.toLowerCase().includes(i)',
                      b'g.name.toLowerCase().includes(i)||g.title.toLowerCase().includes(i)||' + local + b'(g.name).toLowerCase().includes(i)||' + local + b'(g.title).toLowerCase().includes(i)',
                      b'contacts-search'))
    else:
        cases.append((b'u===o?0:u.startsWith(o)?1:u.includes(o)?2:d.definition.toLowerCase().includes(o)?3:4',
                      b'u===o?0:u.startsWith(o)?1:u.includes(o)?2:d.definition.toLowerCase().includes(o)?3:' + local + b'(d.term).toLowerCase()===o?0:' + local + b'(d.term).toLowerCase().startsWith(o)?1:' + local + b'(d.term).toLowerCase().includes(o)?2:' + local + b'(d.definition).toLowerCase().includes(o)?3:4',
                      b'Search legal terms...'))
        cases.append((b'`${e.citation} ${e.title} ${e.washington} ${e.general??""} ${e.inGame??""}`.toLowerCase()',
                      b'`${e.citation} ${e.title} ${e.washington} ${e.general??""} ${e.inGame??""} ${' + local + b'(e.citation)} ${' + local + b'(e.title)} ${' + local + b'(e.washington)} ${' + local + b'(e.general??"")} ${' + local + b'(e.inGame??"")}`.toLowerCase()',
                      b'Search rules, citations, cases'))
    result = data
    changed = False
    for original, replacement, anchor in cases:
        if data.count(anchor) == 1 and data.count(original) == 1:
            result = result.replace(original, replacement, 1)
            changed = True
    if not changed:
        return data
    result = b'import {searchLocalize as ' + local + b'} from ' + json.dumps('./' + facade_name).encode('ascii') + b';\n' + result
    return data if parser.parse(result).root_node.has_error else result
