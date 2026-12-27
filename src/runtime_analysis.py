"""Conservatively group observed display strings for translation review."""
from collections import defaultdict
import re

_TOKEN = re.compile(r'\{\d+\}')
_NUMBER = re.compile(r'(?<![\w.])(?:\d{4}-\d{2}-\d{2}|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}|\$\s*\d+(?:,\d{3})*(?:\.\d+)?|\d+(?:[,.]\d+)*(?:%|(?=d\b)|\b))', re.I)
_LEGAL = re.compile(r'(?i)\b(?:amendment|rule|rcw|crrlj|crr|count|charge|offense|guilty|not|no|denied|granted|u\.?s\.?\s+code)\b|\bER\s*\d|\bv\.|§')
_PERSON = re.compile(r'(?:(?<=Judge )|(?<=Attorney )|(?<=Defendant )|(?<=Officer ))[A-Z][a-z]+(?: [A-Z][a-z]+)+|\b[A-Z][a-z]+(?: [A-Z][a-z]+)+(?= was sentenced\b)')
_FORBIDDEN_NAMES = {'Superior Court', 'Public Defender', 'District Court', 'United States'}
_SENSITIVE = re.compile(r'(?i)(?:[\w.+-]+@[\w.-]+\.[a-z]{2,}|https?://\S+|\b(?:password|api[_ -]?key|bearer|token|secret)\b|[A-Za-z]:\\|(?:/Users/|/home/))')
_ENGLISH = re.compile(r'[A-Za-z]{2}')


def _safe(text):
    return (isinstance(text, str) and 2 <= len(text) <= 8192 and '\x00' not in text
            and not _SENSITIVE.search(text) and bool(_ENGLISH.search(text)))



def valid_slot(source):
    """Accept only self-contained, static inline-element templates."""
    if not _safe(source):
        return False
    tokens = _TOKEN.findall(source)
    if not 1 <= len(tokens) <= 4 or tokens != ['{' + str(i) + '}' for i in range(len(tokens))]:
        return False
    parts = _TOKEN.split(source)
    static = ''.join(parts)
    if re.search(r'[{}\d]|[\x00-\x1f\x7f]', static) or len(static.strip()) < 4:
        return False
    if re.search(r'\b[A-Z][a-z]+ [A-Z][a-z]+\b', static):
        return False
    return all(part for part in parts[1:-1])

def _match(pattern, text, types=()):
    pieces = _TOKEN.split(pattern)
    if len(pieces) < 2 or not any(len(p.strip()) >= 4 for p in pieces):
        return False
    if not text.startswith(pieces[0]) or not text.endswith(pieces[-1]):
        return False
    end = len(text) - len(pieces[-1])
    cursor = len(pieces[0])
    for part in pieces[1:-1]:
        position = text.find(part, cursor, end)
        if position < cursor:
            return False
        cursor = position + len(part)
    if cursor > end:
        return False
    return not types or infer_types(pattern, [text]) == list(types)


def _skip_variable(text, template, names, types=()):
    if text in names or re.fullmatch(r'(?i)(?:ER|RCW|CrR|CrRLJ)\s*\d[\d.()a-z-]*|(?:U\.?S\.?\s+Code\s*)?§\s*\d[\w.()-]*', text.strip()):
        return True
    if _NUMBER.fullmatch(text):
        return True
    if not isinstance(template, str):
        return False
    if 'name' in types and re.fullmatch(r'[A-Z][a-z]+(?: [A-Z][a-z]+)+', text):
        return True
    for prefix in ('Judge ', 'Officer ', 'Attorney ', 'Defendant '):
        if prefix + '{' in template and _PERSON.fullmatch(prefix + text, len(prefix)):
            return True
    return False


