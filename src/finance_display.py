"""Describe debit-ledger labels used within the day-report finance line."""
import re

KEY = 'renderer/Main game/ledger description'
OUTER = 'Paid from checking: {0}, ${1}.'
CATEGORY_KEY = 'renderer/PracticeDashboard/finance expense category'
SOURCE_KEY = 'renderer/PracticeDashboard/finance transaction source'
BILL_DUE = 'Due on day {0} of each month'
BILL_DUE_KEY = 'renderer/PracticeDashboard/unpaid recurring bill due day'

CHARGED_KEY = 'renderer/PracticeDashboard/referral cases charged'
DECLINED_KEY = 'renderer/PracticeDashboard/referral cases declined'
_CHARGED = re.compile(rb'(?P<prefix>\b[\w$]+\.jsx\("p",\{className:"text-slate-400",)(?P<label>children:"Charged"\}\),\s*[\w$]+\.jsx\("p",\{className:"text-lg font-semibold text-emerald-300",children:[\w$]+\.casesCharged\}\))')
_DECLINED = re.compile(rb'(?P<prefix>\b[\w$]+\.jsx\("p",\{className:"text-slate-400",)(?P<label>children:"Declined"\}\),\s*[\w$]+\.jsx\("p",\{className:"text-lg font-semibold text-amber-300",children:[\w$]+\.casesDeclined\}\))')
_MONTH = re.compile(rb'(?P<prefix>\b[\w$]+\.jsx\("span",\{className:"font-semibold text-slate-200",children:)(?P<value>[\w$]+\.periodLabel)(?=\}\))')


def collect_stat(screen, data, record, dest):
    if screen == 'PracticeDashboard' and len(list(_CHARGED.finditer(data))) == 1:
        record(dest, 'Charged', 'PracticeDashboard • referrals charged by the prosecution, count', CHARGED_KEY, (), 2)
    if screen == 'PracticeDashboard' and len(list(_DECLINED.finditer(data))) == 1:
        record(dest, 'Declined', 'PracticeDashboard • referrals declined for prosecution, count', DECLINED_KEY, (), 2)

# The writer stores source/description/amountUSD; the debit helper feeds it a
# negative amount.  Both signatures must be present before following calls.
_WRITER = re.compile(rb'(?P<name>[\w$]+)=\((?P<state>[\w$]+),(?P<kind>[\w$]+),(?P<desc>[\w$]+),(?P<amount>[\w$]+),(?P<date>[\w$]+)(?:,[\w$]+=[^)]*)?\)=>\{[^}]{0,180}\.incomeHistory,\{id:[^,]+,source:(?P=kind),description:(?P=desc),amountUSD:[^,]+,receivedDate:(?P=date)')
_DEBIT = re.compile(rb'(?P<helper>[\w$]+)=\((?P<state>[\w$]+),(?P<kind>[\w$]+),(?P<desc>[\w$]+),(?P<amount>[\w$]+),(?P<date>[\w$]+)\)=>(?P<writer>[\w$]+)\((?P=state),(?P=kind),(?P=desc),-Math\.abs\([\w$]+\((?P=amount)\)\),(?P=date)\)')


