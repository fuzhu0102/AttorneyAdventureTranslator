"""Bounded source collection and display for career reports and checklists."""
from collections import defaultdict

KEY = 'renderer/career/report display'


def collect(screen, root, data, walk, name, literal, record, dest):
    def emit(source, slots=(), context='Career • report display'):
        record(dest, source, context, KEY, slots, 2, preserve_existing=True)

    if screen == 'CaseWorkspaceView':
        for node in walk(root):
            if node.type != 'pair' or name(node.child_by_field_name('key'), data) != 'checklistTemplate':
                continue
            array = node.child_by_field_name('value')
            parent = node.parent
            keys = {name(p.child_by_field_name('key'), data) for p in parent.named_children if p.type == 'pair'} if parent and parent.type == 'object' else set()
            if array is None or array.type != 'array' or not {'stepNumber','title','category','checklistTemplate'} <= keys:
                continue
            for child in array.named_children:
                value = literal(child, data)
                if value and not value[1] and value[0].strip(): emit(value[0], context='Career • checklist')
    if screen == 'ArraignmentOverlay' and b'Deadline imminent' in data and b'reprioritize immediately' in data:
        nodes = list(walk(root))
        for node in nodes:
            if node.type != 'string' or b'Deadline imminent' not in data[node.start_byte:node.end_byte]:
                continue
            branch = node.parent
            while branch is not None and branch.type == 'ternary_expression' and branch.parent is not None and branch.parent.type == 'ternary_expression':
                branch = branch.parent
            if branch is None or branch.type != 'ternary_expression':
                continue
            def leaves(item):
                if item is None: return
                if item.type == 'ternary_expression':
                    yield from leaves(item.child_by_field_name('consequence'))
                    yield from leaves(item.child_by_field_name('alternative'))
                elif item.type == 'string':
                    value = literal(item,data)
                    if value and value[0].strip(): yield value[0]
            for source in leaves(branch): emit(source)
    if screen == 'Main game' and b'Federal Student Loans' in data and b'STUDENT_LOAN' in data:
        for node in walk(root):
            if node.type != 'object': continue
            fields = {name(p.child_by_field_name('key'),data): p.child_by_field_name('value') for p in node.named_children if p.type == 'pair'}
            if {'type','creditor','minimumMonthlyPayment'} <= fields.keys() and name(fields['type'],data) == 'STUDENT_LOAN' and name(fields['creditor'],data) == 'Federal Student Loans':
                emit('Federal Student Loans')
                emit('Federal Student Loans: {0}/mo', ('{0}',))
    if screen == 'Main game':
        if b'Begin the day and the court sits without you:' in data and b'Open the case to attend first.' in data:
            emit('Open the case to attend first.')
        if 'Ambicity County Sheriff’s Office'.encode() in data and b'Ambicity Police Department' in data:
            for node in walk(root):
                if node.type != 'array': continue
                vals = [literal(child, data) for child in node.named_children if child.type == 'string']
                sources = [value[0] for value in vals if value and not value[1]]
                if 'Ambicity County Sheriff’s Office' in sources and 'Ambicity Police Department' in sources:
                    for source in sources:
                        if source and len(source) <= 100: emit(source)
        for node in walk(root):
            if node.type != 'array' or len(node.named_children) < 4:
                continue
            parent = node.parent
            if parent is None or parent.type != 'member_expression' or name(parent.child_by_field_name('property'), data) != 'join':
                continue
            call = parent.parent
            if call is None or call.type != 'call_expression': continue
            arguments = call.child_by_field_name('arguments')
            if arguments is None or len(arguments.named_children) != 1:
                continue
            separator = literal(arguments.named_children[0],data)
            if not separator or not separator[0] or any(c not in '\r\n' for c in separator[0]):
                continue
            owner = call
            while owner is not None and owner.type not in ('arrow_function','function_declaration','function_expression'):
                owner = owner.parent
            if owner is None: continue
            raw = data[owner.start_byte:owner.end_byte].lower()
            if not (b'casenumber' in raw and b'defendant' in raw and any(word in raw for word in (b'court',b'plea',b'production',b'crr',b'rcw'))):
                continue
            candidates = [literal(child,data) for child in node.named_children if child.type == 'string']
            long_lines = [value[0] for value in candidates if value and len(value[0].strip()) >= 40 and ' ' in value[0]]
            legal_header = b'Cause No.' in data[node.start_byte:node.end_byte] or b'COURT' in data[node.start_byte:node.end_byte]
            if len(long_lines) < 3 and not (long_lines and legal_header): continue
            for child in node.named_children:
                if child.type not in ('string','template_string'): continue
                value = literal(child,data)
                if value is None or not value[0].strip(): continue
                fixed = value[0]
                for slot in value[1]: fixed = fixed.replace(slot, '')
                if value[1] and len(fixed.strip()) < 12: continue
                emit(value[0], value[1], context='Career • document line')
        if b'witness interview${' in data and b' to book on ${' in data:
            emit('{0} witness interview to book on {1}.', ('{0}', '{1}'))
            emit('{0} witness interviews to book on {1}.', ('{0}', '{1}'))
        if b'Interview with ${' in data and b' booked for ${' in data:
            emit('with {0} booked for {1} at {2}.', ('{0}', '{1}', '{2}'))
            emit('Every witness now has an interview booked.')
        if b'After the weekend, ' in data and b', so it goes to the next court day.' in data:
            emit('After the weekend, {0} is {1}, so it goes to the next court day.', ('{0}', '{1}'))
            # Only recognized holiday tables associated with this scheduler.
            holidays = {'New Year\'s Day','Juneteenth','Independence Day','Veterans Day','Christmas Day',
                        'Martin Luther King Jr. Day',"Presidents' Day",'Labor Day','Thanksgiving'}
            for node in walk(root):
                if node.type != 'string': continue
                value = literal(node,data)
                if value and value[0] in holidays: emit(value[0])
        if b"'s first appearance is ${" in data and b'They are in holding until it is heard.' in data:
            emit("{0}'s first appearance is {1}.", ('{0}', '{1}'))
            emit('tomorrow at {0}', ('{0}',))
            emit('today at {0}', ('{0}',))
            emit('They are in holding until it is heard.')
            emit('If you do not go, the court proceeds without you.')


