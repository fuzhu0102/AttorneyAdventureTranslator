"""Display-only formatting for verified career sentencing summaries."""
from collections import defaultdict

KEY = 'renderer/career/sentence display'
SOURCES = (
    '{0} day jail', '{0} days jail',
    '{0} day jail ({1} more suspended)', '{0} days jail ({1} more suspended)',
    '{0} days jail, all suspended',
    '{0} day confinement', '{0} days confinement', '{0} month confinement', '{0} months confinement',
    '{0}m community custody', '{0} months probation', '{0} hours community service',
    '${0} fine', '${0} restitution',
)
HEARING_SOURCES = ('{0}: {1} days jail, {2} suspended ({3} to serve)', 'concurrent',
                   'Conditions: {0}.', 'domestic violence intervention treatment',
                   'no contact with the victim (RCW 10.99.050)',
                   'no firearms, with notice to surrender any (RCW 9.41.040, 9.41.047)')
ENVELOPES = ('Case {0} finalized. Sentence: {1}', 'Case {0} sentenced. {1}',
             'Attended {0}. The court pronounced: {1}.')


def collect(screen, root, data, walk, name, literal, decode, record, dest):
    if screen == 'ExhibitArtView':
        required = (b'sentencing-hearing', b'.maxDays', b'.suspended', b'.served',
                    b' days jail, ', b' suspended (', b' to serve)', b'Conditions: ', b'concurrent')
        if all(marker in data for marker in required):
            for source in HEARING_SOURCES:
                slots = tuple('{%d}' % i for i in range(source.count('{')))
                record(dest, source, 'Career • misdemeanor sentencing • concurrent terms and conditions',
                       KEY, slots, 2, preserve_existing=True)
        return
    if screen != 'Main game':
        return
    # Require the full formatter structure, not just matching text in a document.
    found = False
    for node in walk(root):
        if node.type != 'arrow_function':
            continue
        body = node.child_by_field_name('body')
        if body is None: continue
        raw = data[body.start_byte:body.end_byte]
        if all(marker in raw for marker in (b'.jailDays', b'.suspendedJailDays', b'.communityCustodyMonths',
                                           b'.probationLength', b'.communityService', b'.fines', b'.restitution',
                                           b'all suspended', b'more suspended', b'.join(", ")', b'.notes')):
            found = True
            break
    if not found:
        return
    for source in SOURCES:
        slots = tuple('{%d}' % i for i in range(source.count('{')))
        record(dest, source, 'Career • sentence summary • custody, supervision, service or money',
               KEY, slots, 2, preserve_existing=True)


def rules(translated):
    grouped = defaultdict(set)
    for item, value in translated:
        if item.source in SOURCES + HEARING_SOURCES:
            grouped[item.source].add(value)
    return [(source, next(iter(values))) for source, values in grouped.items() if len(values) == 1]


def envelope_rules(translated):
    grouped = defaultdict(set)
    for item, value in translated:
        if item.source in ENVELOPES and value.count('{0}') == 1 and value.count('{1}') == 1:
            grouped[item.source].add(value)
    return [(source, next(iter(values))) for source, values in grouped.items() if len(values) == 1]