def collect(screen, root, data, walk, name, literal, scope, record, dest, domains, code_domains=None):
    if screen == 'PracticeDashboard':
        matches = list(re.finditer(rb'(?P<owner>[\w$]+)\.unpaidBills\.map\((?P<item>[\w$]+)=>[\s\S]{0,600}?children:\["Due ",(?P<fmt>[\w$]+)\((?P=item)\.dueDate\)\]',data))
        if len(matches) == 1:
            record(dest,BILL_DUE,'PracticeDashboard • recurring unpaid bill monthly due day',BILL_DUE_KEY,('{0}',),2,preserve_existing=True)
    if screen != 'Main game' or b'Paid from checking:' not in data or b'.incomeHistory' not in data:
        return
    writers = {m.group('name') for m in _WRITER.finditer(data)}
    helpers = [m for m in _DEBIT.finditer(data) if m.group('writer') in writers]
    if len(helpers) != 1:
        return
    helper = helpers[0].group('helper').decode('ascii')
    writer = helpers[0].group('writer').decode('ascii')
    nodes = list(walk(root))
    declarations = [n for n in nodes if n.type == 'variable_declarator' and name(n.child_by_field_name('name'), data) == helper and n.start_byte == helpers[0].start()]
    if len(declarations) != 1:
        return
    declaration = declarations[0]
    declaring_scope = scope(declaration)
    def shadowed(node, symbol=helper):
        current = scope(node)
        while current is not None and current.id != declaring_scope.id:
            if current.type in ('arrow_function','function_declaration','function_expression'):
                params = current.child_by_field_name('parameters') or current.child_by_field_name('parameter')
                if params is not None and any(n.type == 'identifier' and name(n,data) == symbol for n in walk(params)):
                    return True
            for item in current.named_children:
                if item.type == 'lexical_declaration':
                    for decl in item.named_children:
                        if decl.type == 'variable_declarator' and name(decl.child_by_field_name('name'),data) == symbol:
                            return True
                if item.type == 'function_declaration' and name(item.child_by_field_name('name'),data) == symbol:
                    return True
            current = scope(current.parent) if current.parent is not None else None
        return current is None
    labels = set()
    for node in nodes:
        if node.type == 'object':
            fields = {name(p.child_by_field_name('key'), data): p.child_by_field_name('value') for p in node.named_children if p.type == 'pair' and p.child_by_field_name('key') is not None}
            # Defaults from actual recurring expense objects only.
            if {'id','category','description','amountUSD','dueDay','recurring','autopay','essential'} <= fields.keys() and fields['description'].type == 'string':
                val = literal(fields['description'],data)
                if val and not val[1]: labels.add(val[0])
                category = literal(fields['category'],data) if fields['category'].type == 'string' else None
                if code_domains is not None and category and not category[1]:
                    code_domains.setdefault('finance_category', set()).add(category[0])
            if code_domains is not None and {'id','source','description','amountUSD','receivedDate'} <= fields.keys():
                val = literal(fields['source'],data) if fields['source'].type == 'string' else None
                if val and not val[1] and re.fullmatch(r'[A-Z]+(?:_[A-Z]+)*',val[0]):
                    code_domains.setdefault('finance_source',set()).add(val[0])
            if code_domains is not None and {'source','amountUSD','timestamp'} <= fields.keys():
                outer = node.parent.parent if node.parent is not None else None
                outer = outer.parent.parent if outer is not None and outer.parent is not None else None
                fn = outer.child_by_field_name('function') if outer is not None and outer.type == 'call_expression' else None
                if fn is not None and fn.type == 'member_expression' and name(fn.child_by_field_name('property'),data) == 'dispatch':
                    val = literal(fields['source'],data) if fields['source'].type == 'string' else None
                    if val and not val[1] and re.fullmatch(r'[A-Z]+(?:_[A-Z]+)*',val[0]):
                        code_domains.setdefault('finance_source',set()).add(val[0])
            # Only literal creditor names in complete, statically defined loan
            # records are eligible. Runtime and player-provided names stay opaque.
            if {'type', 'creditor', 'principalUSD', 'minimumMonthlyPayment', 'currentBalanceUSD'} <= fields.keys():
                kind = literal(fields['type'], data)
                creditor = literal(fields['creditor'], data) if fields['creditor'].type == 'string' else None
                if (kind and not kind[1] and re.fullmatch(r'[A-Z]+(?:_[A-Z]+)*_LOAN', kind[0])
                        and creditor and not creditor[1] and creditor[0].strip()):
                    # Match report_display's existing identity so an already
                    # translated creditor keeps its ID and saved translation.
                    record(dest, creditor[0], 'Career • report display',
                           'renderer/career/report display', (), 2, preserve_existing=True)
        if node.type != 'call_expression': continue
        fn,args=node.child_by_field_name('function'),node.child_by_field_name('arguments')
        if fn is None or fn.type != 'identifier' or args is None: continue
        if code_domains is not None and name(fn,data) in {helper,writer} and len(args.named_children) >= 4 and not shadowed(node, name(fn,data)):
            kind = literal(args.named_children[1],data)
            if kind and not kind[1] and re.fullmatch(r'[A-Z]+(?:_[A-Z]+)*',kind[0]):
                code_domains.setdefault('finance_source',set()).add(kind[0])
        if name(fn,data) != helper or len(args.named_children) < 4 or shadowed(node): continue
        category=literal(args.named_children[1],data)
        if not category or category[0] not in {'BILL_PAYMENT','PAYMENT_PLAN'}: continue
        desc=args.named_children[2]
        val=literal(desc,data)
        if val and val[1] and val[0] != '{0}: instalment{1}':
            record(dest,val[0],'Finance • ledger description',KEY,val[1],2,preserve_existing=True)
        raw=data[desc.start_byte:desc.end_byte]
        if b': instalment' in raw and b' left)' in raw and b' (final)' in raw:
            for source,tokens in (('{0}: instalment ({1} left)',('{0}','{1}')),('{0}: instalment (final)',('{0}',))):
                record(dest,source,'Finance • ledger description',KEY,tokens,2,preserve_existing=True)
    domains.update(labels)
    if code_domains is not None:
        for kind, key, context in (('finance_category', CATEGORY_KEY, 'Finance • recurring expense category'),
                                   ('finance_source', SOURCE_KEY, 'Finance • transaction source')):
            for source in sorted(code_domains.get(kind, ())):
                record(dest, source.replace('_', ' '), context, key, (), 2, preserve_existing=True)


