"""Small display-only patches for proven career controls."""
import re

_ROLE = re.compile(rb'("data-testid":`witness-interview-status-\$\{(?P<obj>[\w$]+)\.id\}`,children:\[)(?P=obj)\.role\?`\$\{String\((?P=obj)\.role\)\.replace\(/_/g," "\)\}\. `:""')
_CHAIN = re.compile(rb'(children:\["CHAIN: ",)(?P<value>[\w$]+)\?\.toUpperCase\(\)')


def patch(data, name):
    if re.search(r'(?:^|/)CaseWorkspaceView-[\w-]{8}\.js$', name):
        matches = list(_ROLE.finditer(data))
        if len(matches) == 1:
            m = matches[0]
            data = data[:m.start()] + m.group(1) + b'__aatWitnessRole(' + m.group('obj') + b'.role)' + data[m.end():]
            data = b'import {careerWitnessRole as __aatWitnessRole} from "./attorney-adventure-localization.js";\n' + data
    if re.search(r'(?:^|/)ExhibitArtView-[\w-]{8}\.js$', name):
        matches = list(_CHAIN.finditer(data))
        if len(matches) == 1:
            m = matches[0]
            data = data[:m.start()] + m.group(1) + b'__aatCareerChain(' + m.group('value') + b')' + data[m.end():]
            data = b'import {careerChain as __aatCareerChain} from "./attorney-adventure-localization.js";\n' + data
    return data


RENDERER = r'''
function careerUnique(value) {
  const matches = new Set();
  for (const [source, translated] of exact) {
    if (source.toLowerCase() === value.toLowerCase()) matches.add(translated);
  }
  return matches.size === 1 ? [...matches][0] : undefined;
}
function careerWitnessRole(role) {
  if (!role) return '';
  const label = String(role).replace(/_/g, ' ');
  const result = careerUnique(label) ?? label;
  return result + (/[\u3400-\u9fff]/.test(result) ? '。 ' : '. ');
}
function careerChain(value) {
  if (typeof value !== 'string') return value?.toUpperCase();
  const label = value.toUpperCase();
  if (!['BROKEN', 'QUESTIONABLE', 'INTACT'].includes(label)) return label;
  return exact.get(label) ?? careerUnique(label) ?? label;
}
'''
