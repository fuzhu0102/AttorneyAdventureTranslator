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
import field_semantics
import action_semantics
import slot_semantics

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
    if path.is_file() and (path.name.lower() == "app.asar" or
                           re.fullmatch(r"app\.asar\.[0-9a-f]{64}\.bak", path.name)):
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
    # Offsets are local to the same source file, never part of translation IDs.
    branches: tuple[tuple[int, int], ...] = ()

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
            preserve_existing: bool = False, branches: tuple[tuple[int, int], ...] = ()) -> None:
    vote_unit = key == 'renderer/TrialView/anticipated jury vote' and source == '{0} G' and expanded == ('{0}',)
    if not _natural(source, visible=priority >= 2) and not vote_unit and not (key == 'renderer/Main game/communication duration' and source == '{0} ({1}h)' and expanded == ('{0}', '{1}')) and not (key == 'renderer/career/visible evidence tag' and re.fullmatch(r'[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+', source)):
        return
    if expanded:
        if len(expanded) > 8 or _PLACEHOLDER.findall(source) != list(expanded):
            return
        parts = _PLACEHOLDER.split(source)
        if (not vote_unit and key != 'renderer/Main game/communication duration' and not _WORD.search(' '.join(parts))) or any(not part for part in parts[1:-1]):
            return
        if (key != 'renderer/Main game/communication duration' and not parts[0].strip() and not parts[-1].strip() and not any(len(part.strip()) >= 3 for part in parts[1:-1])):
            return
    mode = 2 if sequence else 1
    candidate = _Candidate(source, context, key, expanded, -1 if preserve_existing else priority, mode, group, position,
                           branches=branches)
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


def _text_sequences(node: Node, data: bytes, aliases: set[str], *, observe=None) -> Iterator[tuple[str, tuple[str, ...]]]:
    names: list[str] = []
    pieces: list[str] = []
    expressions = []
    for item in node.named_children + [None]:
        if item is not None and item.type == "comment":
            continue
        if item is None or any(_jsx_parts(child, data, aliases) for child in _walk(item)):
            if names and len(pieces) > 1:
                source = "".join(pieces)
                if observe:
                    observe(source, tuple(expressions))
                yield source, tuple(names)
            pieces.clear()
            names.clear()
            expressions.clear()
            continue
        literal = _literal(item, data)
        if literal is not None and not literal[1]:
            pieces.append(literal[0])
        else:
            token = "{" + str(len(names)) + "}"
            names.append(token)
            expressions.append(item)
            pieces.append(token)


def _script_candidates(data: bytes, path: str, dest: dict, groups: dict, suffix_signatures=None, late_candidates=None,
                       *, root=None, observe=None, jsx=None, dynamic_dest=None, event_dest=None) -> list[tuple[int, int, str]]:
    if root is None:
        root = _parse(data, path).root_node
    if suffix_signatures is not None:
        for source, slots in plural_suffix.collect(root, data, _walk, _literal).items():
            if source in suffix_signatures and suffix_signatures[source] != slots:
                suffix_signatures[source] = None
            else:
                suffix_signatures.setdefault(source, slots)
    if jsx is not None:
        aliases, imports = jsx
    else:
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

    icon_components = set()
    for node in _walk(root):
        jsx = _jsx_parts(node, data, aliases)
        if jsx is None:
            continue
        tag, obj = jsx
        if tag.type != 'identifier' or obj.type != 'object':
            continue
        fields = {_name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                  for p in obj.named_children if p.type == 'pair'}
        icon = _literal(fields['name'], data) if fields.get('name') is not None else None
        size = _literal(fields['size'], data) if fields.get('size') is not None else None
        if (icon and not icon[1] and re.fullmatch(r'[a-z]+(?:-[a-z]+)+', icon[0])
                and size and not size[1] and size[0] in {'xs', 'sm', 'md', 'lg', 'xl'}):
            icon_components.add(_name(tag, data))

    def conditional_path(node):
        path = []
        while node is not None and node.type not in _SCOPE_TYPES:
            parent = node.parent
            if parent is not None and parent.type == 'ternary_expression':
                if node in (parent.child_by_field_name('consequence'), parent.child_by_field_name('alternative')):
                    path.append((parent.start_byte, node.start_byte))
            node = parent
        return tuple(path)

    def collect(node: Node, field: str, where: str, priority: int, anchor: int, group: tuple,
                depth: int = 0, seen: frozenset[int] = frozenset(), preserve_existing: bool = False) -> None:
        if depth > 9 or node.id in seen:
            return
        next_seen = seen | {node.id}
        literal = _literal(node, data)
        key = f"renderer/{screen}/{where}/{field}"
        context = f"{screen} • {where} • {'display text' if field == 'children' else field}"
        site = {"groups": groups, "group": group, "position": (anchor, node.start_byte),
                "branches": conditional_path(node)}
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
                    for source, placeholders in plurals.template_variants(nested, data, _literal, _decode_segment, observe=observe):
                        deferred_variants.append((source, context, key, placeholders, priority, False, site))
            return
        candidates = []
        if node.type == "ternary_expression":
            candidates = [node.child_by_field_name(branch) for branch in ("consequence", "alternative")]
        elif node.type in {"array", "parenthesized_expression"}:
            candidates = node.named_children
            if node.type == "array" and field == "children" and priority >= 2:
                for value, tokens in _text_sequences(node, data, aliases, observe=observe):
                    _record(dest, value, context, key, tokens, priority, sequence=True, **site)
                chunk = []
                for child in node.named_children + [None]:
                    if child is not None and child.type == "comment":
                        continue
                    if child is None or any(_jsx_parts(item, data, aliases) for item in _walk(child)):
                        for value, tokens in plurals.sequence_variants(chunk, data, _literal, observe=observe):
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
        # Inline style objects and icon component props are implementation
        # details, not visible business-data labels.
        if pair.parent is not None and pair.parent.type == 'object':
            siblings = {_name(prop.child_by_field_name('key'), data): prop.child_by_field_name('value')
                        for prop in pair.parent.named_children if prop.type == 'pair'}
            parent = pair.parent.parent
            if (field == 'display' and {'width', 'height', 'display'} <= siblings.keys()
                    and (('verticalAlign' in siblings) or (parent is not None and parent.type == 'pair'
                         and _name(parent.child_by_field_name('key'), data) == 'style'))):
                continue
            if field == 'name' and props.get(pair.parent.id) == 'component':
                icon = _literal(siblings['name'], data) if siblings.get('name') is not None else None
                size = _literal(siblings['size'], data) if siblings.get('size') is not None else None
                call = pair.parent.parent.parent if pair.parent.parent is not None else None
                jsx = _jsx_parts(call, data, aliases) if call is not None else None
                known_icon = jsx is not None and _name(jsx[0], data) in icon_components
                name_node = siblings.get('name')
                if (name_node is not None and name_node.type == 'ternary_expression'
                        and ((size and not size[1] and size[0] in {'xs', 'sm', 'md', 'lg', 'xl'})
                             or (known_icon and 'className' in siblings))):
                    choices = [_literal(name_node.child_by_field_name(branch), data)
                               for branch in ('consequence', 'alternative')]
                    if all(choice and not choice[1] and re.fullmatch(r'[a-z]+(?:-[a-z]+)*', choice[0])
                           for choice in choices) and any('-' in choice[0] for choice in choices):
                        continue
                if (icon and not icon[1] and re.fullmatch(r'[a-z]+(?:-[a-z]+)+', icon[0])
                        and ((size and size[0] in {'xs', 'sm', 'md', 'lg', 'xl'} and not size[1])
                             or (known_icon and ('className' in siblings or set(siblings) == {'name'})))):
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
    for labels in ui_extra.status_choices(root, data, _walk, _literal):
        for node, source in labels:
            _record(dest, source, f"{screen} • visible status", f"renderer/{screen}/visible status", (), 3,
                    groups=groups, group=(path, "status scale", labels[0][0].start_byte),
                    position=(node.start_byte, 0), preserve_existing=True)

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
                # A mapped [key, label] array inside an explicit tablist is a
                # proven set of sibling interface labels. All other occurrences
                # remain local to their own site.
                group = (path, "visible status", node.start_byte)
                context = f"{screen} • visible status"
                pair_array = node.parent
                outer = pair_array.parent if pair_array is not None and pair_array.type == 'array' else None
                member = outer.parent if outer is not None and outer.type == 'array' else None
                call = member.parent if member is not None and member.type == 'member_expression' else None
                prop = call.parent if call is not None and call.type == 'call_expression' else None
                if (pair_array is not None and len(pair_array.named_children) == 2
                        and pair_array.named_children[1] == node and outer is not None
                        and member is not None and _name(member.child_by_field_name('property'), data) == 'map'
                        and call is not None and prop is not None and prop.type == 'pair'
                        and _name(prop.child_by_field_name('key'), data) == 'children'):
                    fields = { _name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                              for p in prop.parent.named_children if p.type == 'pair' }
                    role = _literal(fields.get('role'), data) if fields.get('role') is not None else None
                    label = _literal(fields.get('aria-label'), data) if fields.get('aria-label') is not None else None
                    if (role == ('tablist', ()) and label and not label[1]
                            and re.fullmatch(r"[A-Za-z][A-Za-z0-9 '’&-]{1,80}", label[0])):
                        group = (path, 'tablist', outer.start_byte)
                        context = f"{screen} • {label[0]} • interface tab"
                _record(dest, value, context, f"renderer/{screen}/visible status", tokens, 3,
                        groups=groups, group=group, position=(node.start_byte, 0), preserve_existing=True)
        if screen == "PracticeDashboard" and b'in custody' in data:
            _record(dest, "{0} in custody", f"{screen} • visible status", f"renderer/{screen}/visible status",
                    ("{0}",), 3, preserve_existing=True)
        if screen == "Main game":
            # Five static section labels are passed through the day-report model.
            if b'day-report__section-title' in data:
                for node in _walk(root):
                    if node.type != 'object':
                        continue
                    pairs = { _name(p.child_by_field_name('key'), data): p.child_by_field_name('value')
                              for p in node.named_children if p.type == 'pair' }
                    if set(pairs) != {'missed', 'cost', 'progress', 'docket', 'money'}:
                        continue
                    labels = [_literal(pairs[k], data) for k in ('missed', 'cost', 'progress', 'docket', 'money')]
                    if not all(v and not v[1] and 0 < len(v[0]) <= 80 for v in labels):
                        continue
                    # The same five keys also index the section styles and internal IDs.
                    if (not any(' ' in value for value, _ in labels)
                            or any('__' in value or '--' in value for value, _ in labels)):
                        continue
                    for value, tokens in labels:
                        _record(dest, value, 'Main game • day report section heading',
                                'renderer/Main game/visible status', tokens, 3, preserve_existing=True)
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
    import classroom_feedback
    classroom_feedback.collect(screen, data, _record, dest)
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
    class SharedCollectorDest:
        def __init__(self, target, affected):
            self.target = target
            self.affected = affected
        def __contains__(self, key):
            return key in self.target
        def __getitem__(self, key):
            return self.target[key]
        def get(self, key, default=None):
            return self.target.get(key, default)
        def __setitem__(self, key, value):
            self.target[key] = value
            self.affected[key] = None
    def collect_shared(collector, target, apply_types):
        if target is None:
            collector(dest)
            return
        affected = {}
        collector(SharedCollectorDest(target, affected))
        for pair in affected:
            item = target[pair]
            previous = dest.get(pair)
            if previous is None:
                dest[pair] = item
            else:
                merged = replace(previous, modes=previous.modes | item.modes)
                if apply_types:
                    merged = replace(merged, variable_types=item.variable_types)
                dest[pair] = merged
    import venue_intro
    collect_shared(lambda target: venue_intro.collect(screen, root, data, _walk, _name, _literal, _decode_segment, _record, target), dynamic_dest, True)
    import argument_templates
    collect_shared(lambda target: argument_templates.collect(screen, root, data, _walk, _name, _literal, _decode_segment, _record, target), dynamic_dest, True)
    import calendar_accessibility
    calendar_accessibility.collect(screen, data, _record, dest)
    import planner_display
    planner_display.collect(screen, data, _record, dest)
    import court_speech
    court_speech.collect(screen, root, data, _walk, _name, _literal, _decode_segment, _record, dest)
    import event_texts
    if event_dest is None:
        event_texts.collect(screen, root, data, _walk, _name, _literal, _decode_segment, _scope, _record, dest)
    else:
        collect_shared(lambda target: event_texts.collect(screen, root, data, _walk, _name, _literal, _decode_segment, _scope, _record, target, observe=observe), event_dest, False)
    import witness_explanations
    witness_explanations.collect(screen, root, data, _walk, _name, _literal, _record, dest)
    import versus_display
    versus_display.collect(screen, data, _record, dest)
    import trial_votes
    trial_votes.collect(screen, data, _record, dest)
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
    _dynamic_candidates: list = field(default_factory=list)
    _dynamic_sources: dict = field(default_factory=dict)
    _event_candidates: list = field(default_factory=list)
    _career_local_candidates: list = field(default_factory=list)
    _context_related: dict = field(default_factory=dict)
    _context_shared: set = field(default_factory=set)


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
    """Return local ordered neighbors and optional separately marked related text."""
    if depth <= 0:
        return []
    result = []
    for entry in entries:
        key = entry["id"]
        if key in scanned._context_shared:
            continue
        offset = scanned._context_positions.get(key)
        before, after = [], []
        if offset is not None:
            group = scanned._context_groups[scanned._candidates[key].group]
            def neighbors(items, *, before):
                selected, seen = [], {entry["source"]}
                for item in items:
                    if item.source in seen or not field_semantics.allow_reference(scanned._candidates[key], item) or (entry.get('action_context') and not action_semantics.allow_reference(scanned._candidates[key], item)):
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
            before = list(reversed(neighbors((group[i] for i in range(offset - 1, -1, -1)), before=True)))
            after = neighbors((group[i] for i in range(offset + 1, len(group))), before=False)
        # A field's own question outranks an arbitrary adjacent option. Keep
        # the user's total reference budget and the order of remaining lines.
        refs = scanned._context_related.get(key, [])
        if entry.get('action_context'):
            # Reserve verified action references before trimming ordinary neighbors.
            related = refs[:depth]
            reserved = {ref['source'] for ref in related}
            before = [item for item in before if item['source'] not in reserved]
            after = [item for item in after if item['source'] not in reserved]
        else:
            related = [ref for ref in refs
                       if not any(other["source"] == ref["source"] for other in before + after)][:depth]
        while len(before) + len(after) + len(related) > 2 * depth:
            if len(after) >= len(before):
                after.pop()
            else:
                before.pop(0)
        if before or after or related:
            window = {"id": key, "before": before, "after": after}
            if related:
                window['related'] = related
            result.append(window)
    return result


