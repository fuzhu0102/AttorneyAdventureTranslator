"""Read and localize the Attorney Adventure Electron renderer."""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import struct
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from functools import lru_cache
from itertools import count
from pathlib import Path
from typing import Iterator

from tree_sitter import Language, Node, Parser
import tree_sitter_javascript
import case_values
import inline_context
import plurals
import ui_extra
import runtime_patch
import charge_patch
import live_roles
import glossary_patch
import plural_suffix

_BUILD = "release/build"
_ASSETS = f"{_BUILD}/assets"
_HTML = f"{_BUILD}/index.html"
_FACADE_NAME = "attorney-adventure-localization.js"
_FACADE = f"{_ASSETS}/{_FACADE_NAME}"
_WORD = re.compile(r"[A-Za-z]{2}")
_PLACEHOLDER = re.compile(r"\{\d+\}")
_CHUNK = re.compile(r"-[\w-]{8}\.(?:js|css)$")
_LOCALE = re.compile(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*")
_VENDOR = re.compile(r"^(?:(?:react|redux|ui)-)?vendor-")
_RENDER_KEYS = frozenset({
    "children", "title", "label", "subtitle", "alt", "placeholder", "aria-label",
    "aria-description", "aria-valuetext", "description", "message", "text",
    "heading", "summary", "caption", "tooltip", "hint", "confirmLabel",
    "cancelLabel", "emptyMessage", "emptyText", "buttonText", "tagline",
})
_DATA_KEYS = _RENDER_KEYS | frozenset({
    "answer", "author", "backstory", "body", "cardTitle", "caseSummary",
    "choiceText", "citation", "comment", "consequence", "content", "context",
    "defaultText", "describe", "detail", "details", "dialogue", "display", "displayLabel",
    "displayName", "documentText", "ending", "explanation", "failureMessage",
    "facts", "feedback", "flavorText", "guidance", "headline", "help",
    "instruction", "instructions", "intro", "line", "lines", "locationName",
    "longDescription", "name", "narration", "narrative", "note", "notes",
    "outcomeText", "paragraph", "paragraphs", "prompt", "question", "questions",
    "quote", "reason", "remark", "response", "shortDescription", "speakerName",
    "statement", "successMessage", "tagline", "teaser", "testimony", "transcript",
    "tutorialText", "verdictText", "witnessName",
})
_ADDITIONAL_DATA_KEYS = frozenset({
    "about", "account", "argument", "assertion", "basis", "blurb", "collected", "crossOne", "crossTwo", "definition", "depA", "desc",
    "examPrompt", "holding", "impact", "inGame", "issue", "judgeResponse", "leverage", "offScreenHint",
    "hearsay", "onTheRecord", "payoff", "phrase", "procedure", "proceduralHistory", "professorPrompt", "rationale", "reasoning",
    "relief", "reputation", "safeAnswer", "stateLabel", "statePrompt", "stem", "trapAnswer",
})
_DATA_KEYS = _DATA_KEYS | _ADDITIONAL_DATA_KEYS
_BROAD_DATA_KEYS = frozenset({
    "name", "display", "context", "reason", "notes", "content", "text", "label",
    "title", "statement", "response", "detail",
})
_ORDERED_TEXT_FIELDS = frozenset({
    "dialogue", "lines", "paragraphs", "questions", "statements", "testimony", "transcript",
})
_NEIGHBOR_EXCERPT_LENGTH = 800
_OBJECT_IDENTIFIERS = ("id", "identifier", "key", "tutorialId", "data-tutorial-id", "data-testid")
_SCOPE_TYPES = frozenset({"program", "statement_block", "arrow_function", "for_statement",
                          "for_in_statement", "function_declaration", "function_expression",
                          "method_definition", "catch_clause"})
_ORIGINAL_ATTRIBUTE = re.compile(rb"(<html\b[^>]*?\blang\s*=\s*)([\x22\x27])[^\x22\x27]+\2", re.I)
_JSX_IMPORT = re.compile(r"^\./react-vendor-[\w-]+\.js$")
_FONT_DECLARATION = re.compile(r"(?P<name>\bfont-family|--font-(?:display|serif|sans|mono))\s*:\s*(?P<family>[^;{}]+)")
_GENERIC_FONTS = frozenset({"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "ui-sans-serif", "ui-serif", "ui-monospace"})
_HTML_FONT_BLOCKS = re.compile(
    r"(?P<script><script\b[^>]*>.*?</script\s*>)"
    r"|(?P<open><style\b[^>]*>)(?P<css>.*?)(?P<close></style\s*>)",
    re.IGNORECASE | re.DOTALL,
)

@lru_cache(maxsize=1)
def _language() -> Language:
    return Language(tree_sitter_javascript.language())


def _parser() -> Parser:
    return Parser(_language())


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _read_exact(file, size: int) -> bytes:
    value = file.read(size)
    if len(value) != size:
        raise ValueError("游戏包读取不完整。")
    return value


def _archive_path(folder: str) -> Path:
    path = Path(folder)
    if path.is_file() and path.name.lower() == "app.asar":
        return path
    for candidate in (path / "resources" / "app.asar", path / "app.asar"):
        if candidate.is_file():
            return candidate
    raise ValueError("找不到游戏包 resources/app.asar。请选择 Steam 中的游戏安装目录。")


def _walk_files(files: dict, parent: str = "") -> Iterator[tuple[str, dict]]:
    for name, entry in files.items():
        if not isinstance(name, str) or not isinstance(entry, dict):
            raise ValueError("游戏包文件目录无效。")
        path = parent + name
        if "files" in entry:
            yield from _walk_files(entry["files"], path + "/")
        else:
            yield path, entry


class _Archive:
    def __init__(self, path: Path):
        self.path = path
        with path.open("rb") as file:
            outer, header_size, json_payload_size, json_size = struct.unpack(
                "<4I", _read_exact(file, 16))
            if (outer != 4 or header_size != json_payload_size + 4
                    or json_size < 2 or json_payload_size != 4 + ((json_size + 3) & ~3)):
                raise ValueError("游戏包的 ASAR 文件头无效。")
            if header_size > 32 * 1024 * 1024:
                raise ValueError("游戏包的文件目录超出支持范围。")
            self.header = json.loads(_read_exact(file, json_size))
        self.start = 8 + header_size
        self.files = dict(_walk_files(self.header["files"]))
        size = path.stat().st_size - self.start
        self.packed: list[tuple[int, str, dict]] = []
        for name, entry in self.files.items():
            if entry.get("unpacked") or "link" in entry:
                continue
            offset = int(entry["offset"])
            length = entry["size"]
            if not isinstance(length, int) or not 0 <= offset <= size or not 0 <= length <= size - offset:
                raise ValueError(f"游戏包中的文件位置无效（{name}）。")
            self.packed.append((offset, name, entry))
        self.packed.sort(key=lambda item: item[0])
        end = 0
        for offset, name, entry in self.packed:
            if entry["size"] and offset < end:
                raise ValueError(f"游戏包中文件位置重叠（{name}）。")
            end = max(end, offset + entry["size"])

    def read(self, file, name: str) -> bytes:
        item = self.files[name]
        if item.get("unpacked") or "link" in item:
            raise ValueError(f"无法读取 ASAR 包外条目（{name}）。")
        file.seek(self.start + int(item["offset"]))
        return _read_exact(file, item["size"])


def _fingerprint(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _integrity(data: bytes, previous: dict | None) -> dict:
    record = dict(previous or {})
    if record.get("algorithm", "SHA256") != "SHA256":
        raise ValueError("游戏包使用了当前版本无法更新的文件校验算法。")
    block_size = record.get("blockSize", 4194304)
    if not isinstance(block_size, int) or block_size <= 0:
        raise ValueError("游戏包的文件校验块大小无效。")
    return record | {
        "algorithm": "SHA256",
        "hash": _sha(data),
        "blockSize": block_size,
        "blocks": [_sha(data[index:index + block_size]) for index in range(0, len(data), block_size)],
    }


def _encode_header(header: dict) -> bytes:
    encoded = _json_bytes(header)
    padding = -len(encoded) % 4
    payload_size = 4 + len(encoded) + padding
    return struct.pack("<4I", 4, 4 + payload_size, payload_size, len(encoded)) + encoded + b"\0" * padding


def _copy_archive(archive: _Archive, output: Path, replacements: dict[str, bytes]) -> None:
    # Keep every original directory and link record and copy packed content in offset order.
    from copy import deepcopy
    header = deepcopy(archive.header)
    files = dict(_walk_files(header["files"]))
    additions = replacements.keys() - files.keys()
    for name in sorted(additions):
        folders = header["files"]
        parts = name.split("/")
        for part in parts[:-1]:
            folders = folders[part]["files"]
        files[name] = folders[parts[-1]] = {"size": 0}
    schedule = [name for _, name, _ in archive.packed] + sorted(additions)
    offset = 0
    for name in schedule:
        item = files[name]
        item["offset"] = str(offset)
        if name in replacements:
            data = replacements[name]
            item["size"] = len(data)
            item["integrity"] = _integrity(data, item.get("integrity"))
        offset += item["size"]
    written = False
    try:
        with archive.path.open("rb") as original, output.open("xb") as file:
            written = True
            file.write(_encode_header(header))
            for name in schedule:
                if name in replacements:
                    file.write(replacements[name])
                else:
                    old = archive.files[name]
                    original.seek(archive.start + int(old["offset"]))
                    left = old["size"]
                    while left:
                        data = _read_exact(original, min(left, 1024 * 1024))
                        file.write(data)
                        left -= len(data)
        rebuilt = _Archive(output)
        with output.open("rb") as file:
            for name, expected in replacements.items():
                entry = rebuilt.files[name]
                if (rebuilt.read(file, name) != expected
                        or _integrity(expected, entry["integrity"]) != entry["integrity"]):
                    raise ValueError(f"重建后文件校验失败（{name}）。")
        if any(rebuilt.files[name] != item for name, item in archive.files.items()
               if item.get("unpacked") or "link" in item):
            raise ValueError("重建后游戏包外部文件或链接记录不一致。")
    except BaseException:
        if written:
            output.unlink(missing_ok=True)
        raise


_JS_ESCAPE = re.compile(r"\\(?:\r\n|[\r\n\u2028\u2029]|u\{[0-9a-fA-F]+\}|u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|[0-7]{1,3}|.)", re.DOTALL)
_JS_ESCAPE_VALUES = {"b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v",
                     "\r": "", "\n": "", "\r\n": "", "\u2028": "", "\u2029": ""}


def _decode_segment(raw: bytes) -> str:
    source = raw.decode("utf-8")
    if "\\" not in source:
        return source.replace("\r\n", "\n").replace("\r", "\n")

    def unescape(match: re.Match) -> str:
        escape = match[0][1:]
        if escape in _JS_ESCAPE_VALUES:
            return _JS_ESCAPE_VALUES[escape]
        if len(escape) > 1 and escape.startswith("u"):
            return chr(int(escape[1:].strip("{}"), 16))
        if len(escape) > 1 and escape.startswith("x"):
            return chr(int(escape[1:], 16))
        if escape[0] in "01234567":
            return chr(int(escape, 8))
        return escape

    value = _JS_ESCAPE.sub(unescape, source.replace("\r\n", "\n"))
    if re.search(r"[\ud800-\udfff]", value):
        value = value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return value


def _raw(node: Node | None, data: bytes) -> bytes:
    return data[node.start_byte:node.end_byte] if node else b""


def _name(node: Node | None, data: bytes) -> str:
    if node is None:
        return ""
    raw = _raw(node, data)
    if node.type == "string":
        return _decode_segment(raw[1:-1])
    return raw.decode("utf-8") if len(raw) < 120 else ""


def _walk(root: Node) -> Iterator[Node]:
    todo = [root]
    while todo:
        node = todo.pop()
        yield node
        todo.extend(reversed(node.named_children))


def _natural(value: str, *, visible: bool) -> bool:
    trimmed = value.strip()
    if not _WORD.search(trimmed) or len(trimmed) > 30000:
        return False
    if any(ord(char) < 32 and char not in "\t\r\n" for char in trimmed):
        return False
    if (trimmed.startswith(("./", "../", "/", "http:", "https:", "data:", "file:"))
            or re.fullmatch(r"[\w./-]+\.(?:js|json|css|jsx|png|svg|webp|mp3|ogg)", trimmed, re.I)
            or re.fullmatch(r"[\w]+(?:[_:][\w-]+)+", trimmed) and "_" in trimmed
            or re.fullmatch(r"#[\da-fA-F]{3,8}", trimmed)):
        return False
    if not visible and re.fullmatch(r"[a-z][A-Za-z0-9]*", trimmed):
        return False
    return True


def _literal(node: Node, data: bytes) -> tuple[str, tuple[str, ...]] | None:
    if node.type == "string":
        return _decode_segment(_raw(node, data)[1:-1]), ()
    if node.type != "template_string":
        return None
    if node.parent is not None and node.parent.type == "call_expression":
        if node.parent.child_by_field_name("arguments") == node:
            return None
    fragments = []
    tokens = []
    cursor = node.start_byte + 1
    for child in node.named_children:
        if child.type != "template_substitution":
            continue
        fragments.append(_decode_segment(data[cursor:child.start_byte]))
        token = "{" + str(len(tokens)) + "}"
        fragments.append(token)
        tokens.append(token)
        cursor = child.end_byte
    fragments.append(_decode_segment(data[cursor:node.end_byte - 1]))
    return "".join(fragments), tuple(tokens)


def _parse(data: bytes, name: str):
    tree = _parser().parse(data)
    if tree.root_node.has_error:
        raise ValueError(f"无法可靠解析游戏脚本（{name}）。")
    return tree


@dataclass(frozen=True, slots=True)
class _Candidate:
    source: str
    context: str
    key: str
    expanded: tuple[str, ...]
    priority: int
    modes: int
    group: tuple | None = None
    position: tuple[int, int] = (0, 0)
    variable_types: tuple[str, ...] = ()

    def entry(self) -> dict:
        result = {
            "id": _sha(_json_bytes([self.key, self.source, self.expanded]))[:32],
            "source": self.source,
            "context": self.context,
            "key": self.key,
            "placeholders": list(dict.fromkeys(_PLACEHOLDER.findall(self.source))),
        }
        if self.variable_types and all(x == 'inline' for x in self.variable_types):
            result['variable_types'] = list(self.variable_types)
        return result


def _record(dest: dict, source: str, context: str, key: str, expanded: tuple[str, ...],
            priority: int, *, sequence: bool = False, groups: dict | None = None,
            group: tuple | None = None, position: tuple[int, int] = (0, 0),
            preserve_existing: bool = False) -> None:
    if not _natural(source, visible=priority >= 2):
        return
    if expanded:
        if len(expanded) > 8 or _PLACEHOLDER.findall(source) != list(expanded):
            return
        parts = _PLACEHOLDER.split(source)
        if not _WORD.search(" ".join(parts)) or any(not part for part in parts[1:-1]):
            return
        if not parts[0].strip() and not parts[-1].strip() and not any(len(part.strip()) >= 3 for part in parts[1:-1]):
            return
    mode = 2 if sequence else 1
    candidate = _Candidate(source, context, key, expanded, -1 if preserve_existing else priority, mode, group, position)
    pair = source, expanded
    if group is not None and groups is not None:
        groups.setdefault(group, {})[position, pair] = candidate
    previous = dest.get(pair)
    if previous is None:
        dest[pair] = candidate
    else:
        preferred = candidate if not preserve_existing and candidate.priority > previous.priority else previous
        dest[pair] = replace(preferred, modes=previous.modes | mode)

def _jsx_imports(root: Node, data: bytes) -> tuple[set[str], list[tuple[int, int, str]]]:
    aliases = set()
    imports = []
    for statement in root.named_children:
        if statement.type != "import_statement":
            continue
        source_node = statement.child_by_field_name("source")
        source = _name(source_node, data)
        if not _JSX_IMPORT.fullmatch(source):
            continue
        for specifier in _walk(statement):
            if specifier.type != "import_specifier":
                continue
            name = specifier.child_by_field_name("name")
            if _name(name, data) == "j":
                aliases.add(_name(specifier.child_by_field_name("alias") or name, data))
                imports.append((source_node.start_byte, source_node.end_byte, source))
                break
    return aliases, imports


def _jsx_parts(node: Node, data: bytes, aliases: set[str]) -> tuple[Node, Node] | None:
    if node.type != "call_expression":
        return None
    function = node.child_by_field_name("function")
    if function is None or function.type != "member_expression":
        return None
    if (_name(function.child_by_field_name("object"), data) not in aliases
            or _name(function.child_by_field_name("property"), data) not in {"jsx", "jsxs"}):
        return None
    arglist = node.child_by_field_name("arguments")
    if arglist is None or arglist.type != "arguments" or arglist.named_child_count < 2:
        return None
    tag, props = arglist.named_children[:2]
    return tag, props


def _inline_skeletons(root, data, aliases):
    """Find literal-only JSX surroundings around safe inline elements."""
    found, deferred = set(), set()
    for node in _walk(root):
        parsed = _jsx_parts(node, data, aliases)
        if not parsed:
            continue
        tag, props = parsed
        parent = _literal(tag, data)
        if not parent or parent[0] not in {'p', 'span', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'} or props.type != 'object':
            continue
        fields = {_name(p.child_by_field_name('key'), data): p.child_by_field_name('value') for p in props.named_children if p.type == 'pair'}
        if any(p.type != 'pair' for p in props.named_children):
            continue
        if any(k.startswith('on') or k in {'contentEditable', 'hidden', 'dangerouslySetInnerHTML'} for k in fields):
            continue
        children = fields.get('children')
        if children is None or children.type != 'array':
            continue
        variants, slots, conditional = [''], 0, False
        for child in children.named_children:
            value = _literal(child, data)
            if value and not value[1] and child.type == 'string':
                variants = [x + value[0] for x in variants]
                continue
            if child.type == 'ternary_expression':
                branches = [_literal(child.child_by_field_name(k), data) for k in ('consequence', 'alternative')]
                if any(x is None or x[1] or len(x[0]) > 80 for x in branches) or len(variants) * 2 > 8:
                    break
                variants = [prefix + branch[0] for prefix in variants for branch in branches]
                conditional = True
                continue
            inline = _jsx_parts(child, data, aliases)
            if not inline:
                break
            inner, options = inline
            literal = _literal(inner, data)
            if not literal or literal[0] not in {'strong', 'em', 'b', 'i', 'span'} or options.type != 'object':
                break
            if any(x.type != 'pair' for x in options.named_children):
                break
            keys = [_name(x.child_by_field_name('key'), data) for x in options.named_children if x.type == 'pair']
            if any(k.startswith('on') or k in {'contentEditable', 'hidden', 'dangerouslySetInnerHTML'} for k in keys):
                break
            variants = [x + '{' + str(slots) + '}' for x in variants]
            slots += 1
        else:
            for source in variants:
                if 1 <= slots <= 4 and 12 <= len(source) <= 240 and len(re.sub(r'\{\d+\}', '', source).strip()) >= 8:
                    (deferred if conditional else found).add((parent[0], source))
    return found, deferred


def _static_inline_texts(root, data, aliases):
    found = set()
    for node in _walk(root):
        parsed = _jsx_parts(node, data, aliases)
        if not parsed:
            continue
        tag, props = parsed
        name = _literal(tag, data)
        if not name or name[0] not in {'strong', 'em', 'b', 'i', 'span'} or props.type != 'object':
            continue
        for pair in props.named_children:
            if pair.type != 'pair' or _name(pair.child_by_field_name('key'), data) != 'children':
                continue
            value = pair.child_by_field_name('value')
            literal = _literal(value, data)
            if value.type == 'string' and literal and not literal[1] and len(literal[0]) <= 240:
                found.add(literal[0])
    return found


def _scope(node: Node) -> Node:
    while node.type not in _SCOPE_TYPES and node.parent is not None:
        node = node.parent
    return node


def _identity(node: Node, data: bytes) -> str:
    if node.parent is None or node.parent.type != "object":
        return ""
    for prop in node.parent.named_children:
        if prop.type != "pair":
            continue
        if _name(prop.child_by_field_name("key"), data) not in _OBJECT_IDENTIFIERS:
            continue
        value = prop.child_by_field_name("value")
        if value is not None and value.type in {"string", "number"}:
            identity = _name(value, data)
            if 0 < len(identity) < 100:
                return identity
    return ""


def _text_sequences(node: Node, data: bytes, aliases: set[str]) -> Iterator[tuple[str, tuple[str, ...]]]:
    names: list[str] = []
    pieces: list[str] = []
    for item in node.named_children + [None]:
        if item is not None and item.type == "comment":
            continue
        if item is None or any(_jsx_parts(child, data, aliases) for child in _walk(item)):
            if names and len(pieces) > 1:
                yield "".join(pieces), tuple(names)
            pieces.clear()
            names.clear()
            continue
        literal = _literal(item, data)
        if literal is not None and not literal[1]:
            pieces.append(literal[0])
        else:
            token = "{" + str(len(names)) + "}"
            names.append(token)
            pieces.append(token)


def _script_candidates(data: bytes, path: str, dest: dict, groups: dict, suffix_signatures=None, late_candidates=None) -> list[tuple[int, int, str]]:
    tree = _parse(data, path)
    root = tree.root_node
    if suffix_signatures is not None:
        for source, slots in plural_suffix.collect(root, data, _walk, _literal).items():
            if source in suffix_signatures and suffix_signatures[source] != slots:
                suffix_signatures[source] = None
            else:
                suffix_signatures.setdefault(source, slots)
    aliases, imports = _jsx_imports(root, data)
    screen = _CHUNK.sub("", path.rsplit("/", 1)[-1])
    if screen == "index":
        screen = "Main game"
        # These phrases are generated into calendar descriptions, rather than
        # appearing directly as JSX children.
        candidates = []
        if b'Completed ${' in data:
            candidates.append('Completed {0}')
        if b' still to book' in data:
            candidates.extend(('{0} witness still to book.', '{0} witnesses still to book.',
                               '{0} still to book.'))
        for source in candidates:
            _record(dest, source, f'{screen} • calendar description',
                    'renderer/Main game/calendar description', ('{0}',), 2,
                    preserve_existing=True)
        if b'type:"planner_"+' in data:
            action_table = re.search(rb'\{prepare_case:\d+,prepare_depositions:\d+,[^{}]{1,900}\}', data)
            if action_table:
                for raw in re.findall(rb'([a-z_]+):\d+', action_table.group()):
                    source = raw.decode('ascii').replace('_', ' ').title()
                    _record(dest, source, 'CaseWorkspaceView • planner event title',
                            'renderer/timeline planner action', (), 2, preserve_existing=True)
    if screen == 'CaseWorkspaceView' and b'timeline-entry-metadata' in data:
        # These values are business data until rendered in the timeline.
        key = 'renderer/timeline display'
        for source, tokens in (('Court record', ()), ('Planner: {0}', ('{0}',)), ('Updated {0}', ('{0}',))):
            pair = (source, tokens)
            if pair not in dest:
                dest[pair] = _Candidate(source, 'CaseWorkspaceView • timeline display', key, tokens, 2, 1)
        if b'Review and disclose' in data:
            for source in ('Review and disclose: {0}', 'Review: {0}'):
                _record(dest, source, f'{screen} • evidence task title',
                        f'renderer/{screen}/evidence task title', ('{0}',), 2,
                        preserve_existing=True)
        if b'rounded-full text-xs bg-[color:var(--color-bg-tertiary)]' in data:
            for source in ('other', 'court'):
                dest.setdefault((source, ()), _Candidate(source, f'{screen} • calendar category',
                                'renderer/calendar category', (), 2, 1))
    if screen == 'PracticeDashboard' and b'Due in ${' in data:
        for source in ('Due in {0} day', 'Due in {0} days'):
            _record(dest, source, f'{screen} • deadline', f'renderer/{screen}/deadline',
                    ('{0}',), 2, preserve_existing=True)

    declarations = {}
    props = {}
    pairs = []
    deferred_variants = []
    for node in _walk(root):
        if node.type == "variable_declarator":
            name = node.child_by_field_name("name")
            value = node.child_by_field_name("value")
            if name is not None and name.type == "identifier" and value is not None:
                declarations[(_scope(node).id, _name(name, data))] = value
        elif node.type == "call_expression":
            jsx = _jsx_parts(node, data, aliases)
            if jsx is not None:
                tag, obj = jsx
                if obj.type == "object":
                    props[obj.id] = _name(tag, data) if tag.type == "string" else "component"
        elif node.type == "pair":
            pairs.append(node)

    def collect(node: Node, field: str, where: str, priority: int, anchor: int, group: tuple,
                depth: int = 0, seen: frozenset[int] = frozenset(), preserve_existing: bool = False) -> None:
        if depth > 9 or node.id in seen:
            return
        next_seen = seen | {node.id}
        literal = _literal(node, data)
        key = f"renderer/{screen}/{where}/{field}"
        context = f"{screen} • {where} • {field}"
        site = {"groups": groups, "group": group, "position": (anchor, node.start_byte)}
        if literal is not None:
            _record(dest, literal[0], context, key, literal[1], priority, preserve_existing=preserve_existing, **site)
            if node.type == "template_string":
                for branch, position in case_values.alternatives(node, data, _decode_segment):
                    _record(dest, branch, context, key + "/variable", (), priority,
                            groups=groups, group=group, position=(anchor, position),
                            preserve_existing=True)
                for nested in _walk(node):
                    if nested.type != "template_string":
                        continue
                    if nested.id != node.id:
                        # Only an immediately invoked expression's return value
                        # becomes part of the enclosing visible text.
                        parent = nested.parent
                        if parent is None or parent.type != "arrow_function" or parent.child_by_field_name("body") != nested:
                            continue
                        enclosing = parent.parent
                        if enclosing is not None and enclosing.type == "parenthesized_expression":
                            enclosing = enclosing.parent
                        if enclosing is None or enclosing.type != "call_expression":
                            continue
                        inner = _literal(nested, data)
                        if inner is not None:
                            deferred_variants.append((inner[0], context, key, inner[1], priority, False, site))
                    for source, placeholders in plurals.template_variants(nested, data, _literal, _decode_segment):
                        deferred_variants.append((source, context, key, placeholders, priority, False, site))
            return
        candidates = []
        if node.type == "ternary_expression":
            candidates = [node.child_by_field_name(branch) for branch in ("consequence", "alternative")]
        elif node.type in {"array", "parenthesized_expression"}:
            candidates = node.named_children
            if node.type == "array" and field == "children" and priority >= 2:
                for value, tokens in _text_sequences(node, data, aliases):
                    _record(dest, value, context, key, tokens, priority, sequence=True, **site)
                chunk = []
                for child in node.named_children + [None]:
                    if child is not None and child.type == "comment":
                        continue
                    if child is None or any(_jsx_parts(item, data, aliases) for item in _walk(child)):
                        for value, tokens in plurals.sequence_variants(chunk, data, _literal):
                            deferred_variants.append((value, context, key, tokens, priority, True, site))
                        chunk = []
                    else:
                        chunk.append(child)
        elif node.type == "binary_expression":
            operator = _raw(node.child_by_field_name("operator"), data)
            if operator in {b"??", b"||"}:
                candidates = [node.child_by_field_name(side) for side in ("left", "right")]
            elif operator == b"&&":
                candidates = [node.child_by_field_name("right")]
        elif node.type == "identifier" and priority >= 2:
            name = _name(node, data)
            current = _scope(node)
            while True:
                binding = declarations.get((current.id, name))
                if binding is not None:
                    candidates = [binding]
                    break
                if current.parent is None:
                    break
                current = _scope(current.parent)
        elif field == "describe" and node.type in {"arrow_function", "function_expression"}:
            body = node.child_by_field_name("body")
            if body is not None:
                if body.type == "statement_block":
                    # Only direct returns belong to this function; nested callbacks
                    # can contain unrelated strings and must not be traversed.
                    candidates = [child.named_children[0] for child in body.named_children
                                  if child.type == "return_statement" and child.named_children]
                else:
                    candidates = [body]
        for candidate in candidates:
            if candidate is not None:
                collect(candidate, field, where, priority, anchor, group, depth + 1, next_seen, preserve_existing)

    def context_group(pair: Node, tag: str | None) -> tuple:
        owner = pair.parent
        if tag:
            container = owner.parent
            while container is not None and container.type not in _SCOPE_TYPES:
                if container.type == "array" and container.parent is not None and container.parent.type == "pair":
                    if _name(container.parent.child_by_field_name("key"), data) == "children":
                        return path, "ui", container.start_byte
                container = container.parent
            scope = _scope(pair)
            if scope.type != "program":
                return path, "ui", scope.start_byte
        elif owner.type == "object" and owner.parent is not None and owner.parent.type == "array":
            array = owner.parent
            pair_with_array = array.parent
            if pair_with_array is not None and pair_with_array.type == "pair":
                list_field = _name(pair_with_array.child_by_field_name("key"), data)
                if list_field in _ORDERED_TEXT_FIELDS:
                    return path, "sequence", array.start_byte
        return path, "object", owner.start_byte

    for pair in pairs:
        field = _name(pair.child_by_field_name("key"), data)
        if pair.parent.type == "object":
            siblings = {_name(prop.child_by_field_name("key"), data)
                        for prop in pair.parent.named_children if prop.type == "pair"}
            value = pair.child_by_field_name("value")
            legal_comparison = (screen == "Main game" and field in {"washington", "general"}
                                and {"id", "citation", "title", "washington"} <= siblings)
            court_result = (screen in {"ArraignmentOverlay", "TrialView"} and field == "result"
                            and {"id", "text", "result"} <= siblings)
            if (legal_comparison or court_result) and value is not None:
                collect(value, field, "game data", 2, pair.start_byte,
                        context_group(pair, None), preserve_existing=True)
            if field in {"checklist", "requirements", "intakeNotes"} and value is not None and value.type == "array":
                for child in value.named_children:
                    if child.type in {"string", "template_string"}:
                        collect(child, field, "game data", 2, pair.start_byte,
                                (path, "text array", value.start_byte), preserve_existing=True)
        if field in {"choices", "options"} and pair.parent.type == "object":
            sibling_keys = {_name(prop.child_by_field_name("key"), data)
                            for prop in pair.parent.named_children if prop.type == "pair"}
            value = pair.child_by_field_name("value")
            recognized = ((field == "choices" and {"stem", "choices", "answer"} <= sibling_keys)
                          or (screen == "VersusApp" and field == "options"
                              and {"prompt", "correctResponse", "options"} <= sibling_keys))
            if recognized and value is not None and value.type == "array":
                for child in value.named_children:
                    if child.type == "string":
                        collect(child, field, "game data", 2, pair.start_byte,
                                context_group(pair, None), preserve_existing=True)
        if field in {"q", "a"} and pair.parent.type == "object":
            sibling_keys = {_name(prop.child_by_field_name("key"), data)
                            for prop in pair.parent.named_children if prop.type == "pair"}
            if ((field == "q" and {"safeAnswer", "trapAnswer"} <= sibling_keys)
                    or (screen == "VersusApp" and {"q", "a"} <= sibling_keys)):
                value = pair.child_by_field_name("value")
                if value is not None:
                    collect(value, field, "game data", 2, pair.start_byte,
                            context_group(pair, None), preserve_existing=True)
        if field not in _DATA_KEYS:
            continue
        value = pair.child_by_field_name("value")
        if value is None:
            continue
        tag = props.get(pair.parent.id)
        if tag and field in _RENDER_KEYS:
            if field == "children" and tag in {"script", "style", "textarea"}:
                continue
            site = _identity(pair, data)
            where = f"{tag} {site}" if site else tag
            collect(value, field, where, 3, pair.start_byte, context_group(pair, tag))
        else:
            site = _identity(pair, data)
            priority = 2 if site or field not in _BROAD_DATA_KEYS else 1
            where = f"game data {site}" if site else "game data"
            collect(value, field, where, priority, pair.start_byte, context_group(pair, None),
                    preserve_existing=field in _ADDITIONAL_DATA_KEYS)

    # String keys in tutorial maps are stable translation contexts.
    for pair in pairs:
        key = _name(pair.child_by_field_name("key"), data)
        if key.startswith("tut."):
            value = pair.child_by_field_name("value")
            if value is not None:
                # Tutorial keys commonly use a prefix for each exercise or screen.
                group = path, "tutorial", pair.parent.start_byte, key.rsplit(".", 1)[0]
                collect(value, "text", key, 3, pair.start_byte, group)

    for key_node, value in ui_extra.tutorial_returns(root, data, path, _walk):
        field = _name(key_node, data)
        collect(value, field, "tutorial", 2, key_node.start_byte,
                (path, "tutorial return", key_node.start_byte), preserve_existing=True)
    for field_node, value in ui_extra.visible_bindings(root, data, _walk):
        field = _name(field_node, data)
        for sentence in ui_extra.complete_sentences(value, data, _literal):
            collect(sentence, field, "game data", 2, sentence.start_byte,
                    (path, "visible binding", value.start_byte), preserve_existing=True)
    for sentence in ui_extra.direct_sentences(root, data, _walk, _literal):
        collect(sentence, "text", "visible sentence", 2, sentence.start_byte,
                (path, "visible sentence", sentence.start_byte), preserve_existing=True)

    # Investigator notes are selected from arrays grouped by case type before
    # being assigned to the returned case file. Follow only this data field.
    def notes_values(node: Node, group: tuple, seen: frozenset[int] = frozenset(), depth: int = 0) -> None:
        if node.id in seen or depth > 16:
            return
        seen = seen | {node.id}
        literal = _literal(node, data)
        if literal is not None:
            _record(dest, literal[0], f"{screen} • game data • investigatorNotes",
                    f"renderer/{screen}/game data/investigatorNotes", literal[1], 2,
                    groups=groups, group=group, position=(node.start_byte, 0), preserve_existing=True)
            return
        children = []
        if node.type == "identifier":
            current = _scope(node)
            while True:
                binding = declarations.get((current.id, _name(node, data)))
                if binding is not None:
                    children = [binding]
                    break
                if current.parent is None:
                    break
                current = _scope(current.parent)
        elif node.type == "call_expression":
            args = node.child_by_field_name("arguments")
            children = [arg for arg in args.named_children if arg.type == "identifier"] if args else []
        elif node.type == "pair":
            value = node.child_by_field_name("value")
            children = [value] if value else []
        elif node.type == "subscript_expression":
            value = node.child_by_field_name("object")
            children = [value] if value else []
        elif node.type == "ternary_expression":
            children = [node.child_by_field_name(side) for side in ("consequence", "alternative")]
            children = [child for child in children if child is not None]
        elif node.type == "binary_expression":
            if _raw(node.child_by_field_name("operator"), data) in {b"??", b"||"}:
                children = [node.child_by_field_name(side) for side in ("left", "right")]
                children = [child for child in children if child is not None]
        elif node.type in {"object", "array", "parenthesized_expression"}:
            children = node.named_children
        for child in children:
            next_group = (path, "investigatorNotes", child.start_byte) if child.type == "array" else group
            notes_values(child, next_group, seen, depth + 1)

    for pair in pairs:
        if _name(pair.child_by_field_name("key"), data) == "investigatorNotes":
            value = pair.child_by_field_name("value")
            if value is not None:
                notes_values(value, (path, "investigatorNotes", pair.start_byte))

    # Arrays of complete sentences are used for case documents and dialogue.
    # Require multiple sentence-like entries to avoid treating identifiers,
    # selectors and isolated technical constants as player-facing text.
    for node in _walk(root):
        if node.type != "array":
            continue
        trial_lines = (screen == "TrialView" and node.parent is not None
                       and node.parent.type == "variable_declarator")
        sentences = []
        for child in node.named_children:
            literal = _literal(child, data)
            if literal is None:
                continue
            value, tokens = literal
            if (len(re.findall(r"\b[A-Za-z]+\b", value)) >= 7
                    and (trial_lines or re.search(r"[.!?][\"'”’)]?\s*$", value))
                    and not re.search(r"\b(?:flex|bg|text|border|rounded|px|py)-[\w-]+", value)
                    and not re.search(r"[<>]|(?:https?://)|\b(?:className|function|const|return)\s*[:=(]", value)):
                sentences.append((child, value, tokens))
        if len(sentences) < 2:
            continue
        group = (path, "sentence array", node.start_byte)
        for child, value, tokens in sentences:
            _record(dest, value, f"{screen} • game data • text array",
                    f"renderer/{screen}/game data/text array", tokens, 2,
                    groups=groups, group=group, position=(child.start_byte, 0), preserve_existing=True)

    # Evidence descriptions can also be extended after their initial creation.
    for node in _walk(root):
        if node.type != "assignment_expression":
            continue
        left = node.child_by_field_name("left")
        right = node.child_by_field_name("right")
        if (left is not None and left.type == "member_expression" and right is not None
                and right.type == "template_string"
                and _name(left.child_by_field_name("property"), data) == "description"):
            collect(right, "description", "game data", 2, node.start_byte,
                    (path, "assignment", node.start_byte), preserve_existing=True)
    # These values are rendered through computed labels or local state rather
    # than literal JSX props. Collect them without changing the game values.
    if screen in {"CaseWorkspaceView", "PracticeDashboard", "Main game", "TutorialManager", "SettingsMenu", "JudgeTemperamentGauge", "ExhibitArtView", "ArraignmentOverlay"}:
        visible = {
            "CaseWorkspaceView": {"overview", "timeline", "competency", "negotiation", "done", "current", "upcoming", "None yet", "in {0} days", "In {0} days", "{0} days ago"},
            "PracticeDashboard": {"{0} in custody"},
            "Main game": {"{0} in game, saved {1}", "your save from {0}"},
            "SettingsMenu": {"Audio", "Automatic", "Fullscreen", "Windowed"},
            "JudgeTemperamentGauge": {"Appear at all court dates", "Unsettled"},
            "ExhibitArtView": {"Tech-Savvy"},
            "ArraignmentOverlay": {"Your progress in this hearing will be lost."},
        }
        visible["CaseWorkspaceView"].update({"Expert", "Follow-up", "In hand and read.", "Released on recognizance", "Standard authority", "Tomorrow", "Yesterday", "Unread"})
        visible["PracticeDashboard"].update({"Caseload against capacity", "Compassion fatigue", "Coping risk", "Victim and witness relations", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"})
        visible["Main game"].update({"Cases resolved", "Trial wins", "Days practiced", "Charging & Pretrial", "Ethics & Discipline", "First appearance handled; bail recorded.", "Money", "New on the docket", "No alcohol", "No driving without a valid license and insurance", "Rules of Law", "Surface-level polite, possibly distant", "Terms", "What your work produced", "GROSS MISDEMEANOR"})
        visible["Main game"].update({"ADMINISTRATIVE", "DISCOVERY", "HIGH", "LOW", "MEDIUM", "STABLE"})
        for node in _walk(root):
            literal = _literal(node, data)
            if literal is None:
                continue
            value, tokens = literal
            allowed = value in visible.get(screen, set())
            if screen == "TutorialManager" and node.parent is not None and node.parent.type == "pair":
                allowed = _name(node.parent.child_by_field_name("key"), data) == "because"
            if allowed:
                _record(dest, value, f"{screen} • visible status", f"renderer/{screen}/visible status", tokens, 3,
                        groups=groups, group=(path, "visible status"), position=(node.start_byte, 0), preserve_existing=True)
        if screen == "PracticeDashboard" and b'in custody' in data:
            _record(dest, "{0} in custody", f"{screen} • visible status", f"renderer/{screen}/visible status",
                    ("{0}",), 3, preserve_existing=True)
        if screen == "Main game":
            _record(dest, "No recovery blocks scheduled.", f"{screen} • visible status", f"renderer/{screen}/visible status",
                    (), 3, preserve_existing=True)
            if b' still unallocated.' in data:
                for source in ("{0} hour of today’s schedule is still unallocated.", "{0} hours of today’s schedule are still unallocated."):
                    _record(dest, source, f"{screen} • visible status", f"renderer/{screen}/visible status", ("{0}",), 3, preserve_existing=True)
            if b'referrals are' in data and b' more ' in data:
                for source in ("{0} more referral is waiting.", "{0} more referrals are waiting."):
                    _record(dest, source, f"{screen} • visible status", f"renderer/{screen}/visible status", ("{0}",), 3, preserve_existing=True)
    for source, context, key, tokens, priority, sequence, site in deferred_variants:
        _record(dest, source, context, key, tokens, priority, sequence=sequence,
                preserve_existing=True, **site)
    import live_extra
    live_extra.collect(screen, data, root, _walk, _literal, _record, dest, path, groups)
    import motion_rulings
    for source, tokens in motion_rulings.candidates(screen, root, data, _walk, _name, _literal, _decode_segment):
        _record(dest, source, f'{screen} • motion ruling', f'renderer/{screen}/motion ruling',
                tokens, 2, preserve_existing=True)
    import static_visible_extra
    for field, node in static_visible_extra.candidates(screen, root, data, _walk, _name, _literal):
        value = _literal(node, data)
        if value is not None:
            if field == 'juror occupation' and screen != 'Main game' and late_candidates is not None:
                late_candidates.append((screen, field, value))
                continue
            _record(dest, value[0], f'{screen} • visible data • {field}',
                    f'renderer/{screen}/visible data/{field}', value[1], 2,
                    preserve_existing=True)
    for field, source in static_visible_extra.generated(screen, root, data, _walk, _name, _literal):
        _record(dest, source, f'{screen} • visible data • {field}',
                f'renderer/{screen}/visible data/{field}', (), 2, preserve_existing=True)
    import evidence_task_titles
    for source in evidence_task_titles.candidates(screen, root, data, _walk, _name, _literal):
        _record(dest, source, 'CaseWorkspaceView • evidence task title',
                'renderer/CaseWorkspaceView/evidence short title', (), 2, preserve_existing=True)
    import versus_display
    versus_display.collect(screen, data, _record, dest)
    import quoted_display
    quoted_display.collect(screen, data, _record, dest)
    import versus_enums
    versus_enums.collect(screen, root, data, _walk, _name, _literal, _record, dest)
    import sentencing_extra
    sentencing_extra.collect(screen, root, data, _walk, _name, _literal, _record, dest)
    import versus_outcome
    versus_outcome.collect(screen, data, _record, dest)
    if screen == 'Main game':
        import career_terms
        career = career_terms.collect(root, data, _walk, _name, _literal)
        for kind, values in career.items():
            label = 'skill' if kind == 'skills' else 'title'
            for source in sorted(values):
                _record(dest, source, f'Career • {label}', f'renderer/career/{label}', (), 2,
                        preserve_existing=True)
    if screen == 'ArraignmentOverlay':
        import live_hearing
        for node in live_hearing.candidates(root, data, _walk, _literal):
            value = _literal(node, data)
            if value is not None:
                _record(dest, value[0], f'{screen} • hearing text', f'renderer/{screen}/hearing text',
                        value[1], 2, groups=groups, group=(path, 'hearing text'),
                        position=(node.start_byte, 0), preserve_existing=True)
    if screen != 'SettingsMenu':
        import mapped_labels
        for field, node in mapped_labels.candidates(screen, root, data, _walk, _name, _literal, _scope):
            value = _literal(node, data)
            if value is not None:
                # Preserve IDs formerly assigned to the VS evidence tabs.
                if screen == 'VersusApp':
                    field = 'evidence tab'
                _record(dest, value[0], f'{screen} • visible data • {field}',
                        f'renderer/{screen}/visible data/{field}', value[1], 2,
                        preserve_existing=True)
    return imports


def _case_candidates(node: object, path: str, dest: dict, groups: dict, route: str = "",
                     order: Iterator[int] | None = None, sequence_group: tuple | None = None,
                     collect_strings: bool = False) -> None:
    if order is None:
        order = count()
    if isinstance(node, dict):
        for key, value in node.items():
            target = f"{route}/{key}"
            if isinstance(value, str) and key in _DATA_KEYS:
                _record(dest, value, f"{path} • {target.lstrip('/')}", f"case/{path}{target}", (), 2,
                        groups=groups, group=sequence_group or (path, "case", route),
                        position=(next(order), 0))
            elif isinstance(value, (dict, list)):
                if key in _ORDERED_TEXT_FIELDS:
                    group = (path, "case sequence", target)
                elif key in _DATA_KEYS:
                    group = sequence_group
                else:
                    group = None
                _case_candidates(value, path, dest, groups, target, order, group,
                                 isinstance(value, list) and key in _DATA_KEYS)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            identity = value.get("id", index) if isinstance(value, dict) else index
            child_route = f"{route}/{identity}"
            if collect_strings and isinstance(value, str):
                _record(dest, value, f"{path} • {child_route.lstrip('/')}", f"case/{path}{child_route}", (), 2,
                        groups=groups, group=sequence_group or (path, "case", route),
                        position=(next(order), 0))
            else:
                _case_candidates(value, path, dest, groups, child_route, order, sequence_group, collect_strings)


@dataclass(slots=True)
class Scan:
    version: str
    fingerprint: str
    entries: list[dict]
    _archive: _Archive
    _candidates: dict[str, _Candidate]
    _imports: dict[str, list[tuple[int, int, str]]]
    _context_groups: dict[tuple, list[_Candidate]] = field(default_factory=dict)
    _context_positions: dict[str, int] = field(default_factory=dict)
    _charge_catalog: list[dict] = field(default_factory=list)
    _plural_suffixes: dict = field(default_factory=dict)
    _inline_skeletons: set = field(default_factory=set)
    _static_inline_texts: set = field(default_factory=set)


def review_groups(scanned: Scan, entries: list[dict]) -> list[list[dict]]:
    """Group the supplied entries by their archive scope and sort each in source order."""
    groups = {}
    for index, entry in enumerate(entries):
        entry_id = entry["id"]
        candidate = scanned._candidates.get(entry_id)
        scope = candidate.group if candidate is not None else None
        if scope not in scanned._context_groups:
            scope = index
        position = scanned._context_positions.get(entry_id, 0)
        groups.setdefault(scope, []).append((position, entry))
    return [
        [entry for _, entry in sorted(group, key=lambda item: item[0])]
        for group in groups.values()
    ]


def batch_context(scanned: Scan, entries: list[dict], depth: int) -> list[dict]:
    """Return up to depth preceding and following original strings per entry."""
    if depth <= 0:
        return []
    result = []
    for entry in entries:
        key = entry["id"]
        offset = scanned._context_positions.get(key)
        if offset is None:
            continue
        group = scanned._context_groups[scanned._candidates[key].group]

        def neighbors(items, *, before):
            selected = []
            seen = {entry["source"]}
            for item in items:
                if item.source in seen:
                    continue
                seen.add(item.source)
                source = item.source
                limit = _NEIGHBOR_EXCERPT_LENGTH
                if len(source) > limit:
                    source = "…" + source[-limit:] if before else source[:limit] + "…"
                selected.append({"source": source, "context": item.context})
                if len(selected) == depth:
                    break
            return selected

        before = neighbors((group[i] for i in range(offset - 1, -1, -1)), before=True)
        after = neighbors((group[i] for i in range(offset + 1, len(group))), before=False)
        if before or after:
            result.append({"id": key, "before": list(reversed(before)), "after": after})
    return result


def scan(folder: str) -> Scan:
    """Read the installed archive and find display strings without modifying it."""
    path = _archive_path(folder)
    try:
        archive = _Archive(path)
        fingerprint = _fingerprint(path)
        candidates = {}
        groups = defaultdict(dict)
        imports = {}
        charge_catalog = []
        catalog_ambiguous = False
        role_groups = []
        suffix_signatures = {}
        inline_skeletons = set()
        inline_slot_evidence = defaultdict(set)
        deferred_inline = set()
        static_inline_texts = set()
        deferred_visible_lookup = []
        late_candidates = []
        with path.open("rb") as file:
            metadata = json.loads(archive.read(file, "package.json"))
            if metadata.get("name") != "attorney-adventure" or _HTML not in archive.files:
                raise ValueError("所选目录中的游戏包不是受支持的 Attorney Adventure。")
            if _FACADE in archive.files:
                raise ValueError("此游戏包已包含翻译。请先还原游戏原文件。")
            version = str(metadata["version"])
            for name in sorted(archive.files):
                if name.startswith(f"{_ASSETS}/") and name.endswith(".js") and not _VENDOR.match(name.rsplit("/", 1)[-1]):
                    script = archive.read(file, name)
                    found = _script_candidates(script, name, candidates, groups, suffix_signatures, late_candidates)
                    inline_root = _parse(script, name).root_node
                    aliases, _ = _jsx_imports(inline_root, script)
                    import visible_lookup
                    screen = _CHUNK.sub('', name.rsplit('/', 1)[-1])
                    if screen == 'index':
                        screen = 'Main game'
                    for field, node in visible_lookup.candidates(inline_root, script, _walk, _name, _literal, _scope, _jsx_parts, aliases):
                        value = _literal(node, script)
                        if value is not None:
                            deferred_visible_lookup.append((screen, field, value))
                    static, deferred = _inline_skeletons(inline_root, script, aliases)
                    for slot_key, evidence in inline_context.collect(inline_root, script, aliases, _walk, _jsx_parts, _literal, _name).items():
                        inline_slot_evidence[slot_key].update(evidence)
                    static_inline_texts.update(_static_inline_texts(inline_root, script, aliases))
                    inline_skeletons.update(static)
                    deferred_inline.update(deferred)
                    if b'defense_counsel:' in script and b'pd_attorney_sallis:' in script:
                        role_groups.extend(live_roles.extract(_parse(script, name).root_node, script, _walk, _name, _literal))
                    if b'possession_controlled_substance' in script and b'altNames' in script:
                        table = charge_patch.catalog(_parse(script, name).root_node, script, _walk, _name, _literal)
                        if table:
                            if charge_catalog or catalog_ambiguous:
                                charge_catalog, catalog_ambiguous = [], True
                            else:
                                charge_catalog = table
                    if found:
                        imports[name] = found
                elif name.startswith(f"{_BUILD}/data/cases/") and name.endswith(".json"):
                    data = json.loads(archive.read(file, name))
                    _case_candidates(data, Path(name).stem, candidates, groups)
        for item in charge_catalog:
            _record(candidates, item['name'], 'Charge catalog • name', 'renderer/charge catalog/name', (), 2,
                    preserve_existing=True)
        for index, texts in enumerate(role_groups):
            for position, source in enumerate(texts):
                _record(candidates, source, 'People panel • description', 'renderer/people panel/description', (), 2,
                        groups=groups, group=('people panel', index), position=(position, 0), preserve_existing=True)
        for tag, source in sorted(inline_skeletons):
            tokens = tuple(_PLACEHOLDER.findall(source))
            pair = (source, tokens)
            if pair in candidates:
                continue
            _record(candidates, source, 'Inline display • ' + tag, 'renderer/inline display', tokens, 2, preserve_existing=True)
            if pair in candidates:
                candidates[pair] = replace(candidates[pair], variable_types=('inline',) * len(tokens))
        for screen, field, value in late_candidates:
            _record(candidates, value[0], f'{screen} • visible data • {field}',
                    f'renderer/{screen}/visible data/{field}', value[1], 2, preserve_existing=True)
        for screen, field, value in deferred_visible_lookup:
            _record(candidates, value[0], f'{screen} • visible data • {field}',
                    f'renderer/{screen}/visible data/{field}', value[1], 2, preserve_existing=True)
        if not imports or not candidates:
            raise ValueError("当前游戏版本的界面结构与翻译工具不兼容。")
        if len({record[2] for matches in imports.values() for record in matches}) != 1:
            raise ValueError("游戏包使用了多个不兼容的界面运行库。")
        import versus_enums
        versus_enums.finalize(candidates)
        ordered = sorted(candidates.values(), key=lambda item: (-item.priority, item.context, item.source))
        entries = [candidate.entry() for candidate in ordered]
        for entry in entries:
            if entry['key'] == 'renderer/inline display':
                evidence = set().union(*(values for (tag, source), values in inline_slot_evidence.items()
                                         if source == entry['source']))
                description = inline_context.describe(evidence)
                if description:
                    entry['context'] += ' • ' + description
        selected = {entry["id"]: candidate for entry, candidate in zip(entries, ordered)}
        context_groups = {group: [sites[key] for key in sorted(sites)] for group, sites in groups.items()}
        offsets = {group: {(item.position, item.source, item.expanded): index for index, item in enumerate(sites)}
                   for group, sites in context_groups.items() if len(sites) > 1}
        context_positions = {
            key: offsets[item.group][item.position, item.source, item.expanded]
            for key, item in selected.items() if item.group in offsets
        }
        return Scan(version, fingerprint, entries, archive,
                    selected, imports, context_groups, context_positions, charge_catalog, suffix_signatures, inline_skeletons | deferred_inline, static_inline_texts)
    except (OSError, KeyError, TypeError, UnicodeError, struct.error, json.JSONDecodeError) as error:
        raise ValueError(f"无法扫描游戏包（{path.name}）：{error}") from error

_RENDERER = r"""
const exact = new Map(localization.whole);
const motionAliases = new Map();
for (const [source, translated] of exact) {
  if (source.length < 4 || !/^[A-Z]/.test(source)) continue;
  for (const alias of [source[0].toLowerCase() + source.slice(1), source.toLowerCase()]) {
    if (alias === source || exact.has(alias)) continue;
    if (motionAliases.has(alias) && motionAliases.get(alias) !== translated) motionAliases.set(alias, null);
    else if (!motionAliases.has(alias)) motionAliases.set(alias, translated);
  }
}
// Ri in the motion ruling trims argument text and removes terminal . / ;
// before lowercasing its first character. Restrict these aliases to that slot.
const motionArgumentAliases = new Map();
for (const [source, translation] of exact) {
  const trimmed = source.trim();
  const withoutPunctuation = trimmed.replace(/[.;]+$/, '');
  if (!withoutPunctuation || !/^[A-Z]/.test(withoutPunctuation)) continue;
  const alias = withoutPunctuation.charAt(0).toLowerCase() + withoutPunctuation.slice(1);
  const value = withoutPunctuation !== trimmed ? translation.trimEnd().replace(/[.;。；]+$/, '') : translation;
  if (motionArgumentAliases.has(alias) && motionArgumentAliases.get(alias) !== value) motionArgumentAliases.set(alias, null);
  else if (!motionArgumentAliases.has(alias)) motionArgumentAliases.set(alias, value);
}
const motionPhrases = [...exact.keys(), ...[...motionAliases].filter(([, v]) => v !== null).map(([k]) => k)]
  .filter(x => x.length >= 4).sort((a,b) => b.length - a.length);
const attrs = ["alt", "title", "placeholder", "aria-label", "aria-description", "aria-valuetext"];
const excluded = new Set(["script", "style", "textarea"]);
const fragment = Symbol.for("react.fragment");
const motion = Symbol.for("motionComponentSymbol");
const head = new Map();
const tail = new Map();
const middle = new Map();

for (const rule of localization.templates) {
  const [pieces] = rule;
  const first = pieces[0];
  const last = pieces.at(-1);
  const pivot = pieces.slice(1, -1).reduce((best, piece) => piece.length > best.length ? piece : best, "");
  const index = first.length >= 2 ? head : last.length >= 2 ? tail : middle;
  const key = index === head ? first.slice(0, 2) : index === tail ? last.slice(-2) : pivot;
  if (!index.has(key)) index.set(key, []);
  index.get(key).push(rule);
}

function match(value, rule, depth) {
  const [pieces, target] = rule;
  const first = pieces[0];
  const last = pieces.at(-1);
  if (!value.startsWith(first) || !value.endsWith(last)) return;
  const limit = value.length - last.length;
  let cursor = first.length;
  if (limit < cursor) return;
  const values = [];
  for (const following of pieces.slice(1, -1)) {
    let end = value.indexOf(following, cursor);
    // Motion remarks contain several adjacent, space-separated phrases. Prefer
    // a known complete component so spaces inside it do not split a slot.
    if (first === 'Granted. ' && pieces[1] === ' lies here: ' && following === ' ') {
      const known = motionPhrases.find(part => value.startsWith(part, cursor) &&
        value.startsWith(following, cursor + part.length));
      if (known) end = cursor + known.length;
      else if (value.startsWith('Counsel answers that ', cursor)) {
        const sentenceEnd = value.indexOf('. ', cursor);
        if (sentenceEnd >= 0) end = sentenceEnd + 1;
      }
    }
    if (end < cursor || end + following.length > limit) return;
    values.push(value.slice(cursor, end));
    cursor = end + following.length;
  }
  values.push(value.slice(cursor, limit));
  const pluralSuffixes = rule[5] || [];
  if (pluralSuffixes.some(index => !['', 's'].includes(values[index]))) return;
  const types = rule[4] || [];
  const validators = {
    number: /^\d+(?:[,.]\d+)*%?$/,
    money: /^\$\s*\d+(?:,\d{3})*(?:\.\d+)?$/,
    date: /^(?:\d{4}-\d{2}-\d{2}|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4})$/i,
    name: /^[A-Z][a-z]+(?: [A-Z][a-z]+)+$/
  };
  if (types.length && (types.length !== values.length || types.some((type, i) =>
      !validators[type] || !validators[type].test(values[i])))) return;
  // These unit suffixes describe a numeric count, not arbitrary prose.
  if (pieces.length === 2 && first === "" && /^ (?:days?|months?|items?|grams?)$/i.test(last)
      && !/^[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?$/.test(values[0])) return;
  if (pieces.length === 2 && first === '' && /^ (?:witness(?:es)? )?still to book\.$/.test(last)
      && !/^\d+$/.test(values[0])) return;
  if (pieces.length === 2 && first === 'Due in ' && /^ days?$/.test(last)
      && !/^\d+$/.test(values[0])) return;
  if (pieces.length === 3 && first === 'Standard range on this conviction is '
      && pieces[1] === ' to ' && last === ' months.' && !values.every(v => /^\d+$/.test(v))) return;
  if (pieces.length === 2 && first === 'Completed ' && last === ''
      && !/^\d{4}(?:-\d{2}-\d{2}| \d{2} \d{2})$/.test(values[0])) return;
  if (pieces.length === 2 && first === "" && /^ (?:more referrals? (?:is|are) waiting\.|hours? of today’s schedule (?:is|are) still unallocated\.)$/.test(last)
      && !/^(?:\d+|AATCOUNTVALUE)$/.test(values[0])) return;
  // Short, unanchored patterns (such as "{0} for {1}") otherwise
  // consume unrelated sentences containing the same common connector.
  if (!first.trim() && !last.trim() && pieces.slice(1, -1).join("").trim().length < 8
      && values.some(part => part.length > 40 || /[.!?\n]/.test(part))) return;
  return target.map(part => {
    if (typeof part !== "number") return part;
    const captured = values[part];
    if (typeof __aatDate === 'function') {
      const date = __aatDate(captured);
      if (date !== captured) return date;
    }
    const motionContext = first === 'Granted. ' || first.startsWith('Denied. ') || first === 'Counsel answers that ';
    const motionArgument = first === 'Denied. ' && part === 2 &&
      pieces[1] === ' does not reach ' && pieces[2] === ': counsel contends ' &&
      pieces[3] === ', and nothing in ';
    let known = first === 'Objection — ' && last === '.' ? versusExact(captured) :
      (exact.get(captured) ?? (motionArgument ? motionArgumentAliases.get(captured) :
        (motionContext ? motionAliases.get(captured) : undefined)));
    if (motionContext && !motionArgument && known == null && captured.trim() !== captured) {
      const trimmed = captured.trim();
      const translation = exact.get(trimmed) ?? motionAliases.get(trimmed);
      if (translation != null) {
        const start = captured.indexOf(trimmed);
        known = captured.slice(0, start) + translation + captured.slice(start + trimmed.length);
      }
    }
    if (known != null) return known;
    if (motionArgument && motionArgumentAliases.has(captured) && motionArgumentAliases.get(captured) === null) return captured;
    if (depth < 3 && captured.length < value.length && /[A-Za-z]{2}/.test(captured)) {
      return template(captured, 1, depth + 1);
    }
    return captured;
  }).join("");
}

function template(value, mode, depth = 0, multilineOnly = false) {
  if (value.length < 3 || value.length > 30000) return value;
  const sets = [head.get(value.slice(0, 2)), tail.get(value.slice(-2))];
  for (const [pivot, rules] of middle) {
    if (value.includes(pivot)) sets.push(rules);
  }
  let best = null;
  for (const rules of sets) {
    if (!rules) continue;
    for (const rule of rules) {
      if (best !== null && rule[3] >= best.rank) break;
      if (!(rule[2] & mode)) continue;
      if (multilineOnly && !rule[0].some(piece => /[\r\n]/.test(piece))) continue;
      // Nested matching requires meaningful fixed text to avoid broad captures.
      if (depth && rule[0].join("").trim().length < 4) continue;
      const result = match(value, rule, depth);
      if (result !== undefined) {
        best = {rank: rule[3], result};
        break;
      }
    }
  }
  return best === null ? value : best.result;
}

export function localize(value) {
  if (typeof value !== "string") return value;
  const whole = exact.get(value);
  if (whole !== undefined) return whole;
  const trimmed = value.trim();
  if (trimmed !== value && exact.has(trimmed)) {
    const index = value.indexOf(trimmed);
    return value.slice(0, index) + exact.get(trimmed) + value.slice(index + trimmed.length);
  }
  if (!/[\r\n]/.test(value)) {
    // A generated witness count may be appended to an otherwise independent
    // description and followed by a case number. Never capture that prefix.
    const ending = /^(.*?)(\d+ (?:witness(?:es)? )?still to book\.)(\s*\([A-Z]{1,8}-\d{4}-\d+\))?$/.exec(value);
    if (ending && (!ending[1] || /[.!?]\s+$/.test(ending[1]))) {
      const sentence = template(ending[2], 1);
      if (sentence !== ending[2]) return localize(ending[1]) + sentence + (ending[3] || '');
    }
    const complete = template(value, 1);
    if (complete !== value) return complete;
    for (const separator of [' · ', ' + ']) {
      if (value.includes(separator)) {
        const combined = versusList(value, separator);
        if (combined !== value) return combined;
      }
    }
    return value;
  }
  const complete = template(value, 1, 0, true);
  if (complete !== value) return complete;
  return value.split(/(\r\n|\r|\n)/).map(line => {
    if (!line || /^[\r\n]+$/.test(line)) return line;
    const parts = /^(\s*)([\s\S]*?)(\s*)$/.exec(line);
    const text = parts[2];
    if (!text) return line;
    return parts[1] + localize(text) + parts[3];
  }).join("");
}

function isText(value) {
  return typeof value === "string" || typeof value === "number";
}

const inlineRules = new Map(localization.inlineRules || []);
const inlineSkeletons = new Set((localization.inlineSkeletons || []).map(x => JSON.stringify(x)));
const timelineRules = new Map(localization.timelineRules || []);
const calendarCategories = new Map(localization.calendarCategories || []);
function inlineChildren(tag, props) {
  if (!['p','span','li','h1','h2','h3','h4','h5','h6'].includes(tag) || !Array.isArray(props.children)
      || props.hidden || props['aria-hidden'] === true || props['aria-hidden'] === 'true'
      || props.style?.display === 'none' || props.style?.visibility === 'hidden'
      || /(?:^|\s)(?:hidden|invisible|sr-only)(?:\s|$)/.test(props.className || '')
      || Object.keys(props).some(k => /^on[A-Z]/.test(k))) return;
  const slots = [], pieces = [];
  for (const child of props.children) {
    if (typeof child === 'string') { pieces.push(child); continue; }
    if (!child || !['strong','em','b','i','span'].includes(child.type) || !child.props
        || child.props.hidden || child.props['aria-hidden'] === true || child.props['aria-hidden'] === 'true'
        || child.props.style?.display === 'none' || child.props.style?.visibility === 'hidden'
        || /(?:^|\s)(?:hidden|invisible|sr-only)(?:\s|$)/.test(child.props.className || '')
        || !isText(child.props.children)
        || Object.keys(child.props).some(k => /^on[A-Z]/.test(k))) return;
    pieces.push('{' + slots.length + '}'); slots.push(child);
  }
  if (!slots.length || slots.length > 4) return;
  const source = pieces.join('');
  if (!inlineSkeletons.has(JSON.stringify([tag, source]))) return;
  if (typeof observeInline === 'function') observeInline(source, tag);
  const translation = inlineRules.get(source);
  if (typeof translation !== 'string') {
    if (typeof captureAllowed === 'undefined') return renderChildren(props.children);
    const previous = captureAllowed;
    captureAllowed = false;
    try { return renderChildren(props.children); }
    finally { captureAllowed = previous; }
  }
  const tokens = translation.match(/\{\d+\}/g) || [];
  if (tokens.length !== slots.length || slots.some((_,i) => tokens.filter(x => x === '{'+i+'}').length !== 1)) return;
  return translation.split(/(\{\d+\})/).filter(Boolean).map(part => /^\{\d+\}$/.test(part) ? slots[Number(part.slice(1,-1))] : part);
}

function renderChildren(children) {
  if (!Array.isArray(children)) return localize(children);
  // Keep a multiword focus label intact while matching the surrounding layout.
  if (children.length === 5 && children[0] === 'Focus ' && typeof children[1] === 'string'
      && children[2] === ' ' && typeof children[3] === 'number' && children[4] === '%') {
    const marker = 'AATFOCUSLABEL';
    const source = 'Focus ' + marker + ' ' + children[3] + '%';
    const result = template(source, 2);
    if (result !== source && result.includes(marker))
      return result.replace(marker, () => localize(children[1]));
  }
  if (children.length === 2 && typeof children[0] === 'string' && /^[A-Z]{1,8}-\d{4}-\d+$/.test(children[0])
      && typeof children[1] === 'string' && children[1].startsWith(' - ')) {
    const tail = children[1].slice(3);
    if (exact.has(tail)) return [children[0], ' - ' + exact.get(tail)];
  }
  // Preserve the strong number element in the end-of-day confirmation.
  if (children.length === 6 && children[0]?.type === 'strong' && /^\d+$/.test(String(children[0]?.props?.children))
      && children[1] === ' hour' && (children[2] === '' || children[2] === 's')
      && children[3] === ' of today’s schedule ' && (children[4] === 'is' || children[4] === 'are')
      && children[5] === ' still unallocated.') {
    const marker = 'AATCOUNTVALUE';
    const original = marker + children.slice(1).join('');
    const result = template(original, 1);
    const parts = result.split(marker);
    if (result !== original && parts.length === 2) return [parts[0], children[0], parts[1]];
  }
  let changed = false;
  const replacement = [];
  for (let index = 0; index < children.length; index += 1) {
    const child = children[index];
    if (isText(child) && isText(children[index + 1])) {
      const start = index;
      while (isText(children[index + 1])) index += 1;
      const group = children.slice(start, index + 1);
      const original = group.join("");
      const translated = exact.get(original) ?? template(original, 2, 0, /[\r\n]/.test(original));
      if (translated !== original) {
        replacement.push(translated, ...group.slice(1).map(() => ""));
        changed = true;
        continue;
      }
      for (const part of group) {
        const localized = localize(part);
        changed ||= localized !== part;
        replacement.push(localized);
      }
      continue;
    }
    const translated = Array.isArray(child) ? renderChildren(child) : localize(child);
    changed ||= translated !== child;
    replacement.push(translated);
  }
  return changed ? replacement : children;
}

function renderProps(type, props) {
  if (!props) return props;
  const tag = typeof type === "string" ? type : type?.[motion];
  if (typeof tag !== "string" && type !== fragment) return props;
  let candidate = props;
  for (const attr of attrs) {
    const original = props[attr];
    const translated = localize(original);
    if (translated !== original) candidate = {...candidate, [attr]: translated};
  }
  if (excluded.has(tag) || (props.contentEditable && props.contentEditable !== "false")) return candidate;
  const original = props.children;
  const classes = typeof props.className === 'string' ? props.className.split(/\s+/) : [];
  if (tag === 'span' && classes.includes('rounded-full') && classes.includes('text-xs')
      && classes.includes('bg-[color:var(--color-bg-tertiary)]')
      && classes.includes('text-[color:var(--color-text-primary)]')
      && (original === 'other' || original === 'court') && calendarCategories.has(original))
    return {...candidate, children: calendarCategories.get(original)};
  if (classes.includes('timeline-meta-item') && Array.isArray(original)) {
    const translated = timelineRules.get('Court record');
    if (translated && original.includes('COURT_RECORD'))
      return {...candidate, children: original.map(x => x === 'COURT_RECORD' ? translated : x)};
  }
  if (tag === 'span' && /(?:^|\s)timeline-entry-icon(?:\s|$)/.test(props.className || '') && typeof original === 'string') {
    const icons = {pin:'📌', gavel:'⚖', calendar:'📅', document:'📄', file:'📄',
      clock:'◷', check:'✓', warning:'⚠', alert:'⚠', arrest:'⛓', courthouse:'🏛',
      forensic:'🔬', handshake:'🤝', question:'?', scales:'⚖', search:'🔍', witness:'👤'};
    if (Object.hasOwn(icons, original)) return {...candidate, children: icons[original]};
  }
  // Commas and semicolons are only list separators at these verified display
  // sites; elsewhere they may be part of names, addresses or prose.
  const commaList = typeof original === 'string' && original.includes(', ') &&
    ((tag === 'div' && classes.includes('trialview-modal__charges')) ||
     (tag === 'p' && props.className === 'text-slate-200'));
  const semiList = tag === 'p' && classes.includes('court-appearance-planner__eyebrow') &&
    Array.isArray(original) && original.some(part => typeof part === 'string' && part.includes('; '));
  let localized;
  if ((commaList || semiList) && typeof captureAllowed !== 'undefined') {
    // Capture the verified components below, never the joined header or case ID.
    const previous = captureAllowed;
    captureAllowed = false;
    try { localized = inlineChildren(tag, props) ?? renderChildren(original); }
    finally { captureAllowed = previous; }
  } else {
    localized = inlineChildren(tag, props) ?? renderChildren(original);
  }
  if (commaList && localized === original) {
    const value = versusList(original, ', ');
    if (value !== original) localized = value;
    if (typeof observeCombined === 'function' && typeof captureAllowed !== 'undefined' && captureAllowed)
      observeCombined(original, value, tag, [', ']);
  }
  if (semiList && localized === original) {
    const values = original.map(part => typeof part === 'string' && part.includes('; ') ? versusList(part, '; ') : part);
    if (values.some((part, index) => part !== original[index])) localized = values;
    if (typeof observeCombined === 'function' && typeof captureAllowed !== 'undefined' && captureAllowed)
      original.forEach((part, index) => observeCombined(part, values[index], tag, ['; ']));
  }
  if (tag === 'p' && typeof original === 'string') {
    const outcome = versusOutcome(original);
    if (outcome !== original) localized = outcome;
  }
  if (tag === 'li' && Array.isArray(original)) {
    const outcome = original.map(part => typeof part === 'string' ? versusOutcome(part) : part);
    if (outcome.some((part, index) => part !== original[index])) localized = outcome;
  }
  if (tag === 'p' && classes.includes('text-sm') && classes.includes('text-[var(--color-text-primary)]')
      && classes.includes('leading-relaxed') && classes.includes('mb-4') && typeof original === 'string') {
    const statement = versusStatement(original);
    if (statement !== original) localized = statement;
  }
  if (classes.includes('task-item-category') && Array.isArray(original)) {
    const names = {INVESTIGATION:'Investigation', DISCOVERY:'Discovery', ADMINISTRATIVE:'Administrative'};
    localized = original.map(child => typeof child === 'string' && Object.hasOwn(names, child) && exact.has(names[child])
      ? exact.get(names[child]) : child);
  }
  if (classes.includes('task-item-title') && typeof original === 'string' && !exact.has(original)) {
    const task = /^(Review and disclose|Review): ([\s\S]+)$/.exec(original);
    if (task) {
      let evidence = exact.get(task[2]);
      const truncated = /^(.*?)(\.\.\.|…)$/.exec(task[2]);
      if (evidence === undefined && truncated && truncated[1].length >= 25) {
        const matches = new Set();
        for (const [source, translation] of exact) {
          if (source.startsWith(truncated[1])) matches.add(translation);
          if (matches.size > 1) break;
        }
        if (matches.size === 1) evidence = [...matches][0] + truncated[2];
      }
      const selected = (head.get('Re') || []).find(rule => rule[0].length === 2 && rule[0][0] === task[1] + ': ' && rule[0][1] === '');
      const marker = 'AATEVIDENCEMARKER';
      const translated = selected && match(task[1] + ': ' + marker, selected, 0);
      if (translated && translated.includes(marker))
        localized = translated.replace(marker, () => evidence ?? task[2]);
      else if (exact.has(task[1]))
        localized = exact.get(task[1]) + ': ' + (evidence ?? task[2]);
    }
  }
  if (classes.includes('timeline-entry-title') && typeof original === 'string' && original.startsWith('Planner: ')) {
    const rule = timelineRules.get('Planner: {0}');
    if (rule && localize(original) === original) localized = rule.replace('{0}', () => localize(original.slice(9)));
  }
  const calendarDescription = tag === 'div' && classes.includes('text-xs') && classes.includes('text-[color:var(--color-text-secondary)]');
  if ((classes.includes('timeline-entry-description') || calendarDescription) && typeof localized === 'string') {
    localized = localized.replace(/(?<![A-Za-z0-9])(\d+ (?:witness(?:es)? )?still to book)[.。]/g,
      (whole, sentence) => { const result = template(sentence + '.', 1); return result === sentence + '.' ? whole : result; });
    const rule = timelineRules.get('Updated {0}');
    if (rule) localized = localized.replace(/\bUpdated (\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?Z)?)(?![\w-])/g,
      (_, date) => rule.replace('{0}', () => date));
  }
  if (tag === 'li' && Array.isArray(original) && Array.isArray(localized)
      && original.some(part => typeof part === 'string' && part.startsWith('To convict, each of the following must be proved beyond a reasonable doubt: '))) {
    const parts = localized.map(part => typeof part === 'string' ? juryElements(part) : part);
    if (parts.some((part, index) => part !== localized[index])) localized = parts;
  }
  if (['p','span','div','li','h1','h2','h3','h4','h5','h6'].includes(tag)
      && !['textbox','searchbox','combobox'].includes(props.role)
      && !Object.keys(props).some(key => /^on[A-Z]/.test(key))) {
    if (typeof localized === 'string') localized = quotedDisplay(localized);
    else if (Array.isArray(localized)) {
      const parts = localized.map(part => typeof part === 'string' ? quotedDisplay(part) : part);
      if (parts.some((part, index) => part !== localized[index])) localized = parts;
    }
  }
  if (localized !== original) {
    if (tag === "option" && props.value == null) {
      if (typeof original === "string") {
        candidate = {...candidate, value: original};
      } else if (Array.isArray(original) && original.every(isText)) {
        candidate = {...candidate, value: original.join("")};
      } else {
        localized = original;
      }
    }
    if (localized !== original) candidate = {...candidate, children: localized};
  }
  return candidate;
}

function translated(factory) {
  return function (type, props, key) {
    return factory(type, renderProps(type, props), key);
  };
}

export const j = {...originalRuntime, jsx: translated(originalRuntime.jsx), jsxs: translated(originalRuntime.jsxs)};
export {versusEnum};
"""


def _localization(import_path: str, translated: list[tuple[_Candidate, str]], *, observations=None, catalog=None, target='en', plural_suffixes=None, inline_skeletons=(), static_inline_texts=()) -> bytes:
    import versus_outcome
    whole = {}
    patterns = []
    inline_rules = {}
    timeline_rules = {}
    calendar_categories = {}
    versus_rules = {}
    versus_enums = {}
    inline_sources = {source for _, source in inline_skeletons}
    line_aliases = {}
    for item, value in translated:
        enum_prefix = 'renderer/VersusApp/visible enum/'
        if item.key.startswith(enum_prefix):
            versus_enums[item.key[len(enum_prefix):] + '\0' + item.source] = value
            continue
        if item.source in (*versus_outcome.VERDICTS, versus_outcome.APPEAL):
            versus_rules[item.source] = value
        if item.source in {'The State charges {0} with {1} in {2}. The defendant has entered a plea of not guilty and the matter is set for trial.',
                           'The State relies principally on {0}.', '{0} and {1}'}:
            versus_rules[item.source] = value
        if item.key == 'renderer/VersusApp/generated case file':
            continue
        if item.source in {'other', 'court'}:
            calendar_categories[item.source] = value
        if item.key == 'renderer/calendar category':
            continue
        if item.source in {'Court record', 'Planner: {0}', 'Updated {0}'}:
            timeline_rules[item.source] = value
        if item.key == 'renderer/timeline display':
            continue
        if item.variable_types and all(x == 'inline' for x in item.variable_types):
            inline_rules[item.source] = value
            continue
        if item.source in inline_sources and item.expanded and item.source not in inline_rules:
            inline_rules[item.source] = value
        if item.expanded:
            pieces = _PLACEHOLDER.split(item.source)
            tokens = re.split(r"(\{\d+\})", value)
            rendered = [int(part[1:-1]) if _PLACEHOLDER.fullmatch(part) else part for part in tokens]
            slots = (plural_suffixes or {}).get(item.source) or ()
            if not target.lower().startswith('zh'):
                slots = ()
            if slots:
                rendered = ['' if isinstance(part, int) and part in slots else part for part in rendered]
            patterns.append((pieces, rendered, item.modes, item.variable_types, slots))
        else:
            whole[item.source] = value
            if item.source != item.source.strip():
                whole.setdefault(item.source.strip(), value.strip())
            if "\n" in item.source:
                original_lines = item.source.splitlines()
                translated_lines = value.splitlines()
                if len(original_lines) == len(translated_lines):
                    for original, replacement in zip(original_lines, translated_lines):
                        if len(original.strip()) >= 12 and _WORD.search(original) and replacement.strip():
                            previous = line_aliases.setdefault(original, replacement)
                            if previous != replacement:
                                line_aliases[original] = ""
    for original, replacement in line_aliases.items():
        if replacement:
            whole.setdefault(original, replacement)
    patterns.sort(key=lambda rule: (-sum(len(fragment) for fragment in rule[0]), len(rule[0])))
    patterns = [(rule[0], rule[1], rule[2], rank, rule[3], rule[4]) for rank, rule in enumerate(patterns)]
    renderer = (
        f'import {{j as originalRuntime}} from {json.dumps(import_path)};\n'
        f'export * from {json.dumps(import_path)};\n'
    ).encode("utf-8")
    import jury_elements
    payload = {"whole": list(whole.items()), "templates": patterns, "inlineRules": list(inline_rules.items()), "inlineSkeletons": list(inline_skeletons), "timelineRules": list(timeline_rules.items()), "calendarCategories": list(calendar_categories.items()), "versusRules": list(versus_rules.items()), "versusEnums": list(versus_enums.items()), "juryElementRules": jury_elements.aliases(translated)}
    body = _RENDERER
    import versus_display
    import versus_enums as versus_enums_module
    import quoted_display
    body = jury_elements.RENDERER + quoted_display.RENDERER + versus_enums_module.RENDERER + versus_display.RENDERER + versus_outcome.RENDERER + body
    if target.lower().startswith('zh'):
        import live_extra
        body = live_extra.DATE_RENDERER + body
        body = body.replace('  const whole = exact.get(value);', '  const date = __aatDate(value);\n  if (date !== value) return date;\n  const court = __aatCourtToday(value);\n  if (court !== value) return court;\n  const whole = exact.get(value);', 1)
    if observations is not None:
        payload['staticInlineTexts'] = sorted(static_inline_texts)
        payload['staticCombinedTexts'] = sorted({item.source for item in observations
                                                  if not item.expanded and not item.key.startswith('runtime/')})
        payload['staticInlineTemplates'] = sorted({item.source for item in observations
                                                   if item.expanded and not item.key.startswith('runtime/')
                                                   and 'inline' not in item.variable_types})
        translated_ids = {item.entry()["id"] for item, _ in translated}
        payload["translatedSources"] = [item.source for item, _ in translated if not item.expanded]
        payload["observations"] = sorted(
            [(item.source, _PLACEHOLDER.split(item.source), item.entry()["id"] in translated_ids, item.variable_types)
             for item in observations if item.expanded],
            key=lambda item: -sum(map(len, item[1])))
        body = body.replace('export function localize(value) {', 'function localizeCore(value) {')
        body = body.replace('function isText(value) {',
            'export function localize(value) { const result = localizeCore(value); if (captureAllowed) observe(value, result, captureContext); return result; }\nfunction isText(value) {')
        body = body.replace('function renderProps(type, props) {', 'function renderPropsCore(type, props) {')
        body = body.replace('function translated(factory) {', r'''function renderProps(type, props) {
  const oldAllowed = captureAllowed, oldContext = captureContext;
  captureAllowed = !(["input", "textarea", "select", "button", "a"].includes(type) || props?.contentEditable
    || props?.hidden || props?.['aria-hidden'] === true || props?.['aria-hidden'] === 'true'
    || props?.style?.display === 'none' || props?.style?.visibility === 'hidden'
    || /(?:^|\s)(?:hidden|invisible|sr-only)(?:\s|$)/.test(props?.className || '')
    || Object.keys(props || {}).some(k => /^on[A-Z]/.test(k)));
  captureContext = typeof type === "string" && /^[a-z][a-z0-9-]{0,31}$/i.test(type) ? type : undefined;
  try { return renderPropsCore(type, props); } finally { captureAllowed = oldAllowed; captureContext = oldContext; }
}
function translated(factory) {''')
        body = body.replace('      if (translated !== original) {',
            '      if (captureAllowed && translated !== original) observe(original, translated, captureContext);\n      if (translated !== original) {', 1)
        body = body.replace('      for (const part of group) {', '''      if (captureAllowed && group.every(part => localizeCore(part) === part)) {
        observe(original, original, captureContext);
        replacement.push(...group);
        continue;
      }
      for (const part of group) {''', 1)
        body = runtime_patch.RENDERER + body
    body += '\nexport function searchLocalize(value) { return ' + ('localizeCore(value)' if observations is not None else 'localize(value)') + '; }\n'
    body += glossary_patch.javascript(target)
    if catalog:
        import charge_ui
        by_source = defaultdict(set)
        for item, value in translated:
            if not item.expanded:
                by_source[item.source].add(value.strip())
        options = [{**item, 'translation': next(iter(by_source[item['name']])) if len(by_source[item['name']]) == 1 else ''} for item in catalog]
        body += charge_ui.javascript(options, target)
    return renderer + b"const localization = " + _json_bytes(payload) + b";\n" + body.encode("utf-8")


def _fallback_fonts(locale: str) -> str:
    base, *parts = locale.lower().split("-")
    if base == "zh":
        traditional = any(part in {"hant", "tw", "hk", "mo"} for part in parts)
        return '"Microsoft JhengHei", "PMingLiU"' if traditional else '"Microsoft YaHei", "SimHei"'
    fallbacks = {
        "ja": '"Yu Gothic", "Meiryo"',
        "ko": '"Malgun Gothic", "Gulim"',
        "th": '"Leelawadee UI", "Tahoma"',
        "hi": '"Nirmala UI", "Mangal"',
        "bn": '"Nirmala UI", "Vrinda"',
        "ar": '"Segoe UI", "Tahoma"',
        "fa": '"Segoe UI", "Tahoma"',
        "he": '"Segoe UI", "Tahoma"',
        "ur": '"Urdu Typesetting", "Segoe UI"',
    }
    return fallbacks.get(base, "")


def _add_fonts(stylesheet: str, fonts: str, *, html: bool = False) -> str:
    def augment(match: re.Match) -> str:
        families = match["family"]
        parts = families.split(",")
        for position, family in enumerate(parts):
            if family.strip().lower() in _GENERIC_FONTS:
                parts.insert(position, f" {fonts}")
                if not family.startswith(" "):
                    parts[position + 1] = " " + family
                name_end = match.start("family") - match.start()
                return match[0][:name_end] + ",".join(parts).lstrip() if position == 0 else match[0][:name_end] + ",".join(parts)
        return match[0]

    if html:
        def augment_html(match: re.Match) -> str:
            if match.group("script") is not None:
                return match.group("script")
            return match.group("open") + _add_fonts(match.group("css"), fonts, html=False) + match.group("close")

        return _HTML_FONT_BLOCKS.sub(augment_html, stylesheet)
    return _FONT_DECLARATION.sub(augment, stylesheet)


def _prepare_translations(scanned: Scan, translations: dict[str, str]) -> list[tuple[_Candidate, str]]:
    prepared = []
    for key, item in scanned._candidates.items():
        translated = translations.get(key)
        if translated is None:
            continue
        if not isinstance(translated, str):
            raise ValueError(f"译文格式无效（{item.context}）。")
        if not translated.strip() or translated.strip() == item.source.strip():
            continue
        if Counter(_PLACEHOLDER.findall(translated)) != Counter(_PLACEHOLDER.findall(item.source)):
            raise ValueError(f"译文中的占位符与原文不一致（{item.context}）。")
        start = len(item.source) - len(item.source.lstrip())
        end = len(item.source) - len(item.source.rstrip())
        whitespace = item.source[-end:] if end else ""
        prepared.append((item, item.source[:start] + translated.strip() + whitespace))
    return prepared


def _tutorial_dom_text(data: bytes, name: str) -> bytes:
    """Localize the tutorial's imperative callout text without changing its data."""
    if not re.fullmatch(r"InteractiveTutorial-[\w-]+\.js", name.rsplit("/", 1)[-1]):
        return data
    root = _parse(data, name).root_node
    identifiers = {_name(node, data) for node in _walk(root) if node.type == "identifier"}
    alias = "__attorneyLocalize"
    while alias in identifiers:
        alias += "_"
    edits = []
    for node in _walk(root):
        if node.type != "assignment_expression":
            continue
        left = node.child_by_field_name("left")
        right = node.child_by_field_name("right")
        if (left is None or right is None or left.type != "member_expression"
                or _name(left.child_by_field_name("property"), data) != "textContent"):
            continue
        owner = left.child_by_field_name("object")
        if (owner is None or owner.type != "member_expression"
                or _name(owner.child_by_field_name("property"), data) != "current"):
            continue
        edits.append((right.start_byte, right.end_byte))
    if not edits:
        return data
    for start, end in sorted(edits, reverse=True):
        data = data[:start] + alias.encode() + b"(" + data[start:end] + b")" + data[end:]
    return (f'import {{localize as {alias}}} from "./{_FACADE_NAME}";\n'.encode() + data)


def build(scanned: Scan, translations: dict[str, str], target: str, output: str, *, collect_runtime: bool = False) -> int:
    """Create a validated new ASAR containing the translated presentation layer."""
    if not isinstance(target, str) or not _LOCALE.fullmatch(target):
        raise ValueError("目标语言代码无效。")
    archive = scanned._archive
    destination = Path(output)
    if destination.resolve() == archive.path.resolve() or destination.exists():
        raise ValueError("翻译包的输出位置必须是尚不存在的文件。")
    replacements = {}
    prepared = _prepare_translations(scanned, translations)
    if not prepared:
        raise ValueError("没有可应用到游戏包的译文。")
    try:
        if _fingerprint(archive.path) != scanned.fingerprint:
            raise ValueError("游戏包在扫描后已发生改变。请重新扫描。")
        vendor = next(iter(scanned._imports.values()))[0][2]
        facade = _localization(vendor, prepared, observations=list(scanned._candidates.values()) if collect_runtime else None,
                               catalog=scanned._charge_catalog, target=target, plural_suffixes=scanned._plural_suffixes,
                               inline_skeletons=scanned._inline_skeletons, static_inline_texts=scanned._static_inline_texts)
        _parse(facade, _FACADE)
        replacements[_FACADE] = facade
        fonts = _fallback_fonts(target)
        with archive.path.open("rb") as file:
            if collect_runtime:
                main, preload = runtime_patch.patches(archive.read(file, 'electron-main.js'), archive.read(file, 'preload.js'), scanned.fingerprint, target)
                _parse(main, 'electron-main.js')
                _parse(preload, 'preload.js')
                replacements['electron-main.js'] = main
                replacements['preload.js'] = preload
            for name, matches in scanned._imports.items():
                data = archive.read(file, name)
                aliases, _ = _jsx_imports(_parse(data, name).root_node, data)
                for start, end, _ in sorted(matches, reverse=True):
                    data = data[:start] + json.dumps(f"./{_FACADE_NAME}").encode("ascii") + data[end:]
                if scanned._charge_catalog:
                    try:
                        data = charge_patch.patch(data, name, _parse, _walk, _name, _raw,
                                                  lambda root, source: (aliases, []), _jsx_parts, _FACADE_NAME)
                    except ValueError:
                        pass  # Unknown game structure: retain the original charge control.
                import search_patch
                data = search_patch.patch(data, name, _FACADE_NAME)
                import trial_input
                data = trial_input.patch(data, name, target)
                import versus_enums
                data = versus_enums.patch(data, name)
                data = glossary_patch.patch(data, name, _FACADE_NAME)
                data = _tutorial_dom_text(data, name)
                _parse(data, name)
                replacements[name] = data
            html = archive.read(file, _HTML)
            direction = b' dir="rtl"' if target.lower().split("-")[0] in {"ar", "fa", "he", "ur", "ps", "dv", "yi"} else b""
            html, count = _ORIGINAL_ATTRIBUTE.subn(
                lambda match: match[1] + match[2] + target.encode("ascii") + match[2] + direction,
                html, count=1)
            if count != 1:
                raise ValueError("找不到用于设置游戏界面语言的 HTML 标记。")
            if fonts:
                html = _add_fonts(html.decode("utf-8"), fonts, html=True).encode("utf-8")
                for name in archive.files:
                    if name.startswith(f"{_ASSETS}/") and name.endswith(".css"):
                        original = archive.read(file, name)
                        styled = _add_fonts(original.decode("utf-8"), fonts, html=False).encode("utf-8")
                        if styled != original:
                            replacements[name] = styled
            replacements[_HTML] = html
            for name, data in tuple(replacements.items()):
                twin = f"{name}.gz"
                if twin in archive.files:
                    replacements[twin] = gzip.compress(data, mtime=0)
                    if gzip.decompress(replacements[twin]) != data:
                        raise ValueError(f"游戏包压缩文件校验失败（{twin}）。")
        _copy_archive(archive, destination, replacements)
        return len(prepared)
    except (OSError, KeyError, TypeError, UnicodeError, struct.error, json.JSONDecodeError) as error:
        raise ValueError(f"无法生成翻译游戏包：{error}") from error
