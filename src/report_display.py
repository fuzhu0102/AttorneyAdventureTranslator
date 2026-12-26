"""Bounded source collection and display for career reports and checklists."""
from collections import defaultdict

KEY = 'renderer/career/report display'


def _first_appearance_outputs(root, data, walk, name, literal):
    """Follow only arrays returned as first-appearance findings and conditions."""
    owners = []
    for node in walk(root):
        if node.type != 'object': continue
        obj = node
        ancestor = node.parent
        while ancestor is not None and ancestor.type not in ('return_statement','arrow_function','function_declaration','function_expression'): ancestor = ancestor.parent
        if ancestor is None or ancestor.type != 'return_statement': continue
        fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value') for p in obj.named_children if p.type == 'pair'}
        if not {'bailDecision','bailAmount','releaseStatus','releaseConditions','summary','findings','plea'} <= fields.keys(): continue
        owner = node.parent
        while owner is not None and owner.type not in ('arrow_function','function_declaration','function_expression'): owner = owner.parent
        if owner is None: continue
        names = {key: name(fields[key], data) for key in ('findings','releaseConditions') if fields[key] is not None and fields[key].type == 'identifier'}
        raw = data[owner.start_byte:owner.end_byte]
        if len(names) == 2 and len(set(names.values())) == 2 and b'.flightRisk' in raw and b'.publicSafetyRisk' in raw and b'.custodyStatus' in raw:
            owners.append((owner, names))
    if len(owners) != 1: return []
    owner, names = owners[0]
    def nearest_function(node):
        node = node.parent
        while node is not None and node.type not in ('arrow_function','function_declaration','function_expression'): node = node.parent
        return node
    def variants(node):
        if node is None: return []
        if node.type == 'identifier':
            symbol=name(node,data)
            params=owner.child_by_field_name('parameters') or owner.child_by_field_name('parameter')
            if params is not None and any(n.type == 'identifier' and name(n,data)==symbol for n in walk(params)): return []
            declarations = [n for n in walk(root) if n.type=='variable_declarator' and name(n.child_by_field_name('name'),data)==symbol]
            if len(declarations)!=1: return []
            declaration=declarations[0]
            if nearest_function(declaration) is not None: return []
            node=declaration.child_by_field_name('value')
            if node is None or node.type != 'string': return []
        if node.type == 'ternary_expression':
            return variants(node.child_by_field_name('consequence')) + variants(node.child_by_field_name('alternative'))
        if node.type not in ('string','template_string'): return []
        parsed = literal(node,data)
        if not parsed: return []
        source, slots = parsed
        if node.type == 'string': return [(source,slots)]
        subs = [x for x in node.named_children if x.type == 'template_substitution']
        forms = [(source, list(slots))]
        for index, sub in reversed(list(enumerate(subs))):
            expression = next(iter(sub.named_children),None)
            if expression is None or expression.type != 'ternary_expression': continue
            parts = variants(expression)
            if len(parts)!=2 or any(tokens for _,tokens in parts): continue
            next_forms = []
            for value, active in forms:
                token = '{%d}' % index
                for text, _ in parts: next_forms.append((value.replace(token,text),[x for x in active if x!=token]))
            forms = next_forms
        result=[]
        for value,active in forms:
            for i, old in enumerate(active): value=value.replace(old,'{%d}' % i)
            result.append((value,tuple('{%d}' % i for i in range(len(active)))))
        return result
    result=[]
    reverse={v:k for k,v in names.items()}
    for node in walk(owner):
        if nearest_function(node) != owner: continue
        target = None; args = []
        if node.type == 'call_expression':
            fn=node.child_by_field_name('function'); arguments=node.child_by_field_name('arguments')
            if fn is None or fn.type!='member_expression' or name(fn.child_by_field_name('property'),data)!='push' or arguments is None: continue
            receiver=fn.child_by_field_name('object')
            if receiver is None or receiver.type!='identifier': continue
            target=reverse.get(name(receiver,data));args=arguments.named_children
        elif node.type == 'variable_declarator':
            symbol=node.child_by_field_name('name');value=node.child_by_field_name('value')
            if symbol is None or value is None or value.type!='array': continue
            target=reverse.get(name(symbol,data));args=value.named_children
        if target:
            for arg in args:
                for source,slots in variants(arg):
                    if source.strip() and len(source)<=500: result.append((target,source,slots))
    return result