def _action_reference_sources(static_sources, selected, groups, shared):
    """Accept a dynamic reference only at one scanned, non-shared site."""
    result = dict(static_sources)
    sites = defaultdict(set)
    for group, items in groups.items():
        for item in items:
            if item.expanded:
                sites[item.source].add((group, item.position))
    for key, item in selected.items():
        if (item.expanded and key not in shared and item.source not in static_sources
                and len(sites.get(item.source, ())) == 1):
            result[item.source] = item.context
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
        dynamic_candidates = {}
        dynamic_sources = {}
        docket_scripts = []
        evidence_tags = set()
        evidence_types = set()
        evidence_type_display = False
        evidence_tag_display = False
        event_candidates = {}
        finance_candidates, finance_labels, indirect_candidates = {}, set(), {}
        scoped_stat_candidates = {}
        portal_candidates, relationship_candidates, hearing_candidates = {}, {}, {}
        import portal_display, relationship_display, hearing_labels
        import scoped_meaning
        printed_labels = set()
        report_candidates, trial_composite_candidates = {}, {}
        short_display_candidates = {}
        sentence_candidates, case_control_candidates = {}, {}
        status_candidates, status_domains = {}, {}
        career_display_candidates = {}
        timeline_planner_titles, timeline_event_titles = set(), set()
        timeline_examples = {}
        career_local_candidates = {}
        career_warnings_state = {}
        context_hints = {}
        control_hints = {}
        field_evidence, slot_evidence, action_evidence = {}, {}, {}
        court_deadline_candidates = {}
        career_schedule_candidates = {}
        career_enum_domains, career_enum_sites = {}, set()
        with path.open("rb") as file:
            metadata = json.loads(archive.read(file, "package.json"))
            if metadata.get("name") != "attorney-adventure" or _HTML not in archive.files:
                raise ValueError("所选目录中的游戏包不是受支持的 Attorney Adventure。")
            if _FACADE in archive.files:
                raise ValueError("此游戏包已包含翻译。请先还原游戏原文件。")
            version = str(metadata["version"])
            charge_import = None
            index_files = [n for n in archive.files if re.fullmatch(r'release/build/assets/index-[\w-]+\.js', n)]
            index_name = index_data = index_root = None
            if len(index_files) == 1:
                index_name = index_files[0]
                index_data = archive.read(file, index_name)
                index_root = _parse(index_data, index_name).root_node
                exports = slot_semantics.charge_formatter_export(index_root, index_data, _walk, _name, _literal)
                if exports:
                    charge_import = (index_name.rsplit('/', 1)[-1], exports)
            for name in sorted(archive.files):
                if name.startswith(f"{_ASSETS}/") and name.endswith(".js") and not _VENDOR.match(name.rsplit("/", 1)[-1]):
                    if name == index_name:
                        script, inline_root = index_data, index_root
                    else:
                        script = archive.read(file, name)
                        inline_root = _parse(script, name).root_node
                    if 'MasterDocumentViewer-' in name:
                        docket_scripts.append((name, script))
                    screen = _CHUNK.sub('', name.rsplit('/', 1)[-1])
                    if screen == 'index':
                        screen = 'Main game'
                    observe = slot_semantics.collect(screen, inline_root, script, _walk, _name,
                                                     _literal, _decode_segment, slot_evidence, charge_import)
                    aliases, script_imports = _jsx_imports(inline_root, script)
                    found = _script_candidates(script, name, candidates, groups, suffix_signatures, late_candidates,
                                               root=inline_root, observe=observe, jsx=(aliases, script_imports),
                                               dynamic_dest=dynamic_candidates, event_dest=event_candidates)
                    import context_recovery
                    context_hints.update(context_recovery.collect(name, inline_root, script, aliases, groups,
                                                                  _walk, _name, _literal, _jsx_parts))
                    import control_usage
                    control_hints.update(control_usage.collect(name, inline_root, script, aliases, groups,
                                                               _name, _jsx_parts))
                    import visible_lookup
                    field_semantics.collect(screen, name, inline_root, script, groups, _walk, _name,
                                            _literal, field_evidence)
                    action_semantics.collect(screen, name, inline_root, script, groups, _walk, _name,
                                             _literal, action_evidence)
                    import career_enums
                    career_enums.collect(screen, inline_root, script, _walk, _name, _literal, career_enum_domains, career_enum_sites)
                    import career_schedule
                    career_schedule.collect(screen, script, _record, career_schedule_candidates)
                    import court_deadline
                    court_deadline.collect(screen, inline_root, script, _walk, _name, _literal, _record, court_deadline_candidates)
                    import career_warnings
                    career_warnings.collect(screen, inline_root, script, _walk, _name, _literal, career_warnings_state)
                    import career_local_sources
                    career_local_sources.collect(screen, inline_root, script, _walk, _name, _literal, _scope, _record, career_local_candidates)
                    import dynamic_sources as source_domains
                    import career_display
                    career_display.collect(screen, script, _record, career_display_candidates)
                    if screen in ('Main game', 'CaseWorkspaceView', 'TrialView'):
                        import status_display
                        status_display.collect(screen, inline_root, script, _walk, _name, _literal, _record, status_candidates, status_domains)
                    import sentence_display, case_controls
                    sentence_display.collect(screen, inline_root, script, _walk, _name, _literal, _decode_segment, _record, sentence_candidates)
                    case_controls.collect(screen, script, _record, case_control_candidates)
                    import short_display
                    short_display.collect(screen, inline_root, script, _walk, _name, _literal, _record, short_display_candidates, dynamic_sources)
                    import report_display, trial_composites, trial_burden_display
                    trial_burden_display.collect(screen, inline_root, script, _walk, _name, _literal, _record, trial_composite_candidates)
                    report_display.collect(screen, inline_root, script, _walk, _name, _literal, _record, report_candidates)
                    trial_composites.collect(screen, inline_root, script, _walk, _name, _literal, _record, trial_composite_candidates)
                    import printed_evidence
                    printed_labels.update(printed_evidence.candidates(screen, inline_root, script, _walk, _name, _literal))
                    import timeline_event_titles as timeline_titles
                    planner_titles, event_titles = timeline_titles.collect(screen, script, inline_root, timeline_examples)
                    import deadline_display, offer_display
                    deadline_display.collect(screen, script, _record, sentence_candidates)
                    offer_display.collect(screen, script, _record, sentence_candidates)
                    timeline_planner_titles.update(planner_titles)
                    timeline_event_titles.update(event_titles)
                    import finance_display, indirect_messages
                    finance_display.collect(screen, inline_root, script, _walk, _name, _literal, _scope, _record, finance_candidates, finance_labels, dynamic_sources)
                    finance_display.collect_stat(screen, script, _record, scoped_stat_candidates)
                    scoped_meaning.collect_evidence_metric(screen, script, _record, scoped_stat_candidates)
                    portal_display.collect(screen, script, _record, portal_candidates)
                    relationship_display.collect(screen, script, _record, relationship_candidates)
                    hearing_labels.collect(screen, script, _record, hearing_candidates, root=inline_root)
                    indirect_messages.collect(screen, inline_root, script, _walk, _name, _literal, _decode_segment, _scope, _record, indirect_candidates, observe=observe)
                    source_domains.collect(screen, inline_root, script, _walk, _name, _literal, dynamic_sources)
                    if screen == 'VersusApp':
                        import versus_display
                        dynamic_sources['aggravator'] = versus_display.aggravator_domain(
                            screen, inline_root, script, _walk, _name, _literal)
                    import career_enum_display
                    career_enum_display.collect_roles(screen, inline_root, script, _walk, _name, _literal, dynamic_sources)
                    import appeal_display
                    appeal_display.collect(inline_root, script, _walk, _name, _literal, dynamic_sources)
                    import career_evidence_tags
                    evidence_tags.update(career_evidence_tags.candidates(screen, inline_root, script, _walk, _name, _literal))
                    evidence_tag_display |= career_evidence_tags.display_site(screen, script)
                    evidence_types.update(career_evidence_tags.type_candidates(screen, inline_root, script, _walk, _name, _literal))
                    evidence_type_display |= career_evidence_tags.type_display_site(screen, script)
                    import planner_display
                    domain = planner_display.actions(screen, script, inline_root)
                    import calendar_accessibility
                    dynamic_sources.setdefault('calendar_planner_labels', set()).update(
                        calendar_accessibility.planner_labels(screen, inline_root, script, _walk, _name, _literal))
                    if domain:
                        dynamic_sources.setdefault('planner_action', set()).update(domain)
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
                        role_groups.extend(live_roles.extract(inline_root, script, _walk, _name, _literal))
                    if b'possession_controlled_substance' in script and b'altNames' in script:
                        table = charge_patch.catalog(inline_root, script, _walk, _name, _literal)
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
        if evidence_type_display:
            for source in sorted(evidence_types):
                if evidence_tag_display and source.casefold() in {tag.replace('_', ' ').casefold() for tag in evidence_tags}:
                    continue
                _record(candidates, source, 'Career • evidence type display', career_evidence_tags.TYPE_KEY, (), 2, preserve_existing=True)
            dynamic_sources['evidence_type'] = evidence_types | {
                re.sub(r'\b\w', lambda m: m.group().upper(), tag.replace('_', ' ').lower())
                for tag in evidence_tags
            }
        if evidence_tag_display:
            dynamic_sources['evidence_tag'] = evidence_tags
            import career_evidence_tags
            import career_enums
            investigation_labels = {source for field, source in career_enums.candidates(career_enum_domains, career_enum_sites) if field == 'investigation'}
            for source in sorted(evidence_tags - investigation_labels):
                _record(candidates, source, 'Career • evidence tag display', career_evidence_tags.KEY, (), 2, preserve_existing=True)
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
        import career_enums
        for field, source in career_enums.candidates(career_enum_domains, career_enum_sites):
            _record(candidates, source, f"Career • {field} display",
                    f"renderer/career/visible enum/{field}", (), 2, preserve_existing=True)
        import planner_display
        planner_display.finalize(candidates, dynamic_sources.get('planner_action', set()), _record)
        import career_warnings
        career_warnings.finish(career_warnings_state, _record, career_local_candidates)
        for item in (*career_local_candidates.values(), *court_deadline_candidates.values(), *career_schedule_candidates.values()):
            _record(candidates, item.source, item.context, item.key, item.expanded, 2, preserve_existing=True)
        for item in career_display_candidates.values():
            _record(candidates, item.source, item.context, item.key, item.expanded, 2, preserve_existing=True)
        import timeline_event_titles as timeline_titles
        dynamic_sources['timeline_planner_titles'] = timeline_planner_titles
        dynamic_sources['timeline_event_titles'] = timeline_event_titles
        for source in sorted(timeline_planner_titles | timeline_event_titles):
            _record(candidates, source, 'CaseWorkspaceView • timeline event title', timeline_titles.KEY, (), 2, preserve_existing=True)
        import printed_evidence
        dynamic_sources['printed_evidence'] = printed_labels
        for source in sorted(printed_labels):
            _record(candidates, source, 'ExhibitArtView • printed label', printed_evidence.KEY, (), 2, preserve_existing=True)
        import finance_display
        dynamic_sources['finance_names'] = finance_labels
        dynamic_sources['finance_templates'] = {item.source for item in finance_candidates.values()}
        for source in sorted(finance_labels):
            _record(candidates, source, 'Finance • ledger description', finance_display.KEY, (), 2, preserve_existing=True)
        for item in (*finance_candidates.values(), *indirect_candidates.values()):
            _record(candidates, item.source, item.context, item.key, item.expanded, 2, preserve_existing=True)
        for item in (*report_candidates.values(), *trial_composite_candidates.values()):
            _record(candidates, item.source, item.context, item.key, item.expanded, 2, preserve_existing=True)
        dynamic_sources['status_domains'] = status_domains
        import appeal_display
        for source in sorted(dynamic_sources.get('appeal_category', ())):
            _record(candidates, source, 'Appeal • legal issue category', appeal_display.CATEGORY_KEY, (), 2, preserve_existing=True)
        for item in status_candidates.values():
            _record(candidates, item.source, item.context, item.key, item.expanded, 2, preserve_existing=True)
        for item in short_display_candidates.values():
            _record(candidates, item.source, item.context, item.key, item.expanded, 2, preserve_existing=True)
        for item in (*sentence_candidates.values(), *case_control_candidates.values()):
            _record(candidates, item.source, item.context, item.key, item.expanded, 2, preserve_existing=True)
        if not imports or not candidates:
            raise ValueError("当前游戏版本的界面结构与翻译工具不兼容。")
        if len({record[2] for matches in imports.values() for record in matches}) != 1:
            raise ValueError("游戏包使用了多个不兼容的界面运行库。")
        import versus_enums
        versus_enums.finalize(candidates)
        if dynamic_sources.get('prep_witness_site'):
            dynamic_sources.setdefault('prep_witness_role', set()).add('witness')
            for source in sorted(dynamic_sources['prep_witness_role']):
                _record(candidates, source, 'Career • witness prep role', 'renderer/career/witness prep role', (), 2, preserve_existing=True)
        else:
            dynamic_sources.pop('prep_witness_role', None)
        import docket_display
        ordered = sorted(candidates.values(), key=lambda item: (-item.priority, item.context, item.source))
        if career_warnings_state.get('visible'):
            ordered.extend(_Candidate(source, 'PracticeDashboard • burnout stage', career_warnings.STAGE_KEY, (), 2, 1) for source in sorted(career_warnings_state.get('stages', ())))
        docket_labels = {label for name, script in docket_scripts for label in docket_display.labels(script, name)}
        if docket_labels:
            ordered.extend(_Candidate(source, 'MasterDocumentViewer • docket hearing type', docket_display.KEY, (), 2, 1) for source in sorted(docket_labels))

        entries = [candidate.entry() for candidate in ordered]
        for entry in entries:
            if entry['key'] == timeline_titles.KEY and entry['source'] in timeline_examples:
                entry['event_examples'] = timeline_examples[entry['source']]
        display_slots = defaultdict(set)
        for item in dynamic_candidates.values():
            if item.expanded and len(item.variable_types) == len(item.expanded):
                display_slots[(item.source, item.expanded)].add(item.variable_types)
        for entry, item in zip(entries, ordered):
            kinds = display_slots.get((item.source, item.expanded), set())
            if len(kinds) == 1:
                entry['display_slots'] = list(next(iter(kinds)))
        for entry in entries:
            if entry['key'] == 'renderer/inline display':
                evidence = set().union(*(values for (tag, source), values in inline_slot_evidence.items()
                                         if source == entry['source']))
                description = inline_context.describe(evidence)
                if description:
                    entry['context'] += ' • ' + description
                    entry['slot_meanings'] = inline_context.slot_meanings(evidence)
        selected = {entry["id"]: candidate for entry, candidate in zip(entries, ordered)}
        context_groups = {group: [sites[key] for key in sorted(sites)] for group, sites in groups.items()}
        split_labels = scoped_meaning.split(entries, selected, context_groups)
        split_labels.extend(scoped_stat_candidates.values())
        split_labels.extend(portal_candidates.values())
        split_labels.extend(relationship_candidates.values())
        split_labels.extend(hearing_candidates.values())
        # The original shared ID was stored with the disciplinary screen's key.
        # Keep that ID and its existing sentencing translations, but draw the
        # references for the general fallback from the trial instead.
        if any(item.key == 'renderer/PracticeDashboard/bar probation' for item in split_labels):
            trial_sites = [item for sites in context_groups.values() for item in sites
                           if item.source == 'Probation' and item.key == 'renderer/TrialView/component/label']
            if len(trial_sites) == 1:
                for entry in entries:
                    if entry['source'] == 'Probation':
                        site = replace(trial_sites[0], key=entry['key'], context='TrialView • criminal sentencing')
                        selected[entry['id']] = site
                        entry['context'] = site.context
                        entry['control_usage'] = 'Criminal sentencing. A period of court supervision measured in months.'
            else:
                split_labels = [item for item in split_labels if item.key != scoped_meaning.PROBATION_KEY]
        for candidate in split_labels:
            entry = candidate.entry()
            if entry["id"] not in selected:
                entries.append(entry)
                selected[entry["id"]] = candidate
        offsets = {group: {(item.position, item.source, item.expanded): index for index, item in enumerate(sites)}
                   for group, sites in context_groups.items() if len(sites) > 1}
        context_positions = {
            key: offsets[item.group][item.position, item.source, item.expanded]
            for key, item in selected.items() if item.group in offsets
        }
        import context_recovery
        kinds, shared = context_recovery.kinds_and_shared(entries, selected, context_groups, context_hints)
        separated = {(item.source, item.expanded) for item in split_labels}
        scanned_sources = {item.source: item.context for item in selected.values() if not item.expanded}
        action_sources = _action_reference_sources(scanned_sources, selected, context_groups, shared)
        charge_severities = charge_patch.severities(charge_catalog)
        related = {}
        for entry in entries:
            key = entry['id']
            candidate = selected[key]
            severity = charge_patch.severity_for_entry(entry, charge_catalog, charge_severities)
            if severity:
                entry['charge_severity'] = severity
            if ((candidate.source, candidate.expanded) in separated
                    and (candidate.source not in ('Charged', 'Declined')
                         or candidate.key in (finance_display.CHARGED_KEY, finance_display.DECLINED_KEY))):
                shared.discard(key)
                kinds[key] = 'ui' if candidate.group and candidate.group[1] == 'ui' else 'object'
            usage = control_hints.get((candidate.group, candidate.position[1]))
            if usage:
                entry['control_usage'] = usage
            if (candidate.key, candidate.source) in {
                ('renderer/Main game/game data masculine/label', 'Masculine'),
                ('renderer/Main game/game data feminine/label', 'Feminine'),
            }:
                entry['field_role'] = 'Selectable character appearance or body presentation, paired with a separate skin color choice. Both labels describe appearance, not a legal gender field.'
            if key in shared:
                verified = field_semantics.shared_verified_role(candidate, field_evidence)
                if verified:
                    entry['field_role'] = verified
                continue
            role, anchor = field_semantics.describe(entry, candidate, field_evidence)
            action_role, action_refs = (None, ()) if role == 'Audio track title.' else action_semantics.describe(entry, candidate, action_evidence)
            if action_role:
                entry['action_context'] = action_role
                refs = [{'source': ref, 'context': action_sources[ref]}
                        for ref in action_refs if ref in action_sources and len(ref) <= _NEIGHBOR_EXCERPT_LENGTH]
                if refs:
                    related[key] = refs
                    kinds.setdefault(key, 'related')
            if role:
                entry['field_role'] = role
            if key not in related and anchor and anchor != candidate.source and anchor in scanned_sources and len(anchor) <= _NEIGHBOR_EXCERPT_LENGTH:
                related[key] = [{'source': anchor, 'context': scanned_sources[anchor]}]
                kinds.setdefault(key, 'related')
                continue
            if key in related:
                continue
            offset = context_positions.get(key)
            if offset is not None and any(x.source != candidate.source for x in context_groups[candidate.group]):
                continue
            source = context_hints.get((candidate.group, candidate.position[1]))
            if source and source in scanned_sources and source != candidate.source:
                related[key] = [{'source': source, 'context': 'Associated label in the same interface section'}]
                kinds[key] = 'related'
        for entry in entries:
            if entry['id'] in kinds:
                entry['context_kind'] = kinds[entry['id']]
            # Establish sharing and action semantics before assigning slot
            # roles. Inline JSX elements already have their own provenance.
            if entry['placeholders'] and entry['key'] != 'renderer/inline display':
                meanings = slot_semantics.describe(entry, slot_evidence)
                if meanings:
                    entry['slot_meanings'] = meanings
        return Scan(version, fingerprint, entries, archive,
                    selected, imports, context_groups, context_positions, charge_catalog, suffix_signatures, inline_skeletons | deferred_inline, static_inline_texts, list(dynamic_candidates.values()), dynamic_sources, list(event_candidates.values()) + list(indirect_candidates.values()), list(career_local_candidates.values()), related, shared)
    except (OSError, KeyError, TypeError, UnicodeError, struct.error, json.JSONDecodeError) as error:
        raise ValueError(f"无法扫描游戏包（{path.name}）：{error}") from error