RENDERER = r'''
const sentenceRules = new Map(localization.sentenceRules || []);
const sentenceNumber = '(\\d+(?:\\.\\d+)?)';
const sentenceMoney = '(\\$(?:\\d+|\\d{1,3}(?:,\\d{3})+)(?:\\.\\d{1,2})?)';
const sentencePatterns = [
    [new RegExp('^'+sentenceNumber+' days jail, all suspended(?=, |$)'), '{0} days jail, all suspended', 0],
    [new RegExp('^'+sentenceNumber+' day jail \\('+sentenceNumber+' more suspended\\)(?=, |$)'), '{0} day jail ({1} more suspended)', 0],
    [new RegExp('^'+sentenceNumber+' days jail \\('+sentenceNumber+' more suspended\\)(?=, |$)'), '{0} days jail ({1} more suspended)', 0],
    [new RegExp('^'+sentenceNumber+' day jail(?=, |$)'), '{0} day jail', 0],
    [new RegExp('^'+sentenceNumber+' days jail(?=, |$)'), '{0} days jail', 0],
    [new RegExp('^'+sentenceNumber+' day confinement(?=, |$)'), '{0} day confinement', 0],
    [new RegExp('^'+sentenceNumber+' days confinement(?=, |$)'), '{0} days confinement', 0],
    [new RegExp('^'+sentenceNumber+' month confinement(?=, |$)'), '{0} month confinement', 0],
    [new RegExp('^'+sentenceNumber+' months confinement(?=, |$)'), '{0} months confinement', 0],
    [new RegExp('^'+sentenceNumber+'m community custody(?=, |$)'), '{0}m community custody', 1],
    [new RegExp('^'+sentenceNumber+' months probation(?=, |$)'), '{0} months probation', 2],
    [new RegExp('^'+sentenceNumber+' hours community service(?=, |$)'), '{0} hours community service', 3],
    [new RegExp('^'+sentenceMoney+' fine(?=, |$)'), '${0} fine', 4],
    [new RegExp('^'+sentenceMoney+' restitution(?=, |$)'), '${0} restitution', 5],
  ];
function sentenceDisplay(value) {
  if (typeof value !== 'string' || value.length > 8192 || /[\r\n]/.test(value)) return;
  const leading = /^\s*/.exec(value)[0], text = value.slice(leading.length);
  if (!text) return;
  if (text.includes(' days jail, ') && text.includes('. Conditions: ')) {
    const hearing = sentenceHearing(text);
    if (hearing !== undefined) return leading + hearing;
  }
  if (!/^[\d$]/.test(text)) return;
  let rest = text, output = '', lastGroup = -1, changed = false;
  while (rest) {
    const found = sentencePatterns.map(([regex,key,group]) => ({match:regex.exec(rest),key,group}))
      .find(row => row.match && row.group > lastGroup);
    if (!found) break;
    const {match,key,group} = found;
    const rule = sentenceRules.get(key);
    if (rule === undefined) break;
    const slots = match.slice(1);
    if (key.startsWith('${0}') && /(?:\$|＄|美元|美金|USD)/i.test(rule)) slots[0] = slots[0].slice(1);
    const replacement = rule.replace(/\{(\d+)\}/g, (_,i) => slots[+i] ?? '');
    output += replacement; changed = true; lastGroup = group;
    rest = rest.slice(match[0].length);
    if (!rest.startsWith(', ')) break;
    // Do not consume the separator until another known, ordered component matches.
    const remaining = rest.slice(2);
    if (!sentencePatterns.some(([regex,,nextGroup]) => nextGroup > lastGroup && regex.test(remaining))) break;
    output += ', '; rest = remaining;
  }
  if (!changed) return;
  return leading + output + rest;
}
function sentenceHearing(value) {
  const split = /^([\s\S]+?)\. Conditions: ([\s\S]+)\.$/.exec(value);
  if (!split) return;
  let heads = split[1], concurrent = false;
  if (heads.endsWith(', concurrent')) { concurrent = true; heads = heads.slice(0, -12); }
  const rows = heads.split('; ');
  if (!rows.length || rows.length > 10) return;
  const rule = sentenceRules.get('{0}: {1} days jail, {2} suspended ({3} to serve)');
  if (!rule || (concurrent && !sentenceRules.has('concurrent'))) return;
  const translated = [];
  for (const row of rows) {
    const m = /^([^\r\n]{1,160}): (\d{1,6}) days jail, (\d{1,6}) suspended \((\d{1,6}) to serve\)$/.exec(row);
    if (!m) return;
    const values = [exact.get(m[1]) ?? m[1],m[2],m[3],m[4]];
    translated.push(rule.replace(/\{(\d+)\}/g,(_,i)=>values[+i] ?? ''));
  }
  const conditionRule = sentenceRules.get('Conditions: {0}.');
  if (!conditionRule) return;
  let rest = split[2], output = '', changed = false;
  const fixed = ['domestic violence intervention treatment', 'no contact with the victim (RCW 10.99.050)',
                 'no firearms, with notice to surrender any (RCW 9.41.040, 9.41.047)'];
  while (rest) {
    const probation = /^(\d+) months probation(?=, |$)/.exec(rest);
    const key = probation ? '{0} months probation' : fixed.find(part => rest === part || rest.startsWith(part + ', '));
    if (!key) break;
    const part = sentenceRules.get(key);
    if (!part) break;
    const source = probation ? probation[0] : key;
    output += probation ? part.replace('{0}', () => probation[1]) : part;
    changed = true; rest = rest.slice(source.length);
    if (!rest.startsWith(', ')) break;
    output += ', '; rest = rest.slice(2);
  }
  if (!changed) return;
  output += rest;
  return translated.join('; ') + (concurrent ? ', ' + sentenceRules.get('concurrent') : '') + '. '
    + conditionRule.replace('{0}', () => output);
}
const sentenceEnvelopeMatchers = (localization.sentenceEnvelopeRules || []).flatMap(([source, translated]) => {
  if (typeof source !== 'string' || typeof translated !== 'string' ||
      source.split('{0}').length !== 2 || source.split('{1}').length !== 2 ||
      translated.split('{0}').length !== 2 || translated.split('{1}').length !== 2) return [];
  const escape = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const caseRule = source.startsWith('Case {0} ');
  const slot0 = caseRule ? '([A-Z]{1,8}-\\d{4}-\\d+)' : '([\\s\\S]+?)';
  const build = pattern => {
    const parts = pattern.split(/(\{[01]\})/), order = [];
    let regex = '^';
    for (const part of parts) {
      if (part === '{0}') { order.push(0); regex += slot0; }
      else if (part === '{1}') { order.push(1); regex += '([\\s\\S]+?)'; }
      else regex += escape(part);
    }
    return {translated, order, regex: new RegExp(regex + '$')};
  };
  const entries = [build(translated)];
  if (source !== translated) entries.push(build(source));
  return entries;
});
function sentenceEnvelope(value) {
  if (typeof value !== 'string' || value.length > 8192 || /[\r\n]/.test(value)) return;
  const leading = /^\s*/.exec(value)[0], text = value.slice(leading.length);
  for (const {translated, order, regex} of sentenceEnvelopeMatchers) {
    const match = regex.exec(text);
    if (!match) continue;
    const original = match[order.indexOf(1)+1], localized = sentenceDisplay(original);
    if (localized === undefined) continue;
    const marker = '__AAT_SENTENCE_SLOT__';
    const slot0 = match[order.indexOf(0)+1];
    const result = translated.replace('{0}', () => exact.get(slot0) ?? slot0).replace('{1}', () => marker);
    return leading + result.replace(marker, () => localized);
  }
}
'''
