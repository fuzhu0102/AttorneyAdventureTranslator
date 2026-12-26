"""Read a control's action or condition without sending any code to the model."""
import re


def _purpose(tag, props, text):
    action = props.get("onClick", b"")
    # A navigation test id and the argument to the click handler must refer
    # to the same existing record identifier. A label alone proves nothing.
    testid = props.get("data-testid", b"")
    record = re.fullmatch(rb"`[a-z][a-z0-9-]*-open-\$\{([\w$]+)\}`", testid, re.I)
    if record and (tag == "button" or props.get("type") in {b'"button"', b"'button'"}):
        ident = re.escape(record.group(1))
        if re.fullmatch(rb"\(\)\s*=>\s*(?:[a-zA-Z_$]{1,2}|navigate|open|show|view|select)\(\s*" + ident + rb"\s*\)", action):
            return "Navigation to an existing record or view. No new matter is created or started."
    if "data-opens-case-tab" in props and action:
        return "Navigation button opening a tab in the current case."
    if action and re.search(rb"\bofferId\s*:\s*[\w$]+\.offerId\b", action):
        return "Action on a plea offer. The object is the offer, not the lawsuit."
    if tag == "button" and text.casefold() == "dismiss" and re.fullmatch(
            rb"\(\)\s*=>\s*[\w$]+\(null\)", action):
        return "Close a temporary message on screen. No court decision is involved."
    if tag == "span" and text == "Suspended":
        value = props.get("children", b"")
        if re.search(rb"\.sentence\.(?:days\.toServe|months)\s*===?\s*0\s*\?\s*['\"]Suspended['\"]", value):
            return "Criminal sentence. No time to serve because execution of custody is suspended."


def collect(path, root, data, aliases, groups, name, jsx_parts):
    result = {}
    for group, sites in groups.items():
        if group[:2] != (path, "ui"):
            continue
        for item in sites.values():
            if len(item.source) > 48 or not item.key.endswith("/children"):
                continue
            anchor, position = item.position
            node = root.descendant_for_byte_range(anchor, anchor + 1)
            while node and node.type != "pair" and node.start_byte == anchor:
                node = node.parent
            if not node or node.type != "pair" or node.start_byte != anchor:
                continue
            value = node.child_by_field_name("value")
            if not value or not value.start_byte <= position < value.end_byte:
                continue
            owner = node.parent
            call = owner.parent.parent if owner and owner.parent else None
            parts = jsx_parts(call, data, aliases) if call and call.type == "call_expression" else None
            if not parts or parts[1] != owner:
                continue
            props = {}
            for pair in owner.named_children:
                if pair.type != "pair":
                    continue
                val = pair.child_by_field_name("value")
                if val and val.end_byte - val.start_byte < 1500:
                    props[name(pair.child_by_field_name("key"), data)] = data[val.start_byte:val.end_byte]
            purpose = _purpose(name(parts[0], data), props, item.source)
            if purpose:
                result[group, position] = purpose
    return result
