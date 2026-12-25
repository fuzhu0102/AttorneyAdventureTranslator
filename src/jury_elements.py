"""Reuse translated element statements in the generated jury instructions."""


def aliases(translated):
    candidates = {}
    for item, value in translated:
        if item.expanded or not item.source.startswith('That ') or not item.source.endswith('.'):
            continue
        fragment = 'that ' + item.source[5:-1]
        normalized = value.rstrip().rstrip('。.!！')
        if not normalized:
            continue
        candidates.setdefault(fragment, set()).add(normalized)
    return [(source, next(iter(values))) for source, values in candidates.items() if len(values) == 1]


RENDERER = r'''
const juryElementRules = new Map(localization.juryElementRules || []);
function juryElements(value) {
  if (typeof value !== 'string' || value.length > 8192 || !value.includes('(1) that ')) return value;
  return value.replace(/\((\d+)\) (that [^;。\n]+?)(?=; \(\d+\) |\. |\.$|。|$)/g,
    (whole, number, source) => juryElementRules.has(source)
      ? '(' + number + ') ' + juryElementRules.get(source) : whole);
}
'''
