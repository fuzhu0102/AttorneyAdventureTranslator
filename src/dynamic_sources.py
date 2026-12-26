"""Collect source-domain labels before candidates are merged across screens."""


def collect(screen, root, data, walk, name, literal, sources):
    if screen not in {'VersusApp', 'elements'}:
        return
    for node in walk(root):
        if node.type != 'object':
            continue
        fields = {name(pair.child_by_field_name('key'), data): pair.child_by_field_name('value')
                  for pair in node.named_children if pair.type == 'pair'
                  and pair.child_by_field_name('key') is not None}
        kind = field = None
        if screen == 'VersusApp' and {'ground', 'label', 'authority', 'blurb', 'target'} <= fields.keys():
            kind, field = 'objection', 'label'
        elif screen == 'VersusApp' and {'id', 'title', 'description', 'source', 'quality', 'disclosedByProsecution'} <= fields.keys():
            kind, field = 'title', 'title'
        elif screen == 'elements' and {'label', 'statement', 'keywords'} <= fields.keys():
            kind, field = 'label', 'label'
        value = literal(fields.get(field), data) if field and fields.get(field) is not None else None
        if value and not value[1]:
            sources.setdefault(kind, set()).add(value[0])