_RENDERER = r"""
const exact = new Map(localization.whole);
const dynamicObjections = new Map(localization.dynamicObjections || []);
const dynamicLabels = new Map(localization.dynamicLabels || []);
const dynamicTitles = new Map(localization.dynamicTitles || []);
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
    if (first === 'Logged ' && following === ' for ') {
      const nextDelimiter = pieces[2] ? value.indexOf(pieces[2], cursor) : limit;
      const lastFor = value.lastIndexOf(following, nextDelimiter >= cursor ? nextDelimiter : limit);
      if (lastFor >= cursor) end = lastFor;
    }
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
  // Match only validated TrialView template shapes gathered during scanning.
  const burdenRule = (localization.trialBurdenTemplates || []).find(([parts]) =>
    parts.length === pieces.length && parts.every((part, index) => part === pieces[index]));
  if (burdenRule) for (const index of burdenRule[1]) values[index] = trialBurdenValue(values[index]);
  if (pieces.length === 2 && first === 'Burnout stage now ' && last === '. Immediate attention required.') values[0] = careerBurnoutStage(values[0]);
  const isCourtDeadline = rule[6] === 'court-deadline';
  if (isCourtDeadline && pieces.length === 4 && (!/^\d+$/.test(values[1]) || !/^\d{4}-\d{2}-\d{2}$/.test(values[2]))) return;
  if (isCourtDeadline && pieces.length === 3 && !/^\d{4}-\d{2}-\d{2}$/.test(values[1])) return;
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
    if (part === 1 && pieces[1]?.endsWith(' Grounds: ') && first.includes('Supreme Court granted review')) {
      const reasons = captured.split('; ');
      if (reasons.length > 1 && reasons.every(reason => exact.has(reason)))
        return reasons.map(reason => exact.get(reason)).join(localization.targetLocale?.startsWith('zh') ? '；' : '; ');
    }
    if (isCourtDeadline && part > 0) return captured;
    const sentenceSlot = part === 1 && ((first === 'Case ' && pieces.length === 3 &&
      (pieces[1] === ' finalized. Sentence: ' || pieces[1] === ' sentenced. ')) ||
      (first === 'Attended ' && pieces.length === 3 && pieces[1] === '. The court pronounced: ' && last === '.'));
    if (sentenceSlot && typeof sentenceDisplay === 'function') return sentenceDisplay(captured) ?? captured;
    if (first === 'Logged ' && part === 0) return appearanceTitle(captured);
    if (first === 'Logged ' && part === 1) return captured;
    if (first === 'Logged ' && part === 2 && pieces[2] === '. Notes: ') return appearanceNotes(captured);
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
      const nested = eventNested(captured);
      if (nested !== undefined) return nested;
      return template(captured, 1, depth + 1);
    }
    return captured;
  }).join("");
}

const eventSourcePatterns = [...(localization.eventPatterns || []), ...localization.templates.map(rule => rule[0])];
function appearanceTitle(value) {
  for (const [source, translated] of localization.appearanceTitles || []) {
    const pieces = source.split('{0}');
    if (pieces.length !== 2 || !pieces[0] || !value.startsWith(pieces[0]) || !value.endsWith(pieces[1])) continue;
    const end = value.length - pieces[1].length;
    const person = value.slice(pieces[0].length, end);
    if (!person || /[\r\n]/.test(person)) continue;
    return translated.replace('{0}', () => person);
  }
  return exact.get(value) ?? value;
}
function appearanceNotes(value) {
  return value.split(/(\r\n|\r|\n)/).map(line => {
    if (!line || /^[\r\n]+$/.test(line)) return line;
    const text = line.trim();
    if (!text) return line;
    let result = exact.get(text);
    if (result === undefined) {
      for (const pieces of localization.appearanceNotePatterns || []) {
        if (pieces.join('').trim().length < 12 || !text.startsWith(pieces[0]) || !text.endsWith(pieces.at(-1))) continue;
        const candidates = head.get(text.slice(0, 2)) || [];
        const rule = candidates.find(item => JSON.stringify(item[0]) === JSON.stringify(pieces));
        const matched = rule && match(text, rule, 1);
        if (matched !== undefined && matched !== null) { result = matched; break; }
      }
    }
    if (result === undefined) return line;
    const offset = line.indexOf(text);
    return line.slice(0, offset) + result + line.slice(offset + text.length);
  }).join('');
}
function eventMatchSource(value) {
  return eventSourcePatterns.some(pieces => {
    if (pieces.join('').trim().length < 8 || !value.startsWith(pieces[0]) || !value.endsWith(pieces.at(-1))) return false;
    let cursor = pieces[0].length, limit = value.length - pieces.at(-1).length;
    for (const part of pieces.slice(1, -1)) {
      const pos = value.indexOf(part, cursor);
      if (pos < cursor || pos + part.length > limit) return false;
      cursor = pos + part.length;
    }
    return cursor <= limit;
  });
}
function eventNested(value) {
  const trimmed = value.trim();
  if (!trimmed || !/^(?:\d+ more referrals? (?:is|are) waiting\.)$/.test(trimmed)) return;
  const translation = exact.get(trimmed) ?? template(trimmed, 1, 1);
  if (translation === trimmed) return;
  const offset = value.indexOf(trimmed);
  return value.slice(0, offset) + translation + value.slice(offset + trimmed.length);
}
function eventBoundarySpaces(value) {
  const text = value.trim();
  if (text === value || !text || !eventMatchSource(text)) return;
  const result = exact.get(text) ?? template(text, 1);
  if (result === text) return;
  const start = value.indexOf(text);
  return value.slice(0, start) + result + value.slice(start + text.length);
}
function eventSeparated(value) {
  for (const marker of localization.eventSuffixes || []) {
    if (marker.trim().length < 12) continue;
    const pos = value.indexOf(' ' + marker);
    if (pos <= 0) continue;
    const first = value.slice(0, pos), second = value.slice(pos + 1);
    if (!/[.!?]$/.test(first) || !eventMatchSource(first) || !eventMatchSource(second)) continue;
    const left = exact.get(first) ?? template(first, 1);
    const right = exact.get(second) ?? template(second, 1);
    if (left !== first && right !== second) return left + ' ' + right;
  }
}
function eventDuration(value) {
  const rule = localization.communicationRule;
  if (!rule) return;
  const match = /^(.+?) \((\d{1,3}(?:\.\d{1,2})?)h\)$/.exec(value);
  if (!match || Number(match[2]) <= 0 || Number(match[2]) > 3) return;
  const inner = match[1];
  const translated = exact.get(inner) ?? (eventMatchSource(inner) ? template(inner, 1) : inner);
  if (translated === inner) return;
  return rule.replace(/\{([01])\}/g, (_, index) => index === '0' ? translated : match[2]);
}
function eventWrapper(value) {
  const prefix = /^([A-Z]{1,8}-\d{4}-\d+:\s+)([\s\S]+)$/.exec(value);
  const suffix = /^([\s\S]+?)(\s+\([A-Z]{1,8}-\d{4}-\d+\))$/.exec(value);
  const inner = prefix ? prefix[2] : suffix ? suffix[1] : null;
  if (!inner) return;
  const direct = exact.get(inner);
  const result = direct !== undefined ? direct : (eventDuration(inner) ?? eventSeparated(inner) ?? (eventMatchSource(inner) ? template(inner, 1) : inner));
  if (result === inner) return;
  return prefix ? prefix[1] + result : result + suffix[2];
}
function dynamicDisplay(value) {
  for (const [source, pieces, translation, key, types] of localization.dynamicRules || []) {
    if (!value.startsWith(pieces[0]) || !value.endsWith(pieces.at(-1))) continue;
    const limit = value.length - pieces.at(-1).length;
    let cursor = pieces[0].length, values = [], ok = limit >= cursor;
    for (const part of pieces.slice(1, -1)) {
      const end = value.indexOf(part, cursor);
      if (end < cursor || end + part.length > limit) { ok = false; break; }
      values.push(value.slice(cursor, end)); cursor = end + part.length;
    }
    if (!ok) continue;
    values.push(value.slice(cursor, limit));
    if (values.some(x => !x || /[\r\n]/.test(x))) continue;
    if (key.endsWith('/court introduction') && (values.length > 2 || (values.length === 2 && !/^\d+$/.test(values[1])))) continue;
    if (translation == null) return value;
    return translation.replace(/\{(\d+)\}/g, (_, i) => {
      const captured = values[Number(i)];
      if (key.endsWith('/court introduction')) return captured;
      if (types?.[Number(i)] === 'objection') return dynamicObjections.get(captured.toLowerCase()) ?? captured;
      if (types?.[Number(i)] === 'label') return dynamicLabels.get(captured.toLowerCase()) ?? captured;
      if (types?.[Number(i)] === 'title') return dynamicTitles.get(captured.toLowerCase()) ?? captured;
      return captured;
    });
  }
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
  // Component props can arrive prejoined. Only join two independently
  // translated labels, never an unknown name or a free-form parenthesis.
  if (value.length <= 240 && value.endsWith(")")) {
    const split = value.lastIndexOf(" (");
    if (split > 0 && !/[\r\n]/.test(value) &&
        /^\([a-zA-Z][a-zA-Z ]{1,31}\)$/.test(value.slice(split + 1))) {
      const title = exact.get(value.slice(0, split));
      const suffix = exact.get(value.slice(split)) ?? exact.get(value.slice(split + 1));
      if (title !== undefined && suffix !== undefined) {
        return title + (/^\s|^（/.test(suffix) ? "" : " ") + suffix;
      }
    }
  }
  if (typeof versusSpecialVerdict === 'function' && value.startsWith('The jury will be given special verdict forms on ')) {
    const line = versusSpecialVerdict(value);
    if (line !== value) return line;
  }
  const bail = typeof bailSummary === "function" ? bailSummary(value) : undefined;
  if (bail !== undefined) return bail;
  const sentenceEnvelopeResult = typeof sentenceEnvelope === "function" ? sentenceEnvelope(value) : undefined;
  if (sentenceEnvelopeResult !== undefined) return sentenceEnvelopeResult;
  const sentence = typeof sentenceDisplay === "function" ? sentenceDisplay(value) : undefined;
  if (sentence !== undefined) return sentence;
  if (!/[\r\n]/.test(value)) {
    // A generated witness count may be appended to an otherwise independent
    // description and followed by a case number. Never capture that prefix.
    const ending = /^(.*?)(\d+ (?:witness(?:es)? )?still to book\.)(\s*\([A-Z]{1,8}-\d{4}-\d+\))?$/.exec(value);
    if (ending && (!ending[1] || /[.!?]\s+$/.test(ending[1]))) {
      const sentence = template(ending[2], 1);
      if (sentence !== ending[2]) return localize(ending[1]) + sentence + (ending[3] || '');
    }
  }
  if (/[\r\n]/.test(value) && value.startsWith('Logged ') && value.includes('. Notes: ')) {
    const logged = (head.get('Lo') || []).find(rule => rule[0].length === 4 && rule[0][0] === 'Logged '
      && rule[0][1] === ' for ' && rule[0][2] === '. Notes: ' && rule[0][3] === '');
    const result = logged && match(value, logged, 0);
    if (result !== undefined && result !== null) return result;
  }
  const careerText = typeof careerDisplayText === "function" ? careerDisplayText(value) : undefined;
  if (careerText !== undefined) return careerText;
  const finance = typeof financeDisplay === "function" ? financeDisplay(value) : undefined;
  if (finance !== undefined) return finance;
  const schedule = hearingSchedule(value);
  if (schedule !== undefined) return schedule;
  const wrapped = eventWrapper(value);
  if (wrapped !== undefined) return wrapped;
  const spaced = eventBoundarySpaces(value);
  if (spaced !== undefined) return spaced;
  const duration = eventDuration(value);
  if (duration !== undefined) return duration;
  const separated = eventSeparated(value);
  if (separated !== undefined) return separated;
  const dynamic = dynamicDisplay(value);
  if (dynamic !== undefined) return dynamic;
  const trimmed = value.trim();
  if (trimmed !== value && exact.has(trimmed)) {
    const index = value.indexOf(trimmed);
    return value.slice(0, index) + exact.get(trimmed) + value.slice(index + trimmed.length);
  }
  if (!/[\r\n]/.test(value)) {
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
const timelineEventTitles = new Map(localization.timelineEventTitles || []);
const timelinePlannerTitles = new Set(localization.timelinePlannerTitles || []);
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
      // A standalone label plus a colon, or a list marker plus a standalone
      // label, remains the same exact entry. Do not split sentence punctuation
      // or any group containing additional content: templates may reorder it.
      let decorated;
      if (group.length === 2 && group.every(part => typeof part === 'string')) {
        if (/^\s*[:：]\s*$/.test(group[1]) && exact.has(group[0]))
          decorated = exact.get(group[0]) + group[1];
        else if (/^\s*[•●▪◦]\s*$/.test(group[0]) && exact.has(group[1]))
          decorated = group[0] + exact.get(group[1]);
      }
      const translated = exact.get(original) ?? decorated ?? dynamicDisplay(original) ?? template(original, 2, 0, /[\r\n]/.test(original));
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
  if (props['data-aat-versus-examiner'] && typeof versusExaminerProps === 'function')
    return versusExaminerProps(tag, props);
  let candidate = props;
  if (typeof tag === "string" || type === fragment) {
    for (const attr of attrs) {
      if ((attr === 'aria-label' || attr === 'title') && props['data-aat-status-music']) continue;
      const original = props[attr];
      const calendarKind = attr === 'aria-label' && tag === 'div' && props.role === 'gridcell' && /(?:^|\s)practice-calendar__day(?:\s|$)/.test(props.className || '') ? 'month'
        : attr === 'aria-label' && tag === 'div' && props.role === 'listitem' && /(?:^|\s)flex(?:\s|$)/.test(props.className || '') ? 'week' : null;
      const calendarResult = calendarKind ? calendarLabel(original, calendarKind) : original;
      const calendarRecognized = calendarKind && typeof original === 'string' && /^(?:Day \d{1,2}|(?:Sunday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday) \d{1,2})(?:, today)?, (?:nothing scheduled|\d{1,6} on the calendar)$/.test(original);
      const blocked = attr === 'title' && typeof appearanceBlocked === 'function' ? appearanceBlocked(original, tag, props) : undefined;
      const report = attr === 'aria-label' && !excluded.has(tag) && !props.contentEditable && !exact.has(original) && typeof reportDisplay === 'function' ? reportDisplay(original, tag, props) : undefined;
      const character = typeof characterAccessibility === 'function' ? characterAccessibility(tag, props, attr, original) : undefined;
      const translated = calendarRecognized ? calendarResult : (character ?? blocked ?? report ?? localize(original));
      if (translated !== original) candidate = {...candidate, [attr]: translated};
    }
  }
  const componentId = props['data-testid'];
  if ((componentId === 'financial-tab-trust' || componentId === 'intake-decline-assignment-btn'
       || (typeof componentId === 'string' && componentId.startsWith('case-need-action-'))) && !props.contentEditable
      && typeof scopedMeaning === 'function') {
    const label = scopedMeaning(tag, props);
    if (label !== undefined) return {...candidate, children: label};
  }
  if (typeof tag !== "string" && type !== fragment) return props;
  if (props['data-aat-character-label']) {
    candidate = {...candidate};
    delete candidate['data-aat-character-label'];
  }
  if (props['data-aat-status-music'] || props['data-aat-status-quick']) {
    candidate = {...candidate};
    delete candidate['data-aat-status-music'];
    delete candidate['data-aat-status-quick'];
    if ((props['data-aat-status-quick'] && tag === 'option') || props['data-aat-status-music']) return candidate;
  }
  if (excluded.has(tag) || (props.contentEditable && props.contentEditable !== "false")) return candidate;
  const scoped = typeof scopedMeaning === 'function' ? scopedMeaning(tag, props) : undefined;
  if (props['data-aat-bar-probation'] || 'data-aat-call-decline' in props ||
      'data-aat-juror-openness' in props || props['data-aat-relationship'] || props['data-aat-hearing-label']) {
    candidate = {...candidate};
    delete candidate['data-aat-bar-probation'];
    delete candidate['data-aat-call-decline'];
    delete candidate['data-aat-juror-openness'];
    delete candidate['data-aat-relationship'];
    delete candidate['data-aat-hearing-label'];
  }
  if (scoped !== undefined) return {...candidate, children: scoped};
  const hearingLabel = typeof hearingLabelChildren === 'function' ? hearingLabelChildren(tag, props) : undefined;
  if (hearingLabel !== undefined) return {...candidate, children: hearingLabel};
  const relationship = typeof relationshipDisplay === 'function' ? relationshipDisplay(tag, props) : undefined;
  if (relationship !== undefined) return {...candidate, children: relationship};
  const offer = typeof offerChildren === 'function' ? offerChildren(tag, props) : undefined;
  if (offer !== undefined) return {...candidate, children: offer};
  const controlled = typeof caseControlChildren === 'function' ? caseControlChildren(tag, props) : undefined;
  if (controlled !== undefined) return {...candidate, children: controlled};
  const original = props.children;
  if (typeof appearanceBlocked === 'function') {
    if (typeof original === 'string') {
      const blocked = appearanceBlocked(original, tag, props);
      if (blocked !== undefined) return {...candidate, children: blocked};
    } else if (Array.isArray(original) && typeof original[0] === 'string') {
      const blocked = appearanceBlocked(original[0], tag, props);
      if (blocked !== undefined) return {...candidate, children: [blocked, ...original.slice(1)]};
    }
  }
  const classes = typeof props.className === 'string' ? props.className.split(/\s+/) : [];
  // These labels are built from verified case elements, not free-form prose.
  // Translate the original list before the generic joined-template renderer.
  const elementListSite = Array.isArray(original) && original.length === 2
    && typeof original[1] === 'string' && classes.includes('text-xs') && classes.includes('uppercase')
    && classes.includes('tracking-widest') && classes.includes('text-[var(--color-text-muted)]')
    && ((tag === 'span' && original[0] === 'goes to ')
        || (tag === 'div' && classes.includes('mt-1') && original[0] === 'Goes to: '));
  if (elementListSite) {
    const marker = 'AATLISTMARKER';
    const prefixSource = original[0] + marker;
    const prefixResult = template(prefixSource, 2);
    const labels = original[1].split(' · ').map(label => dynamicLabels.get(label.toLowerCase()) ?? label).join(' · ');
    if (prefixResult !== prefixSource && prefixResult.split(marker).length === 2)
      return {...candidate, children: prefixResult.replace(marker, () => labels)};
    const prefix = exact.get(original[0]) ?? exact.get(original[0].trimEnd());
    return {...candidate, children: [prefix ?? original[0], labels]};
  }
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
  const statementSite = tag === 'p' && classes.includes('text-sm') && classes.includes('text-[var(--color-text-primary)]') && classes.includes('leading-relaxed') && classes.includes('mb-4') && typeof original === 'string';
  const matchedStatement = statementSite ? versusStatement(original) : original;
  let localized;
  if (statementSite && matchedStatement !== original && typeof captureAllowed !== 'undefined') {
    const previous = captureAllowed;
    captureAllowed = false;
    try { localized = inlineChildren(tag, props) ?? renderChildren(original); }
    finally { captureAllowed = previous; }
  } else if ((commaList || semiList) && typeof captureAllowed !== 'undefined') {
    // Capture the verified components below, never the joined header or case ID.
    const previous = captureAllowed;
    captureAllowed = false;
    try { localized = inlineChildren(tag, props) ?? renderChildren(original); }
    finally { captureAllowed = previous; }
  } else {
    localized = inlineChildren(tag, props) ?? renderChildren(original);
  }
  if (typeof original === 'string' && !exact.has(original) && typeof reportDisplay === 'function') {
    const report = reportDisplay(original, tag, props);
    if (report !== undefined) localized = report;
  }
  if (typeof localized === 'string' && typeof sentenceEnvelope === 'function') {
    localized = sentenceEnvelope(localized) ?? localized;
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
    if (matchedStatement !== original) localized = matchedStatement;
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
  if (classes.includes('timeline-entry-title') && typeof original === 'string') {
    if (original.startsWith('Planner: ')) {
      const suffix = original.slice(9), rule = timelineRules.get('Planner: {0}');
      const action = timelinePlannerTitles.has(suffix) ? timelineEventTitles.get(suffix) : undefined;
      if (rule && localize(original) === original) localized = rule.replace('{0}', () => action ?? localize(suffix));
    } else {
      const translatedTitle = timelineEventTitles.get(original);
      if (translatedTitle !== undefined) localized = translatedTitle;
    }
  }
  const calendarDescription = tag === 'div' && classes.includes('text-xs') && classes.includes('text-[color:var(--color-text-secondary)]');
  if ((classes.includes('timeline-entry-description') || calendarDescription) && typeof localized === 'string') {
    localized = localized.replace(/(?<![A-Za-z0-9])(\d+ (?:witness(?:es)? )?still to book)[.。]/g,
      (whole, sentence) => { const result = template(sentence + '.', 1); return result === sentence + '.' ? whole : result; });
    const rule = timelineRules.get('Updated {0}');
    if (rule) localized = localized.replace(/\bUpdated (\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?Z)?)(?![\w-])/g,
      (_, date) => rule.replace('{0}', () => date));
  }
  if (['p','span','div','li'].includes(tag)
      && !['textbox','searchbox','combobox'].includes(props.role)
      && !Object.keys(props).some(key => /^on[A-Z]/.test(key))) {
    if (typeof original === 'string' && typeof localized === 'string')
      localized = juryElements(original, localized);
    else if (Array.isArray(original) && Array.isArray(localized)) {
      const parts = localized.map((part, index) => typeof part === 'string' && typeof original[index] === 'string'
        ? juryElements(original[index], part) : part);
      if (parts.some((part, index) => part !== localized[index])) localized = parts;
    }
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
  const career = typeof careerDisplayProps === "function"
    ? careerDisplayProps(tag, {...candidate, children: original}, candidate.children) : undefined;
  return career ?? candidate;
}

function translated(factory) {
  return function (type, props, key) {
    return factory(type, renderProps(type, props), key);
  };
}

export const j = {...originalRuntime, jsx: translated(originalRuntime.jsx), jsxs: translated(originalRuntime.jsxs)};
export {caseControlRoom, versusEnum, evidenceTag, evidenceType, bradyType, bradyCategory, deadlineLabel, deadlineBadge, versusSide, versusSpeaker, versusDemandLine, trialVote, financeField, financeMonth};
"""


