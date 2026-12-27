"""Collect and render display-only enums from verified versus case structures."""
import re


_SITES = {
    'severity': re.compile(rb'variant:([\w$]+)\.severity===.{0,100}?children:(\1\.severity)'),
    'role': re.compile(rb'variant:([\w$]+)\.role===.{0,120}?children:(\1\.role)'),
    'source': re.compile(rb'children:\[([\w$]+)\.source," \xc2\xb7 probative ",(\1\.quality)\]'),
}

_STRUCTURES = {
    'severity': {'caseId', 'charges', 'severity', 'defendant', 'court', 'arraignment', 'trial'},
    'source': {'id', 'title', 'description', 'source', 'quality', 'disclosedByProsecution'},
    'role': {'id', 'name', 'role', 'statements'},
}


def collect(screen, root, data, walk, name, literal, record, dest):
    if screen != 'VersusApp':
        return
    verified = {key for key, pattern in _SITES.items() if len(list(pattern.finditer(data))) == 1}
    for node in walk(root):
        if node.type != 'object':
            continue
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                  for p in node.named_children if p.type == 'pair'}
        for key in verified:
            if not _STRUCTURES[key] <= fields.keys():
                continue
            value = fields[key]
            if value is None or value.type != 'string':
                continue
            found = literal(value, data)
            if found and not found[1] and re.fullmatch(r'[a-z][a-z_]{1,39}', found[0]):
                record(dest, found[0], f'VersusApp • {key} display',
                       f'renderer/VersusApp/visible enum/{key}', (), 2, preserve_existing=True)


def finalize(dest):
    """Reuse a unique earlier case variant; keep the old candidate and ID."""
    for pair, item in tuple(dest.items()):
        if item.key != 'renderer/VersusApp/visible enum/source':
            continue
        alternatives = {candidate.source for other, candidate in dest.items()
                        if other != pair and not candidate.expanded
                        and candidate.key != 'renderer/VersusApp/visible enum/source'
                        and candidate.source.casefold() == item.source.casefold()}
        if len(alternatives) == 1:
            del dest[pair]


def patch(data, name):
    if not re.search(r'(?:^|/)VersusApp-[\w-]{8}\.js$', name) or b'__aatVersusEnum' in data:
        return data
    matches = {key: list(pattern.finditer(data)) for key, pattern in _SITES.items()}
    if any(len(items) != 1 for items in matches.values()):
        return data
    changes = []
    for key, items in matches.items():
        match = items[0]
        if key == 'source':
            start = match.start(1)
            end = start + len(match.group(1)) + len(b'.source')
        else:
            start, end = match.span(2)
        original = data[start:end]
        changes.append((start, end, b'__aatVersusEnum("' + key.encode() + b'",' + original + b')'))
    for start, end, value in sorted(changes, reverse=True):
        data = data[:start] + value + data[end:]
    return b'import {versusEnum as __aatVersusEnum} from "./attorney-adventure-localization.js";\n' + data


RENDERER = r'''
const versusEnums = new Map(localization.versusEnums || []);
let versusEnumsExactFolded;
function versusEnumExactFolded() {
  if (!versusEnumsExactFolded) {
    versusEnumsExactFolded = new Map();
    for (const [source, translation] of exact) {
      const key = source.toLowerCase();
      if (!versusEnumsExactFolded.has(key)) versusEnumsExactFolded.set(key, new Set());
      versusEnumsExactFolded.get(key).add(translation);
    }
  }
  return versusEnumsExactFolded;
}
function versusEnum(kind, value) {
  if (!['severity','source','role'].includes(kind) || typeof value !== 'string') return value;
  const known = versusEnums.get(kind + '\0' + value) ?? exact.get(value);
  if (known !== undefined) return known;
  // Only a proven evidence-source display may reuse an unambiguous variant.
  if (kind === 'source') {
    const options = new Set(versusEnumExactFolded().get(value.toLowerCase()) || []);
    for (const [key, translation] of versusEnums) {
      if (key.startsWith('source\0') && key.slice(7).toLowerCase() === value.toLowerCase()) options.add(translation);
    }
    if (options.size === 1) return [...options][0];
  }
  return value;
}
'''