def rules(translated):
    grouped=defaultdict(set)
    components = {'with {0} booked for {1} at {2}.', 'Every witness now has an interview booked.',
                  'After the weekend, {0} is {1}, so it goes to the next court day.',
                  '{0} witness interview to book on {1}.', '{0} witness interviews to book on {1}.',
                  'Federal Student Loans: {0}/mo', "{0}'s first appearance is {1}.",
                  'tomorrow at {0}', 'today at {0}', 'They are in holding until it is heard.',
                  'If you do not go, the court proceeds without you.', 'Open the case to attend first.', 'Martin Luther King Jr. Day', 'New Year\'s Day',
                  'Juneteenth', 'Independence Day', 'Veterans Day', 'Christmas Day',
                  "Presidents' Day", 'Labor Day', 'Thanksgiving'}
    for item,value in translated:
        if item.key == KEY or item.source in components:
            grouped[item.source].add(value)
        if not item.expanded and (item.key == 'renderer/career/visible enum/investigation' or item.key == 'renderer/Main game/visible data/digital_forensics'):
            grouped['investigation\0' + item.source.lower()].add(value)
    return [(key,next(iter(values))) for key,values in grouped.items() if len(values)==1]


def document_rules(translated):
    grouped = defaultdict(set)
    for item, value in translated:
        if item.context == 'Career • document line':
            grouped[item.source].add(value)
    return [(source, next(iter(values))) for source, values in grouped.items() if len(values) == 1]


