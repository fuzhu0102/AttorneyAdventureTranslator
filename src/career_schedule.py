"""Bounded hearing notices assembled by the career scheduler."""
KEY = 'renderer/PracticeDashboard/hearing schedule'
TEMPLATES = ('Court at {0} — {1} for {2}.', 'Court at {0} — {1}.',
             '{0} {1} ({2})', '{0} {1}', 'Free: {0}.')

def collect(screen, data, record, dest):
    dashboard = screen == 'PracticeDashboard' and all(x in data for x in
        (b'Court at ${', b'.scheduledTime', b'.displayTitle||', b'.clientName?', b' for ${', ' — ${'.encode()))
    notice = screen == 'Main game' and all(x in data for x in
        (b'.scheduledTime||', b'.displayTitle||', b'.clientName||', b'Free: ${', b'Booked: ${'))
    sources = TEMPLATES[:2] if dashboard else TEMPLATES[2:] if notice else ()
    for source in sources:
        if source in ('{0} {1}', '{0} {1} ({2})'):
            continue
        slots = tuple('{%d}' % i for i in range(source.count('{')))
        record(dest, source, 'PracticeDashboard • hearing schedule', KEY, slots, 2, preserve_existing=True)

def rules(translated):
    return [(item.source, value) for item, value in translated if item.source in TEMPLATES and item.source not in ('{0} {1}', '{0} {1} ({2})')]

RENDERER = r'''
const hearingScheduleRules = new Map(localization.hearingScheduleRules || []);
let hearingScheduleExactFolded;
function hearingScheduleUnique(value) {
  if (!hearingScheduleExactFolded) {
    hearingScheduleExactFolded = new Map();
    for (const [source, translated] of exact) {
      const key = source.toLowerCase();
      if (!hearingScheduleExactFolded.has(key)) hearingScheduleExactFolded.set(key, new Set());
      hearingScheduleExactFolded.get(key).add(translated);
    }
  }
  const choices = hearingScheduleExactFolded.get(value.toLowerCase());
  return choices && choices.size === 1 ? [...choices][0] : undefined;
}
function hearingSchedule(value) {
  if (typeof value !== 'string') return undefined;
  const format = (key, args) => {
    const fallback = key === '{0} {1} ({2})' ? '{0} {1} ({2})' : key === '{0} {1}' ? '{0} {1}' : undefined;
    const rule = hearingScheduleRules.get(key) ?? fallback;
    return rule === undefined ? undefined : rule.replace(/\{(\d+)\}/g, (all,n) => args[+n] ?? all);
  };
  const title = raw => {
    const clean = raw.trim();
    if (!/^(?:change of plea|arraignment|initial appearance|first appearance|pretrial conference|status conference|trial readiness|sentencing|trial|motion hearing|hearing)$/i.test(clean)) return undefined;
    const direct = exact.get(clean);
    if (direct !== undefined) return direct;
    return hearingScheduleUnique(clean);
  };
  const clock24 = /^(?:[01]?\d|2[0-3]):[0-5]\d$/;
  const clock12 = /^(?:0?[1-9]|1[0-2]):[0-5]\d (?:AM|PM)$/;
  let m = /^Court at ((?:0?[1-9]|1[0-2]):[0-5]\d (?:AM|PM)) — ([^.\r\n]+)\.(.*)$/.exec(value);
  if (m && clock12.test(m[1])) {
    let details = /^(.*?) for ([^\r\n]{1,160})$/.exec(m[2]);
    const label = title(details ? details[1] : m[2]);
    if (label !== undefined) {
      const result = format(details ? 'Court at {0} — {1} for {2}.' : 'Court at {0} — {1}.', details ? [m[1],label,details[2]] : [m[1],label]);
      if (result !== undefined) return result + m[3];
    }
    return undefined;
  }
  m = /^((?:[01]?\d|2[0-3]):[0-5]\d) ([^()\r\n]+?)(?: \(([^()\r\n]{1,160})\))?(?: (Free: .+\.))?$/.exec(value);
  if (!m || !clock24.test(m[1])) return undefined;
  const label = title(m[2]);
  if (label === undefined) return undefined;
  let result = format(m[3] ? '{0} {1} ({2})' : '{0} {1}', m[3] ? [m[1],label,m[3]] : [m[1],label]);
  if (result === undefined) return undefined;
  if (m[4]) {
    const free = /^Free: ((?:(?:0?[1-9]|1[0-2]):[0-5]\d (?:AM|PM) - (?:0?[1-9]|1[0-2]):[0-5]\d (?:AM|PM))(?:; (?:0?[1-9]|1[0-2]):[0-5]\d (?:AM|PM) - (?:0?[1-9]|1[0-2]):[0-5]\d (?:AM|PM))?(?: \(\+\d{1,3} more\))?)\.$/.exec(m[4]);
    result += ' ' + (free ? (format('Free: {0}.',[free[1]]) ?? m[4]) : m[4]);
  }
  return result;
}
'''
