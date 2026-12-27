"""Localize complete law-school text before the glossary splits it."""
import json
import re

KEY = 'renderer/LawSchoolDashboard/classroom feedback'
_ID = rb'[A-Za-z_$][\w$]*'
_PROMPT = re.compile(rb'(' + _ID + rb')=(' + _ID + rb')=>\2\?("(?:[^"\\]|\\.)*"):("(?:[^"\\]|\\.)*")')
_CALL = rb'(' + _ID + rb')\.jsx\((' + _ID + rb'),\{text:(' + _ID + rb')\.([A-Za-z]+)\}\)'
_FIELDS = {b'issue', b'holding', b'reasoning', b'feedback', b'professorPrompt', b'text', b'content', b'prompt'}


def _sites(data):
    prompts = [m for m in _PROMPT.finditer(data)
               if b"Accurate. Let's dig deeper." in m.group(3)
               and b"Have you done the reading, counselor?" in m.group(4)]
    if len(prompts) != 1:
        return None
    match = prompts[0]
    nearby = data[match.end():match.end()+8000]
    calls = list(re.finditer(_CALL, nearby))
    feedback = [m for m in calls if m.group(4) == b'feedback']
    if not feedback:
        return None
    alias = feedback[0].group(2)
    if not all(m.group(2) == alias for m in feedback):
        return None
    # Both true and false branches must display the same prompt function.
    if not all(re.search(rb'children:\[["\']?[^\]]{0,8}' + re.escape(match.group(1)) + rb'\(' + value + rb'\)', nearby)
               for value in (b'!0', b'!1')):
        return None
    sites = [m for m in re.finditer(_CALL, data)
             if m.group(2) == alias and m.group(4) in _FIELDS]
    return match, sites


def collect(screen, data, record, dest):
    if screen != 'LawSchoolDashboard':
        return
    found = _sites(data)
    if found is None:
        return
    for raw in found[0].group(3, 4):
        source = json.loads(raw.decode('utf-8'))
        record(dest, source, 'Law school • classroom answer feedback', KEY, (), 2,
               preserve_existing=True)


def patch(data, path, parse, facade):
    if not re.fullmatch(r'LawSchoolDashboard-[\w-]+\.js', path.rsplit('/', 1)[-1]):
        return data
    original = data
    found = _sites(data)
    if found is None:
        return data
    helper = b'__aatSchoolText'
    while re.search(rb'(?<![\w$])' + helper + rb'(?![\w$])', data):
        helper += b'_'
    for match in reversed(found[1]):
        start, end = match.span(3)
        # Replace the member expression, retaining the exact original prop shape.
        end = match.end(4)
        data = data[:start] + helper + b'(' + data[start:end] + b')' + data[end:]
    data = b'import {searchLocalize as ' + helper + b'} from ' + json.dumps('./' + facade).encode() + b';\n' + data
    try:
        parsed = parse(data, path)
    except ValueError:
        return original
    return original if parsed.root_node.has_error else data