RENDERER = r'''
const reportRules = new Map(localization.reportRules || []);
function reportDisplay(value, tag, props) {
  if (typeof value !== 'string' || value.length > 12000 || !['p','span','div','li','button','pre'].includes(tag)
      || props?.contentEditable || ['textbox','searchbox','combobox'].includes(props?.role)) return;
  if (tag === 'pre' && /(?:^|\s)whitespace-pre-wrap(?:\s|$)/.test(props?.className || '')
      && props?.['data-testid'] !== 'discovery-document-content' && !Object.keys(props || {}).some(k => /^on[A-Z]/.test(k))) {
    let changed = false;
    const lines = value.split(/(\r\n|\r|\n)/).map(line => {
      if (!line || /^[\r\n]+$/.test(line)) return line;
      const trimmed = line.trim(), start = line.indexOf(trimmed);
      if (!trimmed) return line;
      const direct = exact.get(trimmed);
      if (direct !== undefined) { changed = true; return line.slice(0,start) + direct + line.slice(start + trimmed.length); }
      for (const [source, translation] of localization.reportDocumentRules || []) {
        if (!/\{\d+\}/.test(source) && source.trim() === trimmed) {
          changed = true; return line.slice(0,start) + translation.trim() + line.slice(start + trimmed.length);
        }
        const parts = source.trim().split(/\{\d+\}/);
        if (parts.length < 2 || parts.join('').trim().length < 12 || !trimmed.startsWith(parts[0]) || !trimmed.endsWith(parts.at(-1))) continue;
        let cursor = parts[0].length, limit = trimmed.length - parts.at(-1).length, values = [], valid = cursor <= limit;
        for (const part of parts.slice(1,-1)) {
          const end = trimmed.indexOf(part,cursor);
          if (end < cursor || end > limit) {valid=false;break;}
          values.push(trimmed.slice(cursor,end)); cursor=end+part.length;
        }
        if (!valid) continue;
        values.push(trimmed.slice(cursor,limit));
        if (values.some(part => !part || /[\r\n]/.test(part))) continue;
        const result = translation.trim().replace(/\{(\d+)\}/g, (_,i) => values[+i] ?? '');
        changed = true; return line.slice(0,start) + result + line.slice(start + trimmed.length);
      }
      const previous = localize(line);
      if (previous !== line) changed = true;
      return previous;
    });
    if (changed) return lines.join('');
    return;
  }
  if (tag === 'pre') return;
  const fill = (key, values) => {
    const rule = reportRules.get(key);
    return rule === undefined ? undefined : rule.replace(/\{(\d+)\}/g, (_, i) => values[+i] ?? '');
  };
  if (tag === 'button' && props?.['aria-label'] === value) {
    const clear = /^([a-z ]+) — Area clear$/.exec(value);
    const action = clear && reportRules.get('investigation\0' + clear[1]);
    if (clear && action !== undefined && exact.has('Area clear')) return action + ' — ' + exact.get('Area clear');
  }
  const note = /^(\s*)Notes:(\s*)([\s\S]+)$/.exec(value);
  if (note && typeof appearanceNotes === 'function' && exact.has('Notes:')) {
    const translated = appearanceNotes(note[3]);
    if (translated !== note[3]) return note[1] + exact.get('Notes:') + note[2] + translated;
  }
  const casePrefix = /^([A-Z]{1,8}-\d{4}-\d+)( - )(.+)$/.exec(value);
  if (casePrefix && exact.has(casePrefix[3])) return casePrefix[1] + casePrefix[2] + exact.get(casePrefix[3]);
  const startDay = /^(Begin the day and the court sits without you: (?:another deputy covers the calendar and the judge notes the State’s absence|the duty attorney stands in, the judge notes your absence, and your client loses confidence)\.) (Open the case to attend first\.)$/.exec(value);
  if (startDay && exact.has(startDay[1])) {
    const ending = reportRules.get(startDay[2]) ?? exact.get(startDay[2]);
    if (ending !== undefined) return exact.get(startDay[1]) + ' ' + ending;
  }
  const brady = /^(Brady audit clean): (No undisclosed exculpatory or impeachment material\.)$/.exec(value);
  if (brady && exact.has(brady[1]) && exact.has(brady[2])) return exact.get(brady[1]) + ': ' + exact.get(brady[2]);
  const scheduled = /^(Scheduled: |Planner: )(.+)$/.exec(value);
  if (scheduled && exact.has(scheduled[2])) {
    const prefix = exact.get(scheduled[1]);
    if (prefix !== undefined) return prefix + exact.get(scheduled[2]);
    if (scheduled[1] === 'Planner: ' && timelineRules.has('Planner: {0}')) return timelineRules.get('Planner: {0}').replace('{0}', () => exact.get(scheduled[2]));
  }
  const booked = /^(with ([^\r\n]{1,100}) booked for ((?:Sun|Mon|Tue|Wed|Thu|Fri|Sat), [A-Za-z]{3} \d{1,2}) at (?:([1-9]|1[0-2]):([0-5]\d) (AM|PM)))\.(.*)$/.exec(value);
  if (booked) {
    const time = booked[4] + ':' + booked[5] + ' ' + booked[6];
    const first = fill('with {0} booked for {1} at {2}.', [booked[2], booked[3], time]);
    if (first !== undefined) {
      let tail = booked[7];
      const holiday = /^ After the weekend, (Sunday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday) is ([^,\r\n]+), so it goes to the next court day\.(.*)$/.exec(tail);
      if (holiday) {
        const weekday = exact.get(holiday[1]) ?? exact.get(holiday[1].slice(0,3));
        const holidayName = reportRules.get(holiday[2]) ?? exact.get(holiday[2]);
        const sentence = weekday && holidayName ? fill('After the weekend, {0} is {1}, so it goes to the next court day.', [weekday, holidayName]) : undefined;
        if (sentence !== undefined) tail = ' ' + sentence + holiday[3];
      }
      const remaining = /^(.*?)(\d+ (?:witness|witnesses) still to book\.)(\s*\([A-Z]{1,8}-\d{4}-\d+\))?$/.exec(tail);
      if (remaining) {
        const translated = template(remaining[2], 1);
        if (translated !== remaining[2]) tail = remaining[1] + translated + (remaining[3] || '');
      } else {
        const done = /^(.*?)(Every witness now has an interview booked\.)(\s*\([A-Z]{1,8}-\d{4}-\d+\))?$/.exec(tail);
        const translation = reportRules.get('Every witness now has an interview booked.') ?? exact.get('Every witness now has an interview booked.');
        if (done && translation !== undefined) tail = done[1] + translation + (done[3] || '');
      }
      return first + tail;
    }
  }
  const preparation = /^(Prepare the [^—\r\n]+) — ([^\r\n]{1,160})$/.exec(value);
  if (preparation && exact.has(preparation[1])) return exact.get(preparation[1]) + ' — ' + preparation[2];
  const appearance = /^([^\r\n]{1,160})'s first appearance is (tomorrow|today) at (\d{1,2}:\d{2})\. (They are in holding until it is heard\.|If you do not go, the court proceeds without you\.)$/.exec(value);
  if (appearance) {
    const when = fill(appearance[2] + ' at {0}', [appearance[3]]);
    const sentence = when && fill("{0}'s first appearance is {1}.", [appearance[1], when]);
    const outcome = reportRules.get(appearance[4]) ?? exact.get(appearance[4]);
    if (sentence !== undefined && outcome !== undefined) return sentence + ' ' + outcome;
  }
  const debt = /^Federal Student Loans: (\$\d[\d,]*(?:\.\d{1,2})?)\/mo$/.exec(value);
  if (debt) return fill('Federal Student Loans: {0}/mo', [debt[1]]);
  const interviews = /^(\d+) witness (interviews|interview) to book on ([A-Z]{1,8}-\d{4}-\d+)\.$/.exec(value);
  if (interviews) return fill('{0} witness ' + interviews[2] + ' to book on {1}.', [interviews[1],interviews[3]]);
}
'''
