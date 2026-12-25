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
    "defaultText", "detail", "details", "dialogue", "display", "displayLabel",
    "displayName", "documentText", "ending", "explanation", "failureMessage",
    "facts", "feedback", "flavorText", "guidance", "headline", "help",
    "instruction", "instructions", "intro", "line", "lines", "locationName",
    "longDescription", "name", "narration", "narrative", "note", "notes",
    "outcomeText", "paragraph", "paragraphs", "prompt", "question", "questions",
    "quote", "reason", "remark", "response", "shortDescription", "speakerName",
    "statement", "successMessage", "tagline", "teaser", "testimony", "transcript",
    "tutorialText", "verdictText", "witnessName",
})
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

    def entry(self) -> dict:
        return {
            "id": _sha(_json_bytes([self.key, self.source, self.expanded]))[:32],
            "source": self.source,
            "context": self.context,
            "key": self.key,
            "placeholders": list(dict.fromkeys(_PLACEHOLDER.findall(self.source))),
        }


def _record(dest: dict, source: str, context: str, key: str, expanded: tuple[str, ...],
            priority: int, *, sequence: bool = False, groups: dict | None = None,
            group: tuple | None = None, position: tuple[int, int] = (0, 0)) -> None:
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
    candidate = _Candidate(source, context, key, expanded, priority, mode, group, position)
    pair = source, expanded
    if group is not None and groups is not None:
        groups.setdefault(group, {})[position, pair] = candidate
    previous = dest.get(pair)
    if previous is None:
        dest[pair] = candidate
    else:
        preferred = candidate if candidate.priority > previous.priority else previous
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


def _script_candidates(data: bytes, path: str, dest: dict, groups: dict) -> list[tuple[int, int, str]]:
    tree = _parse(data, path)
    root = tree.root_node
    aliases, imports = _jsx_imports(root, data)
    screen = _CHUNK.sub("", path.rsplit("/", 1)[-1])
    if screen == "index":
        screen = "Main game"

    declarations = {}
    props = {}
    pairs = []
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
                depth: int = 0, seen: frozenset[int] = frozenset()) -> None:
        if depth > 9 or node.id in seen:
            return
        next_seen = seen | {node.id}
        literal = _literal(node, data)
        key = f"renderer/{screen}/{where}/{field}"
        context = f"{screen} • {where} • {field}"
        site = {"groups": groups, "group": group, "position": (anchor, node.start_byte)}
        if literal is not None:
            _record(dest, literal[0], context, key, literal[1], priority, **site)
            return
        candidates = []
        if node.type == "ternary_expression":
            candidates = [node.child_by_field_name(branch) for branch in ("consequence", "alternative")]
        elif node.type in {"array", "parenthesized_expression"}:
            candidates = node.named_children
            if node.type == "array" and field == "children" and priority >= 2:
                for value, tokens in _text_sequences(node, data, aliases):
                    _record(dest, value, context, key, tokens, priority, sequence=True, **site)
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
        for candidate in candidates:
            if candidate is not None:
                collect(candidate, field, where, priority, anchor, group, depth + 1, next_seen)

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
            collect(value, field, where, priority, pair.start_byte, context_group(pair, None))

    # String keys in tutorial maps are stable translation contexts.
    for pair in pairs:
        key = _name(pair.child_by_field_name("key"), data)
        if key.startswith("tut."):
            value = pair.child_by_field_name("value")
            if value is not None:
                # Tutorial keys commonly use a prefix for each exercise or screen.
                group = path, "tutorial", pair.parent.start_byte, key.rsplit(".", 1)[0]
                collect(value, "text", key, 3, pair.start_byte, group)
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
        with path.open("rb") as file:
            metadata = json.loads(archive.read(file, "package.json"))
            if metadata.get("name") != "attorney-adventure" or _HTML not in archive.files:
                raise ValueError("所选目录中的游戏包不是受支持的 Attorney Adventure。")
            if _FACADE in archive.files:
                raise ValueError("此游戏包已包含翻译。请先还原游戏原文件。")
            version = str(metadata["version"])
            for name in sorted(archive.files):
                if name.startswith(f"{_ASSETS}/") and name.endswith(".js") and not _VENDOR.match(name.rsplit("/", 1)[-1]):
                    found = _script_candidates(archive.read(file, name), name, candidates, groups)
                    if found:
                        imports[name] = found
                elif name.startswith(f"{_BUILD}/data/cases/") and name.endswith(".json"):
                    data = json.loads(archive.read(file, name))
                    _case_candidates(data, Path(name).stem, candidates, groups)
        if not imports or not candidates:
            raise ValueError("当前游戏版本的界面结构与翻译工具不兼容。")
        if len({record[2] for matches in imports.values() for record in matches}) != 1:
            raise ValueError("游戏包使用了多个不兼容的界面运行库。")
        ordered = sorted(candidates.values(), key=lambda item: (-item.priority, item.context, item.source))
        entries = [candidate.entry() for candidate in ordered]
        selected = {entry["id"]: candidate for entry, candidate in zip(entries, ordered)}
        context_groups = {group: [sites[key] for key in sorted(sites)] for group, sites in groups.items()}
        offsets = {group: {(item.position, item.source, item.expanded): index for index, item in enumerate(sites)}
                   for group, sites in context_groups.items() if len(sites) > 1}
        context_positions = {
            key: offsets[item.group][item.position, item.source, item.expanded]
            for key, item in selected.items() if item.group in offsets
        }
        return Scan(version, fingerprint, entries, archive,
                    selected, imports, context_groups, context_positions)
    except (OSError, KeyError, TypeError, UnicodeError, struct.error, json.JSONDecodeError) as error:
        raise ValueError(f"无法扫描游戏包（{path.name}）：{error}") from error