def analyze(records, entries, names=(), inline_sources=()):
    exact = {}
    inline_exact = {}
    templates = {}
    trusted_inline = set(inline_sources)
    for entry in entries:
        source = entry.get('source', '')
        if not _safe(source):
            continue
        exact.setdefault(source, entry)
        if ((entry.get('variable_types') and all(t == 'inline' for t in entry['variable_types']))
                or (source in trusted_inline and not str(entry.get('key', '')).startswith('runtime/'))):
            inline_exact.setdefault(source, entry)
        if _TOKEN.search(source):
            pieces = _TOKEN.split(source)
            pivot = max(pieces, key=len)
            if len(pivot) >= 4:
                templates.setdefault(pivot[:4], []).append((source, entry))
    safe_names = sorted({name for name in names if isinstance(name, str) and len(name) >= 3 and re.fullmatch(r'[A-Z][a-z]+(?: [A-Z][a-z]+)+', name)}, key=len, reverse=True)
    name_pattern = re.compile(r'(?<![A-Za-z])(?:' + '|'.join(map(re.escape, safe_names)) + r')(?![A-Za-z])') if safe_names else None
    buckets = defaultdict(list)
    for record in records:
        text = record.get('text')
        if not _safe(text):
            continue
        proposed = record.get('template')
        if record.get('kind') == 'slot':
            if proposed != text or not valid_slot(text):
                continue
            existing = inline_exact.get(text)
            key = (text, 'slot', existing.get('id', '') if existing else '')
            buckets[key].append(record)
            continue
        associated = exact.get(proposed, {}) if isinstance(proposed, str) else {}
        if record.get('kind') == 'variable' and _skip_variable(
                text, proposed, safe_names, associated.get('variable_types', ())):
            continue
        kind = record.get('kind', 'text')
        if kind not in ('text', 'variable', 'failed'):
            kind = 'text'
        entry = exact.get(proposed) if (kind != 'variable' and _safe(proposed) and
                    (proposed == text or _match(proposed, text, exact.get(proposed, {}).get('variable_types', ())))) else None
        if not entry:
            entry = exact.get(text)
        ambiguous = False
        if not entry and kind != 'variable':
            possibilities = []
            checked = set()
            for pivot in {text[i:i+4] for i in range(max(0, len(text) - 3))}:
                for source, candidate in templates.get(pivot, ()):
                    if source in checked:
                        continue
                    checked.add(source)
                    if _match(source, text, candidate.get("variable_types", ())):
                        possibilities.append((len(source) - sum(len(x) for x in _TOKEN.findall(source)), source, candidate))
            if possibilities:
                entry = max(possibilities, key=lambda x: x[0])[2]
                pieces = _TOKEN.split(entry['source'])
                ambiguous = (not entry.get('variable_types') and kind != 'failed'
                             and (not pieces[0].strip() or not pieces[-1].strip()))
        # This exact badge shape was verified in the game's deadline component.
        # Only reuse a known, already translated label; numbers/dates remain slots.
        deadline = re.fullmatch(r'(.+?) ([0-9]+)d \(([0-9]{4}-[0-9]{2}-[0-9]{2})\)', text) if kind == 'text' else None
        known_label = exact.get(deadline.group(1)) if deadline else None
        known_text = known_label.get('translation') if known_label else None
        known_translated = (isinstance(known_text, str) and bool(known_text.strip())
                            and known_text.strip() != str(known_label.get('source', '')).strip())
        if (not entry and known_label and (known_translated or known_label.get('translated_known'))
                and len(deadline.group(1)) >= 8 and not _LEGAL.search(deadline.group(1))):
            source = deadline.group(1) + ' {0}d ({1})'
            key = (source, 'verified:number,date', '')
        elif entry and ambiguous:
            key = (text, 'suspect', '')
        elif entry:
            source = entry['source']
            translation = entry.get('translation')
            has_translation = isinstance(translation, str) and bool(translation.strip())
            equal_translation = has_translation and translation.strip() == str(source).strip()
            if (has_translation and not equal_translation) or (kind == 'failed' and not equal_translation):
                outkind = 'failed'
            else:
                outkind = 'template' if _TOKEN.search(source) else (kind if kind != 'failed' else 'text')
            key = (source, outkind, entry.get('id', ''))
        else:
            # Numeric generalization requires corroboration below; preserve wording.
            spans = [(m.start(), m.end(), 'date' if '-' in m.group() or re.match(r'[A-Za-z]', m.group()) else 'money' if m.group().startswith('$') else 'number') for m in _NUMBER.finditer(text)]
            if name_pattern:
                spans += [(m.start(), m.end(), 'name') for m in name_pattern.finditer(text)]
            spans += [(m.start(), m.end(), 'name') for m in _PERSON.finditer(text) if m.group() not in _FORBIDDEN_NAMES]
            spans.sort(key=lambda span: (span[0], -span[1]))
            matches = []
            last_end = -1
            for span in spans:
                if span[0] >= last_end:
                    matches.append(span)
                    last_end = span[1]
            parts = []
            pos = 0
            for start, end, _ in matches:
                parts.append(text[pos:start])
                pos = end
            parts.append(text[pos:])
            # Legal identifiers, case counts and short strings are too ambiguous.
            risky = _LEGAL.search(text)
            if (matches and not _TOKEN.search(text) and len(text) >= 20 and not risky
                    and all(part for part in parts[1:-1])
                    and any(len(part.strip()) >= 8 for part in parts)
                    and len(matches) <= 8):
                source = ''.join(part + ('{' + str(i) + '}' if i < len(matches) else '') for i, part in enumerate(parts))
                key = (source, 'numeric:' + ','.join(m[2] for m in matches), '')
            else:
                fragment = bool(re.fullmatch(r'[a-z]{1,3}|[.,;:!?]+\s*[A-Za-z ]*', text.strip()))
                context = str(record.get('context') or '')
                name_context = bool(re.search(r'(?i)\b(?:judge|attorney|defendant|officer|witness|victim|person|contact|client|prosecutor|juror|speaker|name)\b', context))
                uncertain_name = ((kind == 'variable' or name_context)
                                  and bool(re.fullmatch(r'[A-Z][a-z]+(?: [A-Z][a-z]+)+', text))
                                  and text not in _FORBIDDEN_NAMES)
                key = (text, 'suspect' if fragment or uncertain_name else kind, '')
        buckets[key].append(record)
    result = []
    for (source, kind, identifier), group in buckets.items():
        unique = list(dict.fromkeys(row['text'] for row in group))
        enough = True
        if kind.startswith('numeric:'):
            parts = _TOKEN.split(source)
            pattern = re.compile('^' + '(.*?)'.join(re.escape(p) for p in parts) + '$', re.DOTALL)
            matches = [pattern.fullmatch(text) for text in unique]
            enough = (len(unique) >= 3 and all(matches)
                      and all(len({m.group(i + 1) for m in matches}) >= 2
                              for i in range(len(parts) - 1)))
        if kind.startswith('numeric:') and not enough:
            grouped = defaultdict(list)
            for row in group:
                grouped[row['text']].append(row)
            for text in unique:
                rows = grouped[text]
                result.append({'source': text, 'kind': 'suspect', 'count': sum(row.get('count', 1) for row in rows),
                               'samples': [text], 'context': next((row.get('context', '') for row in rows if row.get('context')), ''),
                               'members': [text], 'entry_id': ''})
            continue
        result.append({'source': source, 'kind': 'template' if kind.startswith(('numeric:', 'verified:')) else kind,
                       'count': sum(row.get('count', 1) for row in group), 'samples': unique[:5],
                       'context': next((row.get('context', '') for row in group if row.get('context')), ''),
                       'members': unique, 'entry_id': identifier})
    # A source observed in multiple display roles is one review item. Failed
    # matches remain separate diagnostics, and a real template keeps its type.
    merged = {}
    output = []
    priority = {'text': 0, 'variable': 1, 'suspect': 2, 'template': 3, 'slot': 4}
    for row in result:
        if row['kind'] == 'failed':
            output.append(row)
            continue
        source = row['source']
        existing = merged.get(source)
        if existing is None:
            existing = dict(row, samples=list(row['samples']), members=list(row['members']))
            merged[source] = existing
            output.append(existing)
            continue
        existing['count'] += row['count']
        if priority.get(row['kind'], 0) > priority.get(existing['kind'], 0):
            existing['kind'] = row['kind']
        for field in ('samples', 'members'):
            existing[field] = list(dict.fromkeys(existing[field] + row[field]))
        existing['samples'] = existing['samples'][:5]
        if not existing['context']:
            existing['context'] = row['context']
        if not existing['entry_id']:
            existing['entry_id'] = row['entry_id']
    return output


