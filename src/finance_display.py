"""Describe debit-ledger labels used within the day-report finance line."""
import re

KEY = 'renderer/Main game/ledger description'
OUTER = 'Paid from checking: {0}, ${1}.'

# The writer stores source/description/amountUSD; the debit helper feeds it a
# negative amount.  Both signatures must be present before following calls.
_WRITER = re.compile(rb'(?P<name>[\w$]+)=\((?P<state>[\w$]+),(?P<kind>[\w$]+),(?P<desc>[\w$]+),(?P<amount>[\w$]+),(?P<date>[\w$]+)(?:,[\w$]+=[^)]*)?\)=>\{[^}]{0,180}\.incomeHistory,\{id:[^,]+,source:(?P=kind),description:(?P=desc),amountUSD:[^,]+,receivedDate:(?P=date)')
_DEBIT = re.compile(rb'(?P<helper>[\w$]+)=\((?P<state>[\w$]+),(?P<kind>[\w$]+),(?P<desc>[\w$]+),(?P<amount>[\w$]+),(?P<date>[\w$]+)\)=>(?P<writer>[\w$]+)\((?P=state),(?P=kind),(?P=desc),-Math\.abs\([\w$]+\((?P=amount)\)\),(?P=date)\)')


def collect(screen, root, data, walk, name, literal, scope, record, dest, domains):
    if screen != 'Main game' or b'Paid from checking:' not in data or b'.incomeHistory' not in data:
        return
    writers = {m.group('name') for m in _WRITER.finditer(data)}
    helpers = [m for m in _DEBIT.finditer(data) if m.group('writer') in writers]
    if len(helpers) != 1:
        return
    helper = helpers[0].group('helper').decode('ascii')
    nodes = list(walk(root))
    declarations = [n for n in nodes if n.type == 'variable_declarator' and name(n.child_by_field_name('name'), data) == helper and n.start_byte == helpers[0].start()]
    if len(declarations) != 1:
        return
    declaration = declarations[0]
    declaring_scope = scope(declaration)
    def shadowed(node):
        current = scope(node)
        while current is not None and current.id != declaring_scope.id:
            if current.type in ('arrow_function','function_declaration','function_expression'):
                params = current.child_by_field_name('parameters') or current.child_by_field_name('parameter')
                if params is not None and any(n.type == 'identifier' and name(n,data) == helper for n in walk(params)):
                    return True
            for item in current.named_children:
                if item.type == 'lexical_declaration':
                    for decl in item.named_children:
                        if decl.type == 'variable_declarator' and name(decl.child_by_field_name('name'),data) == helper:
                            return True
                if item.type == 'function_declaration' and name(item.child_by_field_name('name'),data) == helper:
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
        if node.type != 'call_expression': continue
        fn,args=node.child_by_field_name('function'),node.child_by_field_name('arguments')
        if fn is None or fn.type != 'identifier' or name(fn,data) != helper or args is None or len(args.named_children) < 4 or shadowed(node): continue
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


def rules(translated, labels, sources):
    names, templates = {}, {}
    for item, value in translated:
        if item.source in labels and not item.expanded:
            names.setdefault(item.source, set()).add(value)
        if item.source in sources and item.expanded:
            templates.setdefault(item.source, set()).add(value)
    outer = {value for item, value in translated if item.source == OUTER and item.expanded == ('{0}', '{1}')}
    return ({source: next(iter(values)) for source, values in names.items() if len(values) == 1},
            {source: next(iter(values)) for source, values in templates.items() if len(values) == 1},
            next(iter(outer)) if len(outer) == 1 else None)


RENDERER = r'''
const financeNames = new Map(Object.entries(localization.financeNames || {}));
const financeTemplates = Object.entries(localization.financeTemplates || {}).sort((a,b) =>
  b[0].replace(/\{\d+\}/g, '').length - a[0].replace(/\{\d+\}/g, '').length);
function financeFormat(rule, parts) {
  if (typeof rule !== 'string') return undefined;
  const tokens = rule.match(/\{\d+\}/g) || [];
  if (tokens.length !== parts.length || parts.some((_,i) => tokens.filter(t => t === `{${i}}`).length !== 1)) return undefined;
  return rule.replace(/\{(\d+)\}/g, (whole,i) => parts[+i] ?? whole);
}
function financeDisplay(value) {
  if (typeof value !== 'string') return undefined;
  const outer = /^Paid from checking: (.+), \$([\d,]+(?:\.\d{1,2})?)\.$/.exec(value);
  if (!outer) return undefined;
  const description = outer[1];
  let translated = financeNames.get(description);
  if (translated === undefined) {
    for (const [source, rule] of financeTemplates) {
      const tokens = source.match(/\{\d+\}/g) || [];
      if (tokens.length < 1 || tokens.length > 2 || tokens[0] !== '{0}' ||
          (tokens.length === 2 && tokens[1] !== '{1}')) continue;
      const fragments = source.split(/\{\d+\}/g);
      if (fragments.every(x => !x)) continue;
      const escaped = fragments.map(x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
      const pattern = '^' + escaped[0] + '(.+?)' + escaped[1] +
        (tokens.length === 2 ? '(\\d+)' + escaped[2] : '') + '$';
      const m = new RegExp(pattern).exec(description);
      if (!m) continue;
      const parts = [financeNames.get(m[1]) ?? m[1]];
      if (tokens.length === 2) parts.push(m[2]);
      translated = financeFormat(rule, parts);
      if (translated !== undefined) break;
    }
  }
  if (translated === undefined) return undefined;
  return financeFormat(localization.financeOuter, [translated, outer[2]]) ??
    ('Paid from checking: ' + translated + ', $' + outer[2] + '.');
}
'''
