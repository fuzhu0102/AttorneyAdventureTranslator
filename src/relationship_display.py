"""Scoped labels for the case relationship view, backed by its producer."""
from collections import defaultdict
import re

KEY = 'renderer/CaseWorkspaceView/relationship display'
KEYS = frozenset({KEY})
_LABELS = ('PROSECUTOR', 'JUDGE', 'WITNESS', 'Negotiation rapport with prosecutor',
           'Courtroom rapport with assigned judge', 'Witness on record', 'Case record',
           'Practice system', 'Strength: ', 'Source: ', 'By: ')
_MARKER = 'data-aat-relationship'
_CLASSES = ('relationship-list-item-type', 'relationship-connection-type',
            'relationship-list-item-description', 'relationship-meta-item', 'conflict-meta-item')

def _verified(data):
    return all(x in data for x in (b'className:"relationship-tracker"', b'.relationships?.prosecutorRapport',
        b'.relationships?.judgeOpinion', b'"Witness on record"', b'source:"Case record"',
        b'checkedBy:"Practice system"', b'className:"relationship-list-item-meta"'))

def collect(screen, data, record, dest):
    if screen != 'CaseWorkspaceView' or not _verified(data):
        return
    for text in _LABELS:
        record(dest, text, 'Case relationship view • role, relationship score or source', KEY, (), 2, preserve_existing=True)

def aliases(translated):
    grouped=defaultdict(set)
    for item, value in translated:
        if item.key in KEYS and item.source in _LABELS and isinstance(value,str) and value:
            grouped[item.source].add(value)
    return [[key,next(iter(values))] for key,values in grouped.items() if len(values)==1]

def patch(data, name):
    if '/CaseWorkspaceView-' not in name.replace('\\','/') or not _verified(data):
        return data
    pattern = re.compile(rb'(\.jsx(?:s)?\("(?:span|p)",\{className:"(' + b'|'.join(x.encode() for x in _CLASSES) + rb')",)')
    return pattern.sub(rb'\1"data-aat-relationship":true,',data)

RENDERER = r'''
const relationshipAliases = new Map(localization.relationshipDisplay || []);
function relationshipDisplay(tag, props) {
  if (!props || props['data-aat-relationship'] !== true || !['span','p'].includes(tag)) return;
  const cls = props.className, original = props.children;
  if (cls === 'relationship-list-item-description' || cls === 'relationship-connection-type')
    return typeof original === 'string' ? relationshipAliases.get(original) : undefined;
  if (cls === 'relationship-list-item-type' && Array.isArray(original) && original.length === 3 && original[1] === ' ') {
    const value = relationshipAliases.get(original[2]);
    return value === undefined ? undefined : [original[0],original[1],value];
  }
  if ((cls === 'relationship-meta-item' || cls === 'conflict-meta-item') && Array.isArray(original)) {
    const allowed = cls === 'relationship-meta-item' ? ['Strength: ','Source: '] : ['By: '];
    if (!allowed.includes(original[0])) return;
    const prefix = relationshipAliases.get(original[0]);
    const result = original.slice();
    if (prefix !== undefined) result[0] = prefix;
    if (original[0] === 'Source: ' || original[0] === 'By: ') {
      const value = relationshipAliases.get(original[1]);
      if (value !== undefined) result[1] = value;
    }
    if (result.some((x,i)=>x!==original[i])) return result;
  }
}
'''
