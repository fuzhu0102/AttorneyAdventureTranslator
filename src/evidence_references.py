"""Link legal wording to uniquely translated, verified in-game labels."""
import re

_SOURCES = {
    'impeach': {('renderer/CaseWorkspaceView/game data/label', 'Impeachment (Giglio)')},
    'exculpatory': {('renderer/CaseWorkspaceView/game data/label', 'Exculpatory (Brady)')},
    'inculpatory': {('renderer/CaseWorkspaceView/game data/label', 'Inculpatory')},
    'arraign': {('renderer/ArraignmentOverlay/component/label', 'Arraignment'),
                ('renderer/MasterDocumentViewer/docket hearing type', 'Arraignment'),
                ('renderer/CaseWorkspaceView/visible label', 'Arraignment')},
    'leading': {('renderer/TrialView/span/children', 'Leading')},
    'argumentative': {('renderer/VersusApp/game data/label', 'Argumentative')},
    'hearsay': {('renderer/ExhibitArtView/game data/heading', 'Hearsay')},
}
_PATTERNS = {
    'impeach': re.compile(r'(?<![\w])impeach(?:ment|able|ed|ing|es)?(?![\w])', re.I),
    'exculpatory': re.compile(r'(?<![\w])exculpatory(?![\w])', re.I),
    'inculpatory': re.compile(r'(?<![\w])inculpatory(?![\w])', re.I),
    'arraign': re.compile(r'(?<![\w])arraign(?:ment(?:s)?|ed|ing|s)?(?![\w])', re.I),
    'leading': re.compile(r'(?<![\w])leading(?=\s+questions?\b)', re.I),
    'argumentative': re.compile(r'(?<![\w])argumentative(?![\w])', re.I),
    'hearsay': re.compile(r'(?<![\w])hearsay(?![\w])', re.I),
}
_POLITICAL = re.compile(r'\b(?:president|presidential|congress|senat(?:e|or)|governor|mayor|politic(?:al|ian)|officeholder|remove[ds]? from office)\b',re.I)
_QUESTION = re.compile(r'\b(?:objection|object(?:ed|ion|ions)?|question(?:s|ing|ed)?|witness|counsel|exam(?:ination|iner)?)\b',re.I)
_BAD = re.compile(r'[\r\n\x00-\x1f{}<>]')
_PAREN = re.compile(r'\s*[（(]\s*(?:Giglio|Brady)\s*[）)]\s*$', re.I)


def political_context(source):
    return bool(_POLITICAL.search(source) or re.search(r'\bremoval from office\b', source, re.I))


def reviewed_together(term, batch):
    """A reference must not be an answer being reviewed in this same request."""
    fields = {(row.get('key'), row.get('source')) for row in batch}
    return any(fields & allowed and (term.lower() == name or _PATTERNS[name].fullmatch(term))
               for name, allowed in _SOURCES.items())


def build(entries, pending, *, review=False):
    """Return {pending_id: {matched source spelling: existing label}}."""
    # A review queue can contain the whole project. The engine excludes just
    # the live request there. Forced retranslation omits all pending labels.
    excluded = set() if review else {e.get('id') for e in pending}
    candidates = {name:set() for name in _SOURCES}
    for entry in entries or ():
        if entry.get('id') in excluded:
            continue
        source, key, text = entry.get('source'), entry.get('key'), entry.get('translation')
        if not isinstance(text,str) or not text.strip() or text.strip().casefold() == str(source).strip().casefold() or len(text.strip()) > 45 or _BAD.search(text):
            continue
        for name, allowed in _SOURCES.items():
            if (key,source) in allowed:
                candidates[name].add(text.strip())
    unique = {name:next(iter(values)) for name,values in candidates.items() if len(values)==1}
    result = {}
    for entry in pending:
        source = entry.get('source')
        if not isinstance(source,str):
            continue
        labels = {}
        for name, pattern in _PATTERNS.items():
            if name not in unique:
                continue
            if name == 'impeach' and political_context(source):
                continue
            if name == 'argumentative' and not _QUESTION.search(source):
                continue
            text = unique[name]
            if name in ('impeach','exculpatory'):
                # Mentions of the case elsewhere can modify a different noun.
                # The original sentence determines where to keep a citation.
                text = _PAREN.sub('',text).strip()
            if not text:
                continue
            for match in pattern.finditer(source):
                labels[match.group(0)] = text
        if labels:
            result[entry['id']] = labels
    return result
