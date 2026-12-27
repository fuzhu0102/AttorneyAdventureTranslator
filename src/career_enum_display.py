"""Small display-only patches for proven career controls."""
import re

_ROLE = re.compile(rb'("data-testid":`witness-interview-status-\$\{(?P<obj>[\w$]+)\.id\}`,children:\[)(?P=obj)\.role\?`\$\{String\((?P=obj)\.role\)\.replace\(/_/g," "\)\}\. `:""')
_PREP_ROLE = re.compile(rb'(?P<prefix>"data-testid":`witness-card-\$\{(?P<obj>[\w$]+)\.id\}`[\s\S]{0,500}?children:\[)(?P=obj)\.role\?\?"Witness"(?P<suffix>," \xc2\xb7 ",)')
_CHAIN = re.compile(rb'(children:\["CHAIN: ",)(?P<value>[\w$]+)\?\.toUpperCase\(\)')
_ADVOCACY_RISK = re.compile(rb'(?P<prefix>variant:[\w$]+\((?P<obj>[\w$]+)\.risk\),size:"sm",className:"whitespace-nowrap",children:\["Advocacy risk: ",)(?P=obj)\.risk(?P<suffix>\])')
_INTEREST = re.compile(rb'(?P<prefix>children:\[[\s\S]{0,160}?" \| ",)(?P<obj>[\w$]+)\.publicInterest\?\?"low"(?P<suffix>," public interest"\])')


def collect_roles(screen, root, data, walk, name, literal, domains):
    """Collect role labels only from complete case witness records."""
    if screen == 'CaseWorkspaceView' and len(list(_PREP_ROLE.finditer(data))) == 1:
        domains['prep_witness_site'] = True
    roles = domains.setdefault('prep_witness_role', set())
    for node in walk(root):
        if node.type != 'object':
            continue
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                  for p in node.named_children if p.type == 'pair'}
        if not {'id', 'name', 'role'} <= fields.keys() or not ({'statements', 'deposition'} & fields.keys()):
            continue
        value = fields['role']
        if value is None or value.type != 'string':
            continue
        found = literal(value, data)
        if found and not found[1] and re.fullmatch(r"[A-Za-z][A-Za-z0-9_ ,()/.'’&-]{0,99}", found[0]):
            roles.add(found[0])


def patch(data, name):
    if re.search(r'(?:^|/)CaseWorkspaceView-[\w-]{8}\.js$', name):
        matches = list(_PREP_ROLE.finditer(data))
        if len(matches) == 1:
            m = matches[0]
            data = data[:m.start()] + m.group('prefix') + b'__aatPrepRole(' + m.group('obj') + b'.role??"Witness")' + m.group('suffix') + data[m.end():]
            data = b'import {careerPrepRole as __aatPrepRole} from "./attorney-adventure-localization.js";\n' + data
        matches = list(_ROLE.finditer(data))
        if len(matches) == 1:
            m = matches[0]
            data = data[:m.start()] + m.group(1) + b'__aatWitnessRole(' + m.group('obj') + b'.role)' + data[m.end():]
            data = b'import {careerWitnessRole as __aatWitnessRole} from "./attorney-adventure-localization.js";\n' + data
    if re.search(r'(?:^|/)ArraignmentOverlay-[\w-]{8}\.js$', name):
        risks = list(_ADVOCACY_RISK.finditer(data))
        if len(risks) == 1:
            m = risks[0]
            data = data[:m.start()] + m.group('prefix') + b'__aatAdvocacyRisk(' + m.group('obj') + b'.risk,"interest")' + m.group('suffix') + data[m.end():]
            data = b'import {careerChain as __aatAdvocacyRisk} from "./attorney-adventure-localization.js";\n' + data
    if re.search(r'(?:^|/)ExhibitArtView-[\w-]{8}\.js$', name):
        interest = list(_INTEREST.finditer(data))
        if len(interest) == 1:
            m = interest[0]
            data = data[:m.start()] + m.group('prefix') + b'__aatInterest(' + m.group('obj') + b'.publicInterest??"low","interest")' + m.group('suffix') + data[m.end():]
            data = b'import {careerChain as __aatInterest} from "./attorney-adventure-localization.js";\n' + data
        matches = list(_CHAIN.finditer(data))
        if len(matches) == 1:
            m = matches[0]
            data = data[:m.start()] + m.group(1) + b'__aatCareerChain(' + m.group('value') + b')' + data[m.end():]
            data = b'import {careerChain as __aatCareerChain} from "./attorney-adventure-localization.js";\n' + data
    return data


RENDERER = r'''
let careerExactFolded;
function careerUnique(value) {
  if (typeof value !== 'string') return undefined;
  if (!careerExactFolded) {
    careerExactFolded = new Map();
    for (const [source, translated] of exact) {
      const key = source.toLowerCase();
      if (!careerExactFolded.has(key)) careerExactFolded.set(key, new Set());
      careerExactFolded.get(key).add(translated);
    }
  }
  const matches = careerExactFolded.get(value.toLowerCase());
  return matches?.size === 1 ? [...matches][0] : undefined;
}
const careerPrepExact = new Map(localization.prepWitnessRoles || []);
const careerPrepFold = new Map();
for (const [source, value] of careerPrepExact) {
  const key=source.toLowerCase(), previous=careerPrepFold.get(key);
  careerPrepFold.set(key, previous === undefined || previous === value ? value : null);
}
function careerPrepRole(role) {
  if (typeof role !== 'string') return role;
  const direct = careerPrepExact.get(role);
  if (direct !== undefined) return direct;
  return careerPrepFold.get(role.toLowerCase()) ?? role;
}
function careerWitnessRole(role) {
  if (!role) return '';
  const label = String(role).replace(/_/g, ' ');
  const result = careerUnique(label) ?? label;
  return result + (/[\u3400-\u9fff]/.test(result) ? '。 ' : '. ');
}
function careerChain(value, mode) {
  if (mode === 'interest') {
    if (typeof value !== 'string' || !['high','medium','low'].includes(value)) return value;
    return exact.get(value.toUpperCase()) ?? value;
  }
  if (typeof value !== 'string') return value?.toUpperCase();
  const label = value.toUpperCase();
  if (!['BROKEN', 'QUESTIONABLE', 'INTACT'].includes(label)) return label;
  return exact.get(label) ?? careerUnique(label) ?? label;
}
'''