def _plea_policy_outputs(root, data, walk, name, literal):
    """Collect only trigger text and active static reasons returned by plea policy."""
    import re
    owners=[]
    for node in walk(root):
        if node.type!='object': continue
        fields={name(p.child_by_field_name('key'),data):p.child_by_field_name('value') for p in node.named_children if p.type=='pair'}
        if set(fields)!={'scope','triggers'} or fields['triggers'].type!='identifier': continue
        ret=node.parent
        if ret is None or ret.type!='return_statement': continue
        owner=ret.parent
        while owner is not None and owner.type not in ('arrow_function','function_declaration','function_expression'): owner=owner.parent
        if owner is None: continue
        raw=data[owner.start_byte:owner.end_byte]
        if all(token in raw for token in (b'.noPleaCharges',b'.policyMinimums',b'.minMonths',b'.rationale')):
            owners.append((owner,name(fields['triggers'],data)))
    if len(owners)!=1: return []
    owner,target=owners[0]; out=[]
    for node in walk(owner):
        if node.type!='call_expression': continue
        fn=node.child_by_field_name('function');args=node.child_by_field_name('arguments')
        if fn is None or fn.type!='member_expression' or args is None or name(fn.child_by_field_name('property'),data)!='push': continue
        receiver=fn.child_by_field_name('object')
        if receiver is None or receiver.type!='identifier' or name(receiver,data)!=target: continue
        for arg in args.named_children:
            val=literal(arg,data)
            if val and arg.type=='template_string' and len(val[1]) in (2,3) and len(val[0])<500: out.append((val[0],val[1],'trigger'))
    factory=list(re.finditer(rb'noPleaCharges:\[\.\.\.[\w$]+\],policyMinimums:\{\.\.\.(?P<policy>[\w$]+)\}',data))
    if len(factory)!=1: return out
    symbol=factory[0].group('policy').decode('ascii')
    declarations=[n for n in walk(root) if n.type=='variable_declarator' and name(n.child_by_field_name('name'),data)==symbol]
    if len(declarations)!=1: return out
    policy=declarations[0].child_by_field_name('value')
    if policy is None or policy.type!='object': return out
    for pair in policy.named_children:
        item=pair.child_by_field_name('value') if pair.type=='pair' else None
        if item is None or item.type!='object': continue
        fields={name(p.child_by_field_name('key'),data):p.child_by_field_name('value') for p in item.named_children if p.type=='pair'}
        if set(fields)!={'minMonths','rationale'} or fields['minMonths'].type!='number' or fields['rationale'].type!='string': continue
        try: minimum=float(data[fields['minMonths'].start_byte:fields['minMonths'].end_byte])
        except ValueError: continue
        value=literal(fields['rationale'],data)
        if minimum>0 and value and not value[1] and 0<len(value[0])<=300: out.append((value[0],(), 'reason'))
    return out


def collect(screen, root, data, walk, name, literal, record, dest):
    import visible_array_messages
    visible_array_messages.collect(screen, root, data, walk, name, literal, record, dest)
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
        for source, slots, kind in _plea_policy_outputs(root, data, walk, name, literal):
            emit(source, slots, 'Career • plea policy • ' + kind)
        for kind, source, slots in _first_appearance_outputs(root, data, walk, name, literal):
            emit(source, slots, 'Career • first appearance • ' + ('court findings' if kind == 'findings' else 'release conditions'))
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
            emit('Interview with {0} booked for {1} at {2}.', ('{0}', '{1}', '{2}'))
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
            context = 'Career • first appearance notice'
            emit("{0}'s first appearance is {1}.", ('{0}', '{1}'), context)
            for source, slots in [('tomorrow at {0}', ('{0}',)), ('today at {0}', ('{0}',)),
                                  ('today', ()), ('tomorrow', ()), ('set for {0}', ('{0}',)),
                                  ('set for {0} at {1}', ('{0}', '{1}')),
                                  ('They are in holding until it is heard.', ()),
                                  ('If you do not go, the court proceeds without you.', ())]:
                emit(source, slots, context)
            emit('Set for {0}', ('{0}',), 'Career • first appearance blocked reason')
            emit('Set for {0} at {1}', ('{0}', '{1}'), 'Career • first appearance blocked reason')