_RENDERER = r"""
const exact = new Map(localization.whole);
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

function match(value, rule) {
  const [pieces, target] = rule;
  const first = pieces[0];
  const last = pieces.at(-1);
  if (!value.startsWith(first) || !value.endsWith(last)) return;
  const limit = value.length - last.length;
  let cursor = first.length;
  if (limit < cursor) return;
  const values = [];
  for (const following of pieces.slice(1, -1)) {
    const end = value.indexOf(following, cursor);
    if (end < cursor || end + following.length > limit) return;
    values.push(value.slice(cursor, end));
    cursor = end + following.length;
  }
  values.push(value.slice(cursor, limit));
  return target.map(part => typeof part === "number"
    ? (exact.get(values[part]) ?? values[part]) : part).join("");
}

function template(value, mode) {
  if (value.length < 3 || value.length > 30000) return value;
  const sets = [head.get(value.slice(0, 2)), tail.get(value.slice(-2))];
  for (const [pivot, rules] of middle) {
    if (value.includes(pivot)) sets.push(rules);
  }
  let best = null;
  for (const rules of sets) {
    if (!rules) continue;
    for (const rule of rules) {
      if (!(rule[2] & mode)) continue;
      if (best !== null && rule[3] >= best.rank) continue;
      const result = match(value, rule);
      if (result !== undefined && (best === null || rule[3] < best.rank)) {
        best = {rank: rule[3], result};
      }
    }
  }
  return best === null ? value : best.result;
}

function localize(value) {
  if (typeof value !== "string") return value;
  const whole = exact.get(value);
  if (whole !== undefined) return whole;
  const trimmed = value.trim();
  if (trimmed !== value && exact.has(trimmed)) {
    const index = value.indexOf(trimmed);
    return value.slice(0, index) + exact.get(trimmed) + value.slice(index + trimmed.length);
  }
  return template(value, 1);
}

function isText(value) {
  return typeof value === "string" || typeof value === "number";
}

function renderChildren(children) {
  if (!Array.isArray(children)) return localize(children);
  let changed = false;
  const replacement = [];
  for (let index = 0; index < children.length; index += 1) {
    const child = children[index];
    if (isText(child) && isText(children[index + 1])) {
      const start = index;
      while (isText(children[index + 1])) index += 1;
      const group = children.slice(start, index + 1);
      const original = group.join("");
      const translated = exact.get(original) ?? template(original, 2);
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
  let localized = renderChildren(original);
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
"""


def _localization(import_path: str, translated: list[tuple[_Candidate, str]]) -> bytes:
    whole = {}
    patterns = []
    line_aliases = {}
    for item, value in translated:
        if item.expanded:
            pieces = _PLACEHOLDER.split(item.source)
            tokens = re.split(r"(\{\d+\})", value)
            rendered = [int(part[1:-1]) if _PLACEHOLDER.fullmatch(part) else part for part in tokens]
            patterns.append((pieces, rendered, item.modes))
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
    patterns.sort(key=lambda rule: -sum(len(fragment) for fragment in rule[0]))
    patterns = [(*rule, rank) for rank, rule in enumerate(patterns)]
    renderer = (
        f'import {{j as originalRuntime}} from {json.dumps(import_path)};\n'
        f'export * from {json.dumps(import_path)};\n'
    ).encode("utf-8")
    return renderer + b"const localization = " + _json_bytes({
        "whole": list(whole.items()), "templates": patterns,
    }) + b";\n" + _RENDERER.encode("utf-8")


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


def _add_fonts(stylesheet: str, fonts: str, *, html: bool | None = None) -> str:
    if html is None:
        html = bool(re.search(r"<\s*(?:!doctype\s+html|html|head|body|style)\b", stylesheet, re.IGNORECASE))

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


def build(scanned: Scan, translations: dict[str, str], target: str, output: str) -> int:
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
        facade = _localization(vendor, prepared)
        _parse(facade, _FACADE)
        replacements[_FACADE] = facade
        fonts = _fallback_fonts(target)
        with archive.path.open("rb") as file:
            for name, matches in scanned._imports.items():
                data = archive.read(file, name)
                for start, end, _ in sorted(matches, reverse=True):
                    data = data[:start] + json.dumps(f"./{_FACADE_NAME}").encode("ascii") + data[end:]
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
