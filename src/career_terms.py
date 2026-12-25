"""Extract source-defined career titles and computed skill display names."""
import re

_SKILL_ANCHORS = frozenset({'legalKnowledge','trialAdvocacy','negotiation','investigation','clientRelations','timeManagement'})
_STAGE_ANCHORS = frozenset({'law_student','junior_public_defender','senior_public_defender',
                            'private_associate','firm_partner','junior_prosecutor','senior_prosecutor','da_supervisor'})


def collect(root, data, walk, name, literal):
    """Return exact UI labels derived only from verified source objects."""
    skills, titles = set(), set()
    for node in walk(root):
        if node.type != 'object':
            continue
        pairs = {}
        for child in node.named_children:
            if child.type != 'pair':
                continue
            key = child.child_by_field_name('key')
            value = child.child_by_field_name('value')
            if key is not None and value is not None:
                pairs[name(key,data)] = value
        if _SKILL_ANCHORS <= pairs.keys() and all(pairs[key].type == 'number' for key in _SKILL_ANCHORS):
            for key in _SKILL_ANCHORS:
                label = re.sub(r'([a-z])([A-Z])', r'\1 \2', key.replace('_',' '))
                skills.add(label)
        if _STAGE_ANCHORS <= pairs.keys() and all(pairs[key].type == 'string' for key in _STAGE_ANCHORS):
            for key in _STAGE_ANCHORS:
                value = literal(pairs[key],data)
                if value and not value[1] and 1 <= len(value[0]) <= 80:
                    titles.add(value[0])
                    titles.add(key.replace('_', ' '))
    return {'skills': skills, 'titles': titles}