def infer_types(source, samples):
    """Infer strict placeholder types only when every sample agrees."""
    tokens = _TOKEN.findall(source)
    if not tokens or tokens != ['{' + str(i) + '}' for i in range(len(tokens))]:
        return []
    pieces = _TOKEN.split(source)
    if any(not part for part in pieces[1:-1]) or sum(len(p.strip()) for p in pieces) < 8:
        return []
    pattern = re.compile('^' + '(.*?)'.join(re.escape(p) for p in pieces) + '$', re.DOTALL)
    types = None
    for sample in list(samples)[:100]:
        if not _safe(sample):
            return []
        match = pattern.fullmatch(sample)
        if not match:
            return []
        found = []
        for value in match.groups():
            if re.fullmatch(r'\d{4}-\d{2}-\d{2}|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}', value, re.I):
                found.append('date')
            elif re.fullmatch(r'\$\s*\d+(?:,\d{3})*(?:\.\d+)?', value):
                found.append('money')
            elif re.fullmatch(r'\d+(?:[,.]\d+)*%?', value):
                found.append('number')
            elif re.fullmatch(r'[A-Z][a-z]+(?: [A-Z][a-z]+)+', value) and value not in _FORBIDDEN_NAMES:
                found.append('name')
            else:
                return []
        if types is not None and types != found:
            return []
        types = found
    return types or []
