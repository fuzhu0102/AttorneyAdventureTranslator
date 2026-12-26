"""Scoped plea-offer sentences in the case workspace."""
from collections import defaultdict

KEY = 'renderer/CaseWorkspaceView/offer sentence part'
NEW_SOURCES = ('no custody', '{0}m supervision')
REUSED = ('Plead to {0} · {1} recommended', 'Offer sentence: {0}.',
          '{0} day confinement', '{0} days confinement',
          '{0} month confinement', '{0} months confinement')


def collect(screen, data, record, dest):
    if screen != 'CaseWorkspaceView' or not all(marker in data for marker in (
        b'"Plead to "', b'" recommended"', b'timeline-entry-description',
        b'Offer sentence: ${', b'm supervision', b'task-note-item')):
        return
    for source in NEW_SOURCES:
        slots = ('{0}',) if '{0}' in source else ()
        record(dest, source, 'CaseWorkspaceView • plea offer sentence component', KEY, slots, 2, preserve_existing=True)


def rules(translated):
    grouped = defaultdict(set)
    for item, value in translated:
        if item.source not in NEW_SOURCES + REUSED or not isinstance(value, str):
            continue
        slots = ('{0}', '{1}') if item.source == REUSED[0] else ('{0}',) if '{0}' in item.source else ()
        if any(value.count(slot) != 1 for slot in slots):
            continue
        grouped[item.source].add(value)
    return [(key, next(iter(values))) for key, values in grouped.items() if len(values) == 1]


RENDERER = r'''
const offerRules = new Map(localization.offerRules || []);
function offerFormat(key, values) {
  const rule = offerRules.get(key);
  if (typeof rule !== 'string') return undefined;
  return rule.replace(/\{(\d+)\}/g, (all, n) => values[+n] ?? all);
}
function offerCharge(value) {
  const translated = localize(value);
  if (translated !== value) return translated;
  return value.split(', ').map(part => localize(part)).join(', ');
}
function offerSentence(value, extraCustody) {
  if (typeof value !== 'string') return undefined;
  const m = /^(no custody|\d+(?:\.\d+)? (?:day|days|month|months))(?: custody)?(?: \/ (\d+(?:\.\d+)?)m supervision)?$/.exec(value);
  if (!m) return undefined;
  if (extraCustody && !/ custody(?: \/ |$)/.test(value)) return undefined;
  let custody;
  if (m[1] === 'no custody') custody = offerFormat('no custody', []);
  else {
    const part = /^(\d+(?:\.\d+)?) (day|days|month|months)$/.exec(m[1]);
    custody = offerFormat('{0} ' + part[2] + ' confinement', [part[1]]);
  }
  if (custody === undefined) return undefined;
  if (m[2] === undefined) return custody;
  const supervision = offerFormat('{0}m supervision', [m[2]]);
  return supervision === undefined ? undefined : custody + ' / ' + supervision;
}
function offerChildren(tag, props) {
  const children = props?.children, cls = props?.className;
  if (tag === 'div' && cls === 'text-sm text-slate-200' && Array.isArray(children)
      && children.length === 6 && children[0] === 'Plead to ' && typeof children[1] === 'string'
      && children[2] === ' · ' && typeof children[3] === 'string' && children[4] === ' recommended'
      && children[5] && typeof children[5] === 'object') {
    const sentence = offerSentence(children[3], false);
    const result = sentence === undefined ? undefined : offerFormat('Plead to {0} · {1} recommended', [offerCharge(children[1]), sentence]);
    if (result !== undefined) return [result, children[5]];
  }
  if (tag === 'p' && cls === 'timeline-entry-description' && typeof children === 'string') {
    const m = /^(?:(.{1,300}?) - )?((?:no custody|\d+(?:\.\d+)? (?:day|days|month|months)) custody(?: \/ \d+(?:\.\d+)?m supervision)?)$/.exec(children);
    if (!m) return undefined;
    const sentence = offerSentence(m[2], true);
    if (sentence !== undefined) return m[1] ? offerCharge(m[1]) + ' - ' + sentence : sentence;
  }
  if (tag === 'li' && cls === 'task-note-item' && typeof children === 'string') {
    const m = /^Offer sentence: (.+)\.$/.exec(children);
    if (!m) return undefined;
    const sentence = offerSentence(m[1], true);
    if (sentence !== undefined) return offerFormat('Offer sentence: {0}.', [sentence]);
  }
}
'''
