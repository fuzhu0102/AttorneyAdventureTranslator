"""Safe glossary import and source-term matching, independent of the UI."""
import csv
from functools import lru_cache
import io
import re
from pathlib import Path

MAX_BYTES = 1024 * 1024
MAX_CHARS = 20000
MAX_ROWS = 5000
_LINE_BREAKS = '\r\n\x00\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029'

class Entries(list):
    def __init__(self):
        super().__init__()
        self.lines = []

class GlossaryError(ValueError):
    def __init__(self, code, line=None):
        self.code, self.line = code, line
        super().__init__(f"{code}" + (f" (line {line})" if line else ""))

def _pair(source, translation, line):
    source, translation = source.strip(), translation.strip()
    if not source or not translation or '=' in source or any(c in source + translation for c in _LINE_BREAKS):
        raise GlossaryError('invalid_row', line)
    return source, translation

def parse(data, extension):
    if len(data) > MAX_BYTES:
        raise GlossaryError('file_too_large')
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise GlossaryError('encoding') from None
    ext = extension.lower()
    if ext not in ('.csv', '.tsv', '.txt'):
        raise GlossaryError('format')
    records = []
    if ext == '.txt':
        for line, raw in enumerate(text.splitlines(), 1):
            if not raw.strip(): continue
            if '=' not in raw: raise GlossaryError('invalid_row', line)
            records.append((line, raw.split('=', 1)))
    else:
        reader = csv.reader(io.StringIO(text, newline=''), delimiter=',' if ext == '.csv' else '\t', strict=True)
        try:
            for row in reader:
                if not row or all(not x.strip() for x in row): continue
                records.append((reader.line_num, row))
        except csv.Error:
            raise GlossaryError('invalid_row', reader.line_num) from None
    result, seen = Entries(), {}
    for line, row in records:
        if len(row) != 2: raise GlossaryError('invalid_row', line)
        source, translation = _pair(*row, line)
        if not result and source.casefold() in {'source', 'original', '原文', '原词', '原文术语'} and translation.casefold() in {'translation', 'target', '译文', '译法', '译词'}:
            continue
        key = source.casefold()
        if key in seen:
            if seen[key] != (source, translation): raise GlossaryError('conflict', line)
            continue
        seen[key] = (source, translation)
        result.append((source, translation))
        result.lines.append(line)
        if len(result) > MAX_ROWS: raise GlossaryError('too_many_rows', line)
    if not result: raise GlossaryError('empty')
    return result

def merge(existing, pairs):
    known = {}
    for number, line in enumerate(existing.splitlines(), 1):
        if '=' not in line: continue
        a, b = line.split('=', 1)
        if not a.strip() or not b.strip(): continue
        key = a.strip().casefold()
        if key in known and known[key] != (a.strip(), b.strip()): raise GlossaryError('existing_conflict', number)
        known[key] = (a.strip(), b.strip())
    additions = []
    for number, (a, b) in enumerate(pairs, 1):
        key = a.casefold()
        if key in known:
            if known[key] != (a, b): raise GlossaryError('existing_conflict', getattr(pairs, 'lines', list(range(1, len(pairs) + 1)))[number-1])
        else:
            known[key] = (a, b)
            additions.append(f'{a} = {b}')
    result = existing + ('\n' if existing and not existing.endswith(('\n', '\r')) and additions else '') + '\n'.join(additions)
    if len(result) > MAX_CHARS: raise GlossaryError('text_too_large')
    return result

def read(path):
    path = Path(path)
    with path.open('rb') as f:
        data = f.read(MAX_BYTES + 1)
    return parse(data, path.suffix)

def match(text, pairs):
    """Return non-overlapping source matches, longest first, in source order."""
    hits = []
    for source, translation in sorted(pairs, key=lambda pair: -len(pair[0])):
        if not source: continue
        left = r'(?<!\w)' if source[0].isascii() and source[0].isalnum() else ''
        right = r'(?!\w)' if source[-1].isascii() and source[-1].isalnum() else ''
        for m in re.finditer(left + re.escape(source) + right, text, re.IGNORECASE):
            if not any(m.start() < end and start < m.end() for start,end,_,_ in hits):
                hits.append((m.start(),m.end(),source,translation))
    return sorted(hits)


@lru_cache(maxsize=8)
def _compiled_glossary(glossary):
    # An unstructured handwritten glossary must pass through byte for byte.
    if len(glossary) > MAX_CHARS:
        return None
    rules, seen = [], {}
    for line in glossary.splitlines():
        if not line.strip():
            continue
        if '=' not in line:
            return None
        source, translation = (part.strip() for part in line.split('=', 1))
        if not source or not translation or any(c in source + translation for c in '\x00\r\n'):
            return None
        key = source.casefold()
        if key in seen:
            if seen[key] != (source, translation):
                return None
            continue
        seen[key] = (source, translation)
        left = r'(?<!\w)' if source[0].isascii() and source[0].isalnum() else ''
        right = r'(?!\w)' if source[-1].isascii() and source[-1].isalnum() else ''
        rules.append((source, line, re.compile(left + re.escape(source) + right, re.I)))
    return tuple(sorted(rules, key=lambda rule: -len(rule[0])))


def filter_for_sources(glossary, sources):
    """Filter structured terms; preserve unstructured text unchanged."""
    rules = _compiled_glossary(glossary)
    if rules is None:
        return glossary
    selected = set()
    for text in sources:
        spans = []
        for source, line, pattern in rules:
            for found in pattern.finditer(text):
                if not any(found.start() < end and start < found.end() for start, end in spans):
                    spans.append(found.span())
                    selected.add(line)
    # Respect the author's order even though matching favours longer terms.
    return '\n'.join(line for line in glossary.splitlines() if line in selected)
