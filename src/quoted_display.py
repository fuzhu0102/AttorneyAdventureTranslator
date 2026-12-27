"""Reuse complete translated labels inside paired display quotation marks."""

import json
import re


def collect(screen, data, record, dest):
    """Collect only the two court-dependent voir dire strings in VersusApp."""
    if screen != 'VersusApp':
        return
    keys = {b'authorityLean', b'punitiveness', b'empathyTarget', b'analyticalStyle',
            b'socialDesirability', b'leadership', b'bias'}
    join = re.search(rb'\.map\(([\w$]+)\)\.join\(" \xc2\xb7 "\)', data)
    mapper = re.search(rb'(?<![\w$])' + re.escape(join.group(1)) + rb'(?![\w$])=([\w$]+)=>\{.{0,300}?return ([\w$]+)\[\1\]\?\?\1\}', data) if join else None
    mapping = re.search(rb'(?<![\w$])' + re.escape(mapper.group(2)) + rb'(?![\w$])=\{([^{}]{1,1000})\}', data) if mapper else None
    if mapping:
        values = re.findall(rb'([A-Za-z]+):("[^"\\]*")', mapping.group(1))
        if len(values) == len(keys) and {key for key, _ in values} == keys:
            for _, literal in values:
                text = json.loads(literal.decode('utf-8'))
                record(dest, text, 'VersusApp • juror traits',
                       'renderer/VersusApp/juror traits', (), 2, preserve_existing=True)
    rule = re.search(rb'([\w$]+)=\(([\w$]+),([\w$]+)\)=>!\2\|\|![\w$]+\(\3\)\?\2:\2\.replace\(.{0,250}?\.replace\(/\\bCrR \(\?=\\d\)/g,"CrRLJ "\)', data)
    if not rule:
        return
    pattern = rb'(?<![\w$])' + re.escape(rule.group(1)) + rb'(?![\w$])\(("(?:[^"\\]|\\.)*"),[\w$]+\.file\.court\)'
    for found in re.finditer(pattern, data):
        try:
            source = json.loads(found.group(1).decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            continue
        if not re.search(r'\bCrR 6\.(?:3|4)\b', source):
            continue
        for text in (source, re.sub(r'\bCrR (?=6\.(?:3|4)\b)', 'CrRLJ ', source)):
            record(dest, text, 'VersusApp • voir dire',
                   'renderer/VersusApp/voir dire', (), 2, preserve_existing=True)


RENDERER = r'''
function quotedDisplay(value) {
  if (typeof value !== "string" || value.length > 8192 || value.includes("\\")) return value;
  // Restrict embedded reuse to already-localized text; a standalone quotation
  // is itself a complete display value. This avoids rewriting unrelated prose.
  if (!/[\u3400-\u9fff]/.test(value) && !/^\s*["'“‘«「『]/.test(value)) return value;
  const pairs = {'"':'"', "'":"'", "“":"”", "‘":"’", "«":"»", "「":"」", "『":"』"};
  const quotes = new Set([...Object.keys(pairs), ...Object.values(pairs)]);
  let close = null, start = 0;
  const changes = [];
  for (let i = 0; i < value.length; i++) {
    const c = value[i];
    if ((c === "'" || c === "’") && /[A-Za-z]/.test(value[i-1] || "") && /[A-Za-z]/.test(value[i+1] || "")) continue;
    if (!close) {
      if (pairs[c]) { close = pairs[c]; start = i; }
      else if (quotes.has(c)) return value;
    } else if (c === close) {
      const source = value.slice(start + 1, i);
      if (/[\r\n]/.test(source)) return value;
      if (exact.has(source)) changes.push([start + 1, i, exact.get(source)]);
      close = null;
    } else if (quotes.has(c)) return value;
  }
  if (close) return value;
  for (let i = changes.length - 1; i >= 0; i--) {
    const [begin, end, translation] = changes[i];
    value = value.slice(0, begin) + translation + value.slice(end);
  }
  return value;
}
'''