def rules(translated):
    grouped=defaultdict(set)
    components = {'Interview with {0} booked for {1} at {2}.', 'with {0} booked for {1} at {2}.', 'Every witness now has an interview booked.',
                  'After the weekend, {0} is {1}, so it goes to the next court day.',
                  '{0} witness interview to book on {1}.', '{0} witness interviews to book on {1}.',
                  'Federal Student Loans: {0}/mo', "{0}'s first appearance is {1}.",
                  'tomorrow at {0}', 'today at {0}', 'today', 'tomorrow', 'set for {0}', 'set for {0} at {1}', 'Set for {0}', 'Set for {0} at {1}', 'They are in holding until it is heard.',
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
// A short "label + opaque value" rule can run before the longer report
// reaches JSX. Recover only an unambiguous prefix with the tail untouched.
function reportPrefixIndex(templates, reports) {
  const labels = new Map(), heads = [...reports.keys()].map(text => text.split('{')[0]);
  for (const [parts, output] of templates) {
    if (parts.length !== 2 || parts[1] !== '' || output.length !== 3 ||
        output[1] !== 0 || output[2] !== '' || !parts[0].endsWith(' ') ||
        !output[0].endsWith(' ') || !output[0].trim() || !parts[0].trim()) continue;
    const prior = labels.get(output[0]);
    labels.set(output[0], prior === undefined || prior === parts[0] ? parts[0] : null);
  }
  const pairs = [];
  for (const [localized, source] of labels) {
    if (!source || localized === source) continue;
    for (const head of heads) {
      if (head.startsWith(source) && head.slice(source.length).trim().length >= 2)
        pairs.push([localized + head.slice(source.length), head]);
    }
  }
  return pairs;
}
const reportPrefixes = reportPrefixIndex(localization.templates || [], reportRules);
function reportSource(value, prefixes) {
  let original;
  for (const [seen, head] of prefixes) {
    if (!value.startsWith(seen)) continue;
    const candidate = head + value.slice(seen.length);
    if (original !== undefined && original !== candidate) return value;
    original = candidate;
  }
  return original ?? value;
}
function appearanceDate(value) {
  const locale = localization.targetLocale;
  const originalValue = value;
  const weekdays = ['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
  const months = ['January','February','March','April','May','June','July','August','September','October','November','December'];
  let year, month, day, weekday;
  const abbreviated = /^(Sun|Mon|Tue|Wed|Thu|Fri|Sat), (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{1,2})$/.exec(value);
  if (abbreviated) value = weekdays.find(x => x.startsWith(abbreviated[1])) + ', ' + months.find(x => x.startsWith(abbreviated[2])) + ' ' + abbreviated[3];
  const full = /^(Sunday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday), (January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2})$/.exec(value);
  const iso = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (full) { year=2000; month=months.indexOf(full[2])+1; day=+full[3]; weekday=weekdays.indexOf(full[1]); }
  else if (iso) { year=+iso[1]; month=+iso[2]; day=+iso[3]; if(year < 100) return; }
  else return;
  const date = new Date(Date.UTC(year,month-1,day));
  if (date.getUTCFullYear()!==year || date.getUTCMonth()!==month-1 || date.getUTCDate()!==day) return;
  try {
    if (typeof locale !== 'string' || !Intl.DateTimeFormat.supportedLocalesOf([locale]).length) return originalValue;
    const options = {month:'long',day:'numeric',timeZone:'UTC',calendar:'gregory'};
    if (iso) options.year = 'numeric';
    else options.weekday = 'long';
    const format = new Intl.DateTimeFormat(locale,options);
    if (iso) return format.format(date);
    // Without a year the weekday cannot be recomputed. Keep the supplied one.
    const weekdayDate = new Date(Date.UTC(2000,0,2+weekday));
    const name = format.formatToParts(weekdayDate).find(p=>p.type==='weekday')?.value;
    if (!name) return value;
    return format.formatToParts(date).map(p=>p.type==='weekday' ? name : p.value).join('');
  } catch (_) { return originalValue; }
}
function appearanceBlocked(value, tag, props) {
  if (typeof value !== 'string' || !value.startsWith('Set for ') || props?.contentEditable ||
      ['textbox','searchbox','combobox'].includes(props?.role)) return;
  const classes = String(props?.className || '').split(/\s+/);
  const site = (tag === 'p' && (classes.includes('day-report__next-blocked') || (classes.includes('text-xs') && classes.includes('text-amber-300') && classes.includes('mt-1')))) ||
               (tag === 'button' && props?.['data-testid'] === 'planner-blocked-action');
  if (!site) return;
  const match = /^Set for (tomorrow|\d{4}-\d{2}-\d{2})(?: at (\d{1,2}:\d{2}))?$/.exec(value);
  if (!match || (match[2] && (+match[2].split(':')[0] > 23 || +match[2].split(':')[1] > 59))) return;
  const date = match[1] === 'tomorrow' ? (reportRules.get('tomorrow') ?? exact.get('tomorrow')) : appearanceDate(match[1]);
  const rule = reportRules.get(match[2] ? 'Set for {0} at {1}' : 'Set for {0}');
  if (!date || !rule) return;
  return rule.replace(/\{(\d+)\}/g, (_, i) => [date,match[2]][+i] ?? '');
}
function reportBookingTime(hour, minute, meridiem) {
  const raw = hour + ':' + minute + ' ' + meridiem;
  const h = Number(hour), m = Number(minute), locale = localization.targetLocale;
  if (!Number.isInteger(h) || h < 1 || h > 12 || !Number.isInteger(m) || m < 0 || m > 59 || !['AM','PM'].includes(meridiem)) return raw;
  try {
    if (typeof locale !== 'string' || !Intl.DateTimeFormat.supportedLocalesOf([locale]).length) return raw;
    return new Intl.DateTimeFormat(locale, {hour:'numeric',minute:'2-digit',timeZone:'UTC'}).format(new Date(Date.UTC(2000,0,1,h % 12 + (meridiem === 'PM' ? 12 : 0),m)));
  } catch (_) { return raw; }
}
function reportCaptionSpacing(value) {
  if (!/^zh(?:-|$)/i.test(localization.targetLocale || '')) return value;
  const cjk='[\\p{Script=Han}\\p{Script=Hiragana}\\p{Script=Katakana}\\p{Script=Hangul}]';
  return value.replace(new RegExp('(\\p{Script=Latin})('+cjk+')','gu'),'$1 $2')
    .replace(new RegExp('('+cjk+')(\\p{Script=Latin})','gu'),'$1 $2');
}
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
        let result = translation.trim().replace(/\{(\d+)\}/g, (_,i) => values[+i] ?? '');
        if (source === 'STATE OF {0} v. {1}') result = reportCaptionSpacing(result);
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
  value = reportSource(value, reportPrefixes);
  const fill = (key, values) => {
    const rule = reportRules.get(key);
    return rule === undefined ? undefined : rule.replace(/\{(\d+)\}/g, (_, i) => values[+i] ?? '');
  };
  if (tag === 'div') {
    const policyCharge = text => {
      const known = typeof careerDisplayProps === 'function' ? careerDisplayProps('div', {'data-aat-career-display':'charges', children:text})?.children : undefined;
      return typeof known === 'string' && known !== text ? known : (exact.get(text) ?? text);
    };
    const policy = /^Office no-plea list: "([^"\r\n]{1,160})" cannot be dropped without the sign-off of the elected Prosecuting Attorney, ([^\r\n]{1,100})\.$/.exec(value);
    if (policy) {
      const result=fill('Office no-plea list: "{0}" cannot be dropped without the sign-off of the elected Prosecuting Attorney, {1}.', [policyCharge(policy[1]), exact.get(policy[2]) ?? policy[2]]);
      if (result !== undefined) return result;
    }
    const floor=/^Policy floor: (\d{1,4})mo minimum on "([^"\r\n]{1,160})" \(([^\r\n]{1,300})\)\.$/.exec(value);
    if (floor) {
      const reason=reportRules.get(floor[3]) ?? exact.get(floor[3]);
      if (reason === undefined) return;
      const result=fill('Policy floor: {0}mo minimum on "{1}" ({2}).',[floor[1],policyCharge(floor[2]),reason]);
      if (result !== undefined) return result;
    }
  }
  if (tag === 'li') {
    const release = /^The court finds the State has not overcome the presumption of release under (CrRLJ|CrR) 3\.2\.$/.exec(value);
    if (release) {
      const translated = fill('The court finds the State has not overcome the presumption of release under {0} 3.2.', [release[1]]);
      if (translated !== undefined) return translated;
    }
  }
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
  // The scheduler emits a complete sentence. A previously localized prefix
  // may also arrive from an earlier rendering stage; only accept a known one.
  let bookingValue = value, interviewPrefix = '';
  if (bookingValue.startsWith('Interview with ')) {
    bookingValue = bookingValue.slice('Interview '.length);
    interviewPrefix = 'Interview';
  } else {
    const prefix = exact.get('Interview');
    if (typeof prefix === 'string' && prefix && bookingValue.startsWith(prefix + ' with ')) {
      bookingValue = bookingValue.slice(prefix.length + 1);
      interviewPrefix = prefix;
    }
  }
  const booked = /^(with ([^\r\n]{1,100}) booked for ((?:Sun|Mon|Tue|Wed|Thu|Fri|Sat), [A-Za-z]{3} \d{1,2}) at (?:([1-9]|1[0-2]):([0-5]\d) (AM|PM)))\.(.*)$/.exec(bookingValue);
  if (booked) {
    const time = reportBookingTime(booked[4], booked[5], booked[6]);
    const date = appearanceDate(booked[3]) ?? booked[3];
    const values = [booked[2], date, time];
    const full = interviewPrefix ? fill('Interview with {0} booked for {1} at {2}.', values) : undefined;
    const fragment = fill('with {0} booked for {1} at {2}.', values);
    const first = full !== undefined ? full : (fragment !== undefined ? (interviewPrefix ? interviewPrefix + ' ' : '') + fragment : undefined);
    if (first !== undefined) {
      let tail = booked[7];
      const holiday = /^ After the weekend, (Sunday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday) is ([^,\r\n]+), so it goes to the next court day\.(.*)$/.exec(tail);
      if (holiday) {
        const weekday = exact.get(holiday[1]) ?? exact.get(holiday[1].slice(0,3));
        const holidayName = reportRules.get(holiday[2]) ?? exact.get(holiday[2]);
        const sentence = weekday && holidayName ? fill('After the weekend, {0} is {1}, so it goes to the next court day.', [weekday, holidayName]) : undefined;
        if (sentence !== undefined) tail = ' ' + sentence + holiday[3];
      }
      // These fixed clauses come from this scheduler only. Keep unknown or
      // untranslated content intact rather than replacing arbitrary prose.
      for (const sentence of ["Officer interviews are arranged through the prosecutor's office.",
        "Arranged through the prosecutor's victim advocate.",
        "The contact is your office's, never your client's: the no-contact order bars your client from it."]) {
        const translated = reportRules.get(sentence) ?? exact.get(sentence);
        if (translated !== undefined) tail = tail.replace(sentence, () => translated);
      }
      const advocate = /Arranged through the prosecutor's victim advocate; ([^\r\n]{1,100}?) may have an advocate present \(RCW 7\.69\.030\)\./.exec(tail);
      if (advocate) {
        const translated = template(advocate[0], 1);
        if (translated !== advocate[0]) tail = tail.replace(advocate[0], () => translated);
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
  const appearance = /^([^\r\n]{1,160})'s first appearance is (today|tomorrow|set for [^\r\n]{1,100}?)(?: at (\d{1,2}:\d{2}))?\. (They are in holding until it is heard\.|If you do not go, the court proceeds without you\.)$/.exec(value);
  if (appearance) {
    if (appearance[3] && (+appearance[3].split(':')[0] > 23 || +appearance[3].split(':')[1] > 59)) return;
    const date = appearance[2], time = appearance[3];
    let when;
    if (date === 'today' || date === 'tomorrow') {
      when = time ? fill(date + ' at {0}', [time]) : (reportRules.get(date) ?? exact.get(date));
    } else {
      const day = appearanceDate(date.slice('set for '.length));
      if (day === undefined) return;
      when = time ? fill('set for {0} at {1}', [day, time]) : fill('set for {0}', [day]);
    }
    const sentence = when !== undefined ? fill("{0}'s first appearance is {1}.", [appearance[1], when]) : undefined;
    const outcome = reportRules.get(appearance[4]) ?? exact.get(appearance[4]);
    if (sentence !== undefined && outcome !== undefined) {
      const first = sentence.trimEnd(), second = outcome.trimStart();
      return first + (/[\u4e00-\u9fff。！？]$/.test(first) && /^[\u4e00-\u9fff]/.test(second) ? '' : ' ') + second;
    }
  }
  const debt = /^Federal Student Loans: (\$\d[\d,]*(?:\.\d{1,2})?)\/mo$/.exec(value);
  if (debt) return fill('Federal Student Loans: {0}/mo', [debt[1]]);
  const interviews = /^(\d+) witness (interviews|interview) to book on ([A-Z]{1,8}-\d{4}-\d+)\.$/.exec(value);
  if (interviews) return fill('{0} witness ' + interviews[2] + ' to book on {1}.', [interviews[1],interviews[3]]);
}
'''