def rules(translated, labels, sources):
    names, templates = {}, {}
    for item, value in translated:
        if not item.expanded and (item.source in labels or (item.source in sources and item.key == 'renderer/career/report display')):
            names.setdefault(item.source, set()).add(value)
        if (item.source in sources or item.source == '{0}/mo' or (item.source.endswith(': {0}/mo') and item.source[:-len(': {0}/mo')] in sources)) and item.expanded:
            templates.setdefault(item.source, set()).add(value)
    outer = {value for item, value in translated if item.source == OUTER and item.expanded == ('{0}', '{1}')}
    return ({source: next(iter(values)) for source, values in names.items() if len(values) == 1},
            {source: next(iter(values)) for source, values in templates.items() if len(values) == 1},
            next(iter(outer)) if len(outer) == 1 else None)


def code_rules(translated, domain, key):
    grouped = {}
    for item, value in translated:
        if item.key == key and item.source in {code.replace('_', ' ') for code in domain} and not item.expanded:
            grouped.setdefault(item.source, set()).add(value)
    return {code: next(iter(grouped[code.replace('_', ' ')])) for code in domain
            if len(grouped.get(code.replace('_', ' '), ())) == 1}


RENDERER = r'''
const financeNames = new Map(Object.entries(localization.financeNames || {}));
const financeTemplates = Object.entries(localization.financeTemplates || {}).sort((a,b) =>
  b[0].replace(/\{\d+\}/g, '').length - a[0].replace(/\{\d+\}/g, '').length);
const financeTemplateMatchers = financeTemplates.flatMap(([source, rule]) => {
  const tokens = source.match(/\{\d+\}/g) || [];
  if (tokens.length < 1 || tokens.length > 2 || tokens[0] !== '{0}' ||
      (tokens.length === 2 && tokens[1] !== '{1}')) return [];
  const fragments = source.split(/\{\d+\}/g);
  if (fragments.every(x => !x)) return [];
  const escaped = fragments.map(x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const pattern = '^' + escaped[0] + '(.+?)' + escaped[1] +
    (tokens.length === 2 ? '(\\d+)' + escaped[2] : '') + '$';
  return [{regex: new RegExp(pattern), tokens, rule}];
});
function financeFormat(rule, parts) {
  if (typeof rule !== 'string') return undefined;
  const tokens = rule.match(/\{\d+\}/g) || [];
  if (tokens.length !== parts.length || parts.some((_,i) => tokens.filter(t => t === `{${i}}`).length !== 1)) return undefined;
  return rule.replace(/\{(\d+)\}/g, (whole,i) => parts[+i] ?? whole);
}
function financeDescription(description) {
  if (typeof description !== 'string') return undefined;
  let translated = financeNames.get(description);
  if (translated === undefined) {
    for (const {regex, tokens, rule} of financeTemplateMatchers) {
      const m = regex.exec(description);
      if (!m) continue;
      const parts = [financeNames.get(m[1]) ?? m[1]];
      if (tokens.length === 2) parts.push(m[2]);
      translated = financeFormat(rule, parts);
      if (translated !== undefined) break;
    }
  }
  return translated;
}
function financeMonth(value) {
  if (typeof value !== 'string' || !/^zh(?:-|$)/i.test(localization.targetLocale || '')) return value;
  const m = /^(January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})$/.exec(value);
  if (!m || +m[2] < 100) return value;
  const months=['January','February','March','April','May','June','July','August','September','October','November','December'];
  try { return new Intl.DateTimeFormat(localization.targetLocale, {year:'numeric',month:'long',timeZone:'UTC',calendar:'gregory'}).format(new Date(Date.UTC(+m[2],months.indexOf(m[1]),1))); }
  catch (_) { return value; }
}
function financeField(value, kind) {
  if (kind === 'expenseMeta') {
    if (!value || typeof value !== 'object') return value;
    const present = x => x !== undefined && x !== null && x !== '';
    const frequency = value.frequency, category = financeField(value.category, 'category');
    return present(frequency) && present(category) ? [frequency, ' - ', category] :
      present(frequency) ? frequency : present(category) ? category : '';
  }
  if (kind === 'expense') {
    if (!value || typeof value !== 'object') return value;
    if (value.name != null && value.name !== '') return financeField(value.name, 'description');
    return typeof value.description === 'string' ? (financeNames.get(value.description) ?? value.description) : value.name;
  }
  if (kind === 'billDue') {
    if (!value || typeof value !== 'object') return null;
    if (value.dueDate != null && value.dueDate !== '' && typeof arguments[2] === 'string' && arguments[2].trim()) return ['Due ', arguments[2]];
    if (value.recurring === true && Number.isInteger(value.dueDay) && value.dueDay >= 1 && value.dueDay <= 31)
      return localize('Due on day ' + value.dueDay + ' of each month');
    return null;
  }
  if (typeof value !== 'string') return value;
  if (kind === 'statementDate') return /^zh(?:-|$)/i.test(localization.targetLocale || '') && typeof __aatDate === 'function' ? __aatDate(value) : value;
  if (kind === 'monthly') return financeFormat(localization.financeTemplates?.['{0}/mo'], [value]) ?? (value + '/mo');
  if (kind === 'debt') {
    const m = /^(.*): (.+)\/mo$/.exec(value);
    if (!m) return value;
    const specific = financeFormat(localization.financeTemplates?.[m[1] + ': {0}/mo'], [m[2]]);
    if (specific !== undefined) return specific;
    return (financeNames.get(m[1]) ?? m[1]) + ': ' + financeField(m[2], 'monthly');
  }
  if (kind === 'description') return financeDescription(value) ?? value;
  const codes = kind === 'category' ? localization.financeCategories : kind === 'source' ? localization.financeSources : null;
  return codes && Object.prototype.hasOwnProperty.call(codes, value) ? codes[value] : value;
}
function financeDisplay(value) {
  if (typeof value !== 'string') return undefined;
  const outer = /^Paid from checking: (.+), \$([\d,]+(?:\.\d{1,2})?)\.$/.exec(value);
  if (!outer) return undefined;
  const translated = financeDescription(outer[1]);
  if (translated === undefined) return undefined;
  return financeFormat(localization.financeOuter, [translated, outer[2]]) ??
    ('Paid from checking: ' + translated + ', $' + outer[2] + '.');
}
'''


