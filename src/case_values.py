"""Find displayed conditional alternatives inside template substitutions."""
import re


def _standalone(value):
    text = value.strip()
    if not re.search(r'[A-Za-z]{2}', text) or len(text) < 3:
        return False
    if re.match(r'^(?:ies|s|y)\s+(?:are|is|carry)\b', text, re.I):
        return False
    if re.match(r'^(?:CrR|CrRLJ)\s+\d', text, re.I):
        return False
    if text[0] in ',;:.#' or re.search(r'[\ufffd\x00-\x1f]', text):
        return False
    if re.fullmatch(r'[.#]?[\w-]+(?:\.[\w-]+)+', text):
        return False
    return True


def alternatives(template, data, decode):
    stack = [child for child in template.named_children if child.type == 'template_substitution']
    while stack:
        node = stack.pop()
        if node.type in {'template_substitution', 'parenthesized_expression', 'template_string'}:
            stack.extend(reversed(node.named_children))
        elif node.type == 'call_expression':
            # Only immediately invoked functions expose their own return value;
            # arguments and arbitrary function bodies are not display text.
            function = node.child_by_field_name('function')
            while function is not None and function.type == 'parenthesized_expression':
                function = function.named_children[0] if function.named_children else None
            if function is not None and function.type in {'arrow_function', 'function_expression'}:
                body = function.child_by_field_name('body')
                if body is not None and body.type != 'statement_block':
                    stack.append(body)
        elif node.type == 'ternary_expression':
            branches = [node.child_by_field_name(field) for field in ('consequence', 'alternative')]
            for branch in branches:
                if branch is None:
                    continue
                if branch.type == 'string':
                    value = decode(data[branch.start_byte + 1:branch.end_byte - 1])
                    if _standalone(value):
                        yield value, branch.start_byte
                else:
                    stack.append(branch)
