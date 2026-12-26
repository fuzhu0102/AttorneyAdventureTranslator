"""Scoped anticipated jury vote counts in TrialView."""
import re
KEY = 'renderer/TrialView/anticipated jury vote'
SITES = re.compile(rb'children:\[(?P<obj>[\w$]+)\.expectedNotGuiltyVotes\.toFixed\(1\)," NG"\]\}\),[\s\S]{0,250}?children:\[(?P=obj)\.expectedGuiltyVotes\.toFixed\(1\)," G"\]')

def collect(screen, data, record, dest):
    if screen != 'TrialView' or len(list(SITES.finditer(data))) != 1:
        return
    for source in ('{0} NG', '{0} G'):
        record(dest, source, 'TrialView • anticipated jury vote', KEY, ('{0}',), 2, preserve_existing=True)

def patch(data, path):
    if not re.search(r'(?:^|/)TrialView-[\w-]+\.js$', path) or len(list(SITES.finditer(data))) != 1:
        return data
    match = SITES.search(data)
    original = match.group(0)
    for field, kind in ((b'expectedNotGuiltyVotes',b'NG'),(b'expectedGuiltyVotes',b'G')):
        old = match.group('obj') + b'.' + field + b'.toFixed(1)," ' + kind + b'"'
        new = b'__aatTrialVote(' + match.group('obj') + b'.' + field + b'.toFixed(1),"' + kind + b'")'
        if original.count(old) != 1:return data
        original = original.replace(old,new)
    return b'import {trialVote as __aatTrialVote} from "./attorney-adventure-localization.js";\n' + data[:match.start()] + original + data[match.end():]

RENDERER = r"""
const trialVoteRules = new Map(localization.trialVoteRules || []);
function trialVote(value, kind) {
  const source = kind === 'NG' ? '{0} NG' : kind === 'G' ? '{0} G' : null;
  const original = String(value) + (kind === 'NG' || kind === 'G' ? ' ' + kind : '');
  if (!source || !/^\d+\.\d$/.test(String(value))) return original;
  const rule = trialVoteRules.get(source);
  if (typeof rule !== 'string' || rule === source || (rule.match(/\{0\}/g) || []).length !== 1)
    return kind === 'NG' ? String(value) + localize(' NG') : original;
  return rule.replace('{0}', () => String(value));
}
"""