def _localization(import_path: str, translated: list[tuple[_Candidate, str]], *, observations=None, catalog=None, target='en', plural_suffixes=None, inline_skeletons=(), static_inline_texts=(), dynamic_candidates=(), dynamic_sources=None, event_candidates=(), career_local_candidates=(), entries=None) -> bytes:
    import trial_votes
    import versus_outcome
    import versus_display
    import scoped_meaning
    whole = {}
    patterns = []
    inline_rules = {}
    timeline_rules = {}
    calendar_categories = {}
    calendar_rules = {}
    communication_rule = None
    versus_rules = {}
    versus_enums = {}
    inline_sources = {source for _, source in inline_skeletons}
    line_aliases = {}
    import deadline_display, offer_display, portal_display, relationship_display, hearing_labels
    for item, value in translated:
        if item.key in (portal_display.KEY, portal_display.STATUS_KEY, portal_display.TYPE_KEY,
                        portal_display.AGENCY_KEY, relationship_display.KEY, hearing_labels.KEY):
            continue
        if item.key in (deadline_display.KEY, offer_display.KEY):
            continue
        if item.key in ('renderer/CaseWorkspaceView/appellate issue category', 'renderer/TrialView/burden display value', 'renderer/PracticeDashboard/burnout stage'):
            continue
        if item.key in ('renderer/PracticeDashboard/finance expense category', 'renderer/PracticeDashboard/finance transaction source'):
            continue
        if item.key == trial_votes.KEY:
            continue
        if item.key in ('renderer/MasterDocumentViewer/docket hearing type',
                        'renderer/PracticeDashboard/planner suggestion minutes'):
            continue
        if item.key in scoped_meaning.SCOPED_KEYS:
            continue
        if item.key == 'renderer/career/generated case caption':
            continue
        if item.key == 'renderer/CaseWorkspaceView/timeline event title':
            continue
        if item.key == 'renderer/career/report display' and (item.expanded or item.context == 'Career • document line'):
            continue
        if item.key in ('renderer/career/sentence display', 'renderer/career/case controls'):
            continue
        if item.key == 'renderer/status/display':
            continue
        if item.key == 'renderer/ExhibitArtView/printed label':
            continue
        if item.key == 'renderer/Main game/ledger description':
            continue
        if item.key in ('renderer/career/visible evidence tag', 'renderer/career/visible evidence type'):
            continue
        if item.key == 'renderer/PracticeDashboard/hearing schedule' and item.source in ('{0} {1}', '{0} {1} ({2})'):
            continue
        if item.key == 'renderer/Main game/communication duration':
            communication_rule = value
            continue
        if item.key == 'renderer/PracticeDashboard/calendar accessibility':
            calendar_rules[item.source] = value
            continue
        enum_prefix = 'renderer/VersusApp/visible enum/'
        if item.key.startswith(enum_prefix):
            versus_enums[item.key[len(enum_prefix):] + '\0' + item.source] = value
            continue
        if item.source in (*versus_outcome.VERDICTS, versus_outcome.APPEAL, versus_display.SPECIAL_VERDICT,
                           versus_display.PRODUCED, versus_display.ALREADY):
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
            marker = ('court-deadline',) if item.key == 'renderer/CaseWorkspaceView/court deadline' else ()
            patterns.append((pieces, rendered, item.modes, item.variable_types, slots, *marker))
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
    patterns = [(*rule[:3], rank, *rule[3:]) for rank, rule in enumerate(patterns)]
    renderer = (
        f'import {{j as originalRuntime}} from {json.dumps(import_path)};\n'
        f'export * from {json.dumps(import_path)};\n'
    ).encode("utf-8")
    import jury_elements
    dynamic_keys = {'renderer/VersusApp/court introduction', 'renderer/VersusApp/evidence argument'}
    dynamic_translations = {item.source: value for item, value in translated}
    dynamic_rules = [(item.source, _PLACEHOLDER.split(item.source), dynamic_translations.get(item.source), item.key, item.variable_types)
                     for item in dynamic_candidates if item.key in dynamic_keys and item.expanded]
    dynamic_rules.sort(key=lambda x: -sum(map(len, x[1])))
    def scoped_aliases(kind):
        # Domain membership is gathered before source deduplication. The
        # retained candidate can therefore come from a different screen.
        domain = (dynamic_sources or {}).get(kind, set())
        translations_by_source = defaultdict(set)
        for item, value in translated:
            if not item.expanded and item.source in domain:
                translations_by_source[item.source].add(value)
        aliases = defaultdict(set)
        for source, values in translations_by_source.items():
            if len(values) == 1:
                aliases[source.lower()].add((source, next(iter(values))))
        return [(key, next(iter(values))[1]) for key, values in aliases.items() if len(values) == 1]
    dynamic_labels = scoped_aliases('label')
    dynamic_titles = scoped_aliases('title')
    dynamic_objections = scoped_aliases('objection')
    import planner_display
    planner_actions = planner_display.aliases(translated, (dynamic_sources or {}).get('planner_action', set()))
    evidence_tags = planner_display.aliases(translated, (dynamic_sources or {}).get('evidence_tag', set()))
    import career_evidence_tags
    evidence_types = career_evidence_tags.type_aliases(translated, (dynamic_sources or {}).get('evidence_type', set()))
    planner_deadlines = planner_display.deadline_rules(translated)
    payload = {"targetLocale": target, "evidenceTags": evidence_tags, "evidenceTypes": evidence_types, "bradyTypes": career_evidence_tags.type_aliases([(item, value) for item, value in translated if item.key in (career_evidence_tags.KEY, career_evidence_tags.TYPE_KEY)], (dynamic_sources or {}).get("evidence_type", set())), "bradyCategories": career_evidence_tags.brady_aliases(translated), "plannerActions": planner_actions, "plannerDeadlines": planner_deadlines, "dynamicObjections": dynamic_objections, "dynamicLabels": dynamic_labels, "dynamicTitles": dynamic_titles, "dynamicRules": dynamic_rules, "whole": list(whole.items()), "templates": patterns, "inlineRules": list(inline_rules.items()), "inlineSkeletons": list(inline_skeletons), "timelineRules": list(timeline_rules.items()), "calendarCategories": list(calendar_categories.items()), "calendarRules": list(calendar_rules.items()), "versusRules": list(versus_rules.items()), "versusEnums": list(versus_enums.items()), "juryElementRules": jury_elements.aliases(translated)}
    import calendar_accessibility
    payload['calendarPlannerLabels'] = calendar_accessibility.planner_label_rules(translated, (dynamic_sources or {}).get('calendar_planner_labels', set()))
    payload['trialVoteRules'] = [(item.source, value) for item, value in translated
                                 if item.source in ('{0} NG', '{0} G') and item.expanded == ('{0}',)
                                 and item.key in (trial_votes.KEY, 'renderer/TrialView/span/children')]
    event_sources = {item.source for item in event_candidates}
    payload['eventPatterns'] = [_PLACEHOLDER.split(item.source) for item, value in translated
                                if item.source in event_sources and item.expanded]
    payload['eventSuffixes'] = [_PLACEHOLDER.split(item.source)[0] for item in event_candidates
                                if item.key.endswith('/planner suffix') and item.expanded
                                and any(other.source == item.source for other, _ in translated)]
    payload['communicationRule'] = communication_rule
    import sentence_display, case_controls
    payload['sentenceRules'] = sentence_display.rules(translated)
    payload['deadlineLabels'] = deadline_display.aliases(translated)
    payload['portalDisplay'] = portal_display.aliases(translated)
    payload['relationshipDisplay'] = relationship_display.aliases(translated)
    payload['hearingLabels'] = hearing_labels.aliases(translated)
    payload['offerRules'] = offer_display.rules(translated)
    payload['sentenceEnvelopeRules'] = sentence_display.envelope_rules(translated)
    payload['caseControlRules'] = case_controls.rules(translated)
    payload['plannerMinutes'] = planner_display.minute_rules(translated)
    import scoped_meaning
    payload['scopedMeanings'] = scoped_meaning.rules(translated)
    import short_display
    prep_role_values = defaultdict(set)
    prep_role_fold = defaultdict(set)
    for item, value in translated:
        if not item.expanded:
            prep_role_values[item.source].add(value)
            prep_role_fold[item.source.casefold()].add(value)
    payload['prepWitnessRoles'] = []
    for source in sorted((dynamic_sources or {}).get('prep_witness_role', set())):
        values = prep_role_values.get(source) or prep_role_fold.get(source.casefold(), set())
        if len(values) == 1:
            payload['prepWitnessRoles'].append((source, next(iter(values))))
    import docket_display
    payload['docketTemplates'] = [(source, value) for source in docket_display.TEMPLATES for item, value in translated if item.source.casefold() == source.casefold() and item.expanded == ('{0}',)]
    payload['docketUnassigned'] = next((value for item, value in translated if item.source.casefold() == 'unassigned' and not item.expanded), None)
    payload['docketHearingTypes'] = [(item.source, value) for item, value in translated if item.key == docket_display.KEY]
    payload['crossParts'] = short_display.aliases(translated, dynamic_sources or {})
    import trial_composites
    payload['trialPeopleRules'] = trial_composites.rules(translated)
    import trial_burden_display
    payload['trialBurdenValues'] = trial_burden_display.rules(translated)
    import career_warnings
    payload['burnoutStages'] = career_warnings.rules(translated)
    payload['trialBurdenTemplates'] = trial_burden_display.templates(translated)
    import report_display
    payload['reportRules'] = report_display.rules(translated)
    payload['reportDocumentRules'] = report_display.document_rules(translated)
    import status_display
    payload['statusDomains'] = status_display.aliases(translated, (dynamic_sources or {}).get('status_domains', {}))
    import indirect_messages
    payload['bailSummaryRules'] = indirect_messages.bail_rules(translated)
    import career_display
    payload['careerCaptionRules'] = career_display.rules(translated)
    timeline_titles = (dynamic_sources or {}).get('timeline_planner_titles', set()) | (dynamic_sources or {}).get('timeline_event_titles', set())
    payload['timelineEventTitles'] = planner_display.aliases(translated, timeline_titles)
    payload['timelinePlannerTitles'] = sorted((dynamic_sources or {}).get('timeline_planner_titles', set()))
    import printed_evidence
    payload['printedLabels'] = printed_evidence.aliases(translated, (dynamic_sources or {}).get('printed_evidence', set()))
    import finance_display
    payload['financeNames'], payload['financeTemplates'], payload['financeOuter'] = finance_display.rules(
        translated, (dynamic_sources or {}).get('finance_names', set()),
        (dynamic_sources or {}).get('finance_templates', set()))
    payload['financeCategories'] = finance_display.code_rules(translated, (dynamic_sources or {}).get('finance_category', set()), finance_display.CATEGORY_KEY)
    payload['financeSources'] = finance_display.code_rules(translated, (dynamic_sources or {}).get('finance_source', set()), finance_display.SOURCE_KEY)
    import appeal_display
    payload['appealCategories'], payload['appealStandards'] = appeal_display.rules(
        translated, (dynamic_sources or {}).get('appeal_category', set()), (dynamic_sources or {}).get('appeal_standard', set()))
    import career_schedule
    payload['hearingScheduleRules'] = career_schedule.rules(translated)
    title_sources = {item.source for item in career_local_candidates if item.key == 'renderer/ArraignmentOverlay/recorded appearance title' and item.expanded == ('{0}',)}
    payload['appearanceTitles'] = [(item.source, value) for item, value in translated if item.source in title_sources]
    note_sources = {item.source for item in career_local_candidates if item.key == 'renderer/ArraignmentOverlay/recorded hearing outcome' and item.expanded}
    payload['appearanceNotePatterns'] = [_PLACEHOLDER.split(item.source) for item, value in translated if item.source in note_sources]
    body = appeal_display.RENDERER + _RENDERER
    import calendar_accessibility
    payload['versusAggravators'] = versus_display.aggravator_aliases(
        translated, (dynamic_sources or {}).get('aggravator', set()))
    import versus_sides
    payload['versusSides'] = versus_sides.aliases(entries, target)
    payload['versusSpeakers'] = versus_sides.speaker_aliases(entries, target)
    body = versus_sides.RENDERER + body
    import versus_enums as versus_enums_module
    import quoted_display
    import career_enum_display
    import career_evidence_tags
    import trial_composites
    body = career_warnings.RENDERER + trial_burden_display.RENDERER + trial_votes.RENDERER + docket_display.RENDERER + scoped_meaning.RENDERER + case_controls.RENDERER + sentence_display.RENDERER + short_display.RENDERER + trial_composites.RENDERER + report_display.RENDERER + status_display.RENDERER + indirect_messages.RENDERER + career_display.RENDERER + printed_evidence.RENDERER + finance_display.RENDERER + career_schedule.RENDERER + career_evidence_tags.RENDERER + career_enum_display.RENDERER + planner_display.RENDERER + calendar_accessibility.RENDERER + jury_elements.RENDERER + quoted_display.RENDERER + versus_enums_module.RENDERER + versus_display.RENDERER + versus_outcome.RENDERER + body
    body = deadline_display.RENDERER + offer_display.RENDERER + body
    body = portal_display.RENDERER + relationship_display.RENDERER + hearing_labels.RENDERER + body
    body += "\nexport {portalContent, portalEnum, portalAuthor};\n"
    body = body.replace('  const dynamic = dynamicDisplay(value);', '  const planner = plannerDisplay(value);\n  if (planner !== undefined) return planner;\n  const dynamic = dynamicDisplay(value);', 1)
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
        body = body.replace('return parts[1] + localize(text) + parts[3];', 'return parts[1] + localizeCore(text) + parts[3];', 1)
        body = body.replace('function isText(value) {',
            'export function localize(value) { const result = localizeCore(value); if (captureAllowed) observe(value, result, captureContext); return result; }\nfunction isText(value) {')
        body = body.replace('function renderProps(type, props) {', 'function renderPropsCore(type, props) {')
        body = body.replace('function translated(factory) {', r'''function renderProps(type, props) {
  const tag = typeof type === "string" ? type : type?.[motion];
  const oldAllowed = captureAllowed, oldContext = captureContext;
  captureAllowed = !(["input", "textarea", "select", "button", "a"].includes(tag) || props?.contentEditable
    || props?.hidden || props?.['aria-hidden'] === true || props?.['aria-hidden'] === 'true'
    || props?.style?.display === 'none' || props?.style?.visibility === 'hidden'
    || /(?:^|\s)(?:hidden|invisible|sr-only)(?:\s|$)/.test(props?.className || '')
    || Object.keys(props || {}).some(k => /^on[A-Z]/.test(k)));
  captureContext = typeof tag === "string" && /^[a-z][a-z0-9-]{0,31}$/i.test(tag) ? tag : undefined;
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
    body += "\nexport {plannerMinutes, plannerWitnessDetail, docketJudge, docketTitle, careerPrepRole, careerWitnessRole, careerChain, printedLayout, printedFit, printedScale, statusLabel, statusMusic, statusMilestone, statusSuggestion, statusShort, statusObjection, trialGlossaryParts, trialGlossaryFind, trialPeopleDescription, trialBurdenValue, careerBurnoutStage, crossPart, appealField, calendarTaskType, calendarTaskLabel};\n"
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


def build(scanned: Scan, translations: dict[str, str], target: str, output: str, *, collect_runtime: bool = False, locked_ids=()) -> int:
    """Create a validated new ASAR containing the translated presentation layer."""
    if not isinstance(target, str) or not _LOCALE.fullmatch(target):
        raise ValueError("目标语言代码无效。")
    archive = scanned._archive
    destination = Path(output)
    if destination.resolve() == archive.path.resolve() or destination.exists():
        raise ValueError("翻译包的输出位置必须是尚不存在的文件。")
    if collect_runtime:
        missing = [name for name in ('electron-main.js', 'preload.js') if name not in archive.files]
        if missing:
            raise ValueError("游戏包缺少运行时采集所需的文件：" + "、".join(missing) + "。")
    replacements = {}
    prepared = _prepare_translations(scanned, translations)
    if not prepared:
        raise ValueError("没有可应用到游戏包的译文。")
    try:
        if _fingerprint(archive.path) != scanned.fingerprint:
            raise ValueError("游戏包在扫描后已发生改变。请重新扫描。")
        vendor = next(iter(scanned._imports.values()))[0][2]
        entries = [dict(entry, translation=translations.get(entry['id'], ''), locked=entry['id'] in locked_ids)
                   for entry in scanned.entries]
        facade = _localization(vendor, prepared, entries=entries, observations=list(scanned._candidates.values()) if collect_runtime else None,
                               catalog=scanned._charge_catalog, target=target, plural_suffixes=scanned._plural_suffixes,
                               dynamic_candidates=scanned._dynamic_candidates, dynamic_sources=scanned._dynamic_sources, event_candidates=scanned._event_candidates, career_local_candidates=scanned._career_local_candidates,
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
                import career_evidence_tags
                data = career_evidence_tags.patch(data, name)
                import search_patch
                data = search_patch.patch(data, name, _FACADE_NAME)
                import trial_input
                data = trial_input.patch(data, name, target)
                import short_display
                data = short_display.patch(data, name)
                import status_display
                data = status_display.patch(data, name)
                import scoped_meaning
                data = scoped_meaning.patch(data, name)
                import portal_display, relationship_display, hearing_labels
                data = portal_display.patch(data, name)
                data = relationship_display.patch(data, name)
                data = hearing_labels.patch(data, name)
                import case_controls
                data = case_controls.patch(data, name)
                import deadline_display
                data = deadline_display.patch(data, name)
                import notification_localize
                data = notification_localize.patch(data, name)
                import career_display
                data = career_display.patch(data, name)
                import printed_evidence
                data = printed_evidence.patch(data, name)
                import docket_display
                data = docket_display.patch(data, name)
                import planner_display
                data = planner_display.patch(data, name)
                import calendar_accessibility
                data = calendar_accessibility.patch(data, name)
                import finance_display
                data = finance_display.patch(data, name)
                import career_enum_display
                data = career_enum_display.patch(data, name)
                import career_warnings
                data = career_warnings.patch(data, name)
                import appeal_display
                data = appeal_display.patch(data, name)
                import versus_enums
                data = versus_enums.patch(data, name)
                import versus_sides
                data = versus_sides.patch(data, name)
                import versus_display
                data = versus_display.patch(data, name)
                data = glossary_patch.patch(data, name, _FACADE_NAME)
                import trial_composites
                data = trial_composites.patch(data, name, _parse, _walk, _FACADE_NAME)
                import classroom_feedback
                data = classroom_feedback.patch(data, name, _parse, _FACADE_NAME)
                import trial_votes
                data = trial_votes.patch(data, name)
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
                asset_css = name.startswith(f"{_ASSETS}/") and name.endswith(".css")
                relationship_css = asset_css and bool(re.search(r'CaseWorkspaceView-[\w-]+\.css$', name))
                if not ((fonts and asset_css) or relationship_css):
                    continue
                original = archive.read(file, name)
                styled = _add_fonts(original.decode("utf-8"), fonts, html=False).encode("utf-8") if fonts else original
                if relationship_css and b'.relationship-network' in original:
                    styled += b'\n.relationship-network .relationship-node-stats{display:flex;gap:.5rem;flex-wrap:wrap}.relationship-network .relationship-filter-select,.relationship-network .relationship-filter-select option{background-color:#111827;color:#f9fafb}\n'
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