def patch(data, path):
    """Patch only the three verified finance list display expressions."""
    if not re.search(r'(?:^|/)PracticeDashboard-[\w-]+\.js$', path): return data
    changed = []
    specs = [
        (rb'(?P<list>[\w$]+)=[\w$]+\([\w$]+=>[\w$]+\.financial\.incomeHistory\)',
         rb'(?P<list>[\w$]+)\.slice\(\)\.reverse\(\)\.slice\(0,30\)\.map\((?P<item>[\w$]+)=>',
         (('description', 'description'), ('source', 'source'))),
        (rb'(?P<list>[\w$]+)=[\w$]+\([\w$]+=>[\w$]+\.financial\.monthlyExpenses\)',
         rb'(?P<list>[\w$]+)\.map\((?P<item>[\w$]+)=>',
         (('name', 'description'), ('category', 'category'))),
        (rb'(?P<list>[\w$]+)\.unpaidBills\.map\((?P<item>[\w$]+)=>', None,
         (('name', 'description'),)),
    ]
    for anchor, mapper, fields in specs:
        anchors = list(re.finditer(anchor, data))
        if len(anchors) != 1: continue
        a = anchors[0]
        if mapper:
            matches = [m for m in re.finditer(mapper, data[a.end():a.end()+3500]) if m.group('list') == a.group('list')]
            if len(matches) != 1: continue
            item = matches[0].group('item'); start = a.end()+matches[0].end()
        else:
            item = a.group('item'); start = a.end()
        region = data[start:start+1000]
        hits = []
        for field, kind in fields:
            expression = item+b'.'+field.encode()
            expense_meta = field == 'category' and mapper and b'monthlyExpenses' in anchor
            if expense_meta:
                pattern = rb'children:\[' + re.escape(item) + rb'\.frequency," - ",' + re.escape(expression) + rb'\](?=[,}])'
            else:
                pattern = (rb'children:'+re.escape(expression)+rb'(?=[,}])' if field in ('name','description')
                           else rb'(?<![\w$.])'+re.escape(expression)+rb'(?=\])')
            matches = list(re.finditer(pattern, region))
            if len(matches) != 1: hits=[]; break
            pos = start+matches[0].start() + (len(b'children:') if field in ('name','description') or expense_meta else 0)
            if expense_meta:
                end = start+matches[0].end()
                replacement = b'__aatFinanceField('+item+b',"expenseMeta")'
            else:
                end = pos+len(expression)
                replacement = (b'__aatFinanceField('+item+b',"expense")' if field == 'name' and (b'monthlyExpenses' in anchor or b'unpaidBills' in anchor) else b'__aatFinanceField('+expression+b',"'+kind.encode()+b'")')
            hits.append((pos,end,replacement))
        changed.extend(hits)
    bills = list(re.finditer(rb'(?P<owner>[\w$]+)\.unpaidBills\.map\((?P<item>[\w$]+)=>[\s\S]{0,600}?children:(?P<due>\["Due ",(?P<fmt>[\w$]+)\((?P=item)\.dueDate\)\])', data))
    if len(bills) == 1:
        m = bills[0]; item = m.group('item'); fmt = m.group('fmt')
        changed.append((m.start('due'),m.end('due'),b'__aatFinanceField('+item+b',"billDue",'+fmt+b'('+item+b'.dueDate))'))
    debt = list(re.finditer(rb'title:(?P<value>(?P<owner>[\w$]+)\.debts\.map\((?P<item>[\w$]+)=>`\$\{(?P=item)\.creditor\}: \$\{[\w$]+\((?P=item)\.minimumMonthlyPayment\)\}/mo`\)\.join\("; "\))(?=,children:)', data))
    if len(debt) == 1:
        m = debt[0]; changed.append((m.start('value'),m.end('value'),m.group('value').replace(b'=>`', b'=>__aatFinanceField(`', 1).replace(b'`)', b'`,"debt") )', 1)))
    debt_month = list(re.finditer(rb'className:"text-current text-xs font-semibold",children:\[(?P<amount>[\w$]+\([\w$]+\.minimumMonthlyPayment\?\?0\)),"/mo"\](?=\}\))', data))
    if len(debt_month) == 1 and b'.debts.map(' in data:
        m = debt_month[0]; start = m.start('amount'); end = m.end('amount') + len(b',"/mo"')
        changed.append((start - 1,end + 1,b'__aatFinanceField('+m.group('amount')+b',"monthly")'))
    statement = list(re.finditer(rb'(?P<fn>[\w$]+)=\(\{statement:(?P<item>[\w$]+),expanded:[\w$]+,onToggle:[\w$]+\}\)=>\{const [^;]{0,350}?(?P<value>[\w$]+\((?P=item)\.timestamp,\{month:"short",day:"numeric",year:"numeric"\}\))(?=;)', data))
    statement = [m for m in statement if b'Unpaid when this statement was taken' in data[m.end():m.end()+6000] and b'Balances as of ' in data[m.end():m.end()+6000]]
    if len(statement) == 1:
        m = statement[0]; changed.append((m.start('value'),m.end('value'),b'__aatFinanceField('+m.group('value')+b',"statementDate")'))
    month = list(_MONTH.finditer(data))
    if len(month) == 1 and b'.financial.monthlyStatements' in data and b'Monthly Statements' in data:
        m = month[0]; changed.append((m.start('value'),m.end('value'),b'__aatFinanceMonth('+m.group('value')+b')'))
    charged = list(_CHARGED.finditer(data))
    if len(charged) == 1:
        m = charged[0]; changed.append((m.end('prefix'),m.end('prefix'),b'"data-aat-cases-charged":true,'))
    declined = list(_DECLINED.finditer(data))
    if len(declined) == 1:
        m = declined[0]; changed.append((m.end('prefix'),m.end('prefix'),b'"data-aat-cases-declined":true,'))
    if not changed:return data
    for start,end,replacement in sorted(changed, reverse=True):data=data[:start]+replacement+data[end:]
    return b'import {financeField as __aatFinanceField, financeMonth as __aatFinanceMonth} from "./attorney-adventure-localization.js";\n'+data
