"""Add conservative Chinese recognition to closing-argument scoring."""
import json
import re
from functools import lru_cache

from tree_sitter import Language, Parser
import tree_sitter_javascript


_HELPER = r'''const __aatZhPositive=(s,words)=>words.some(w=>s.includes(w));
const __aatZhViolation=(s,words)=>s.split(/[。！？!?；;\n]/).some(c=>words.includes(c.trim()));
'''

@lru_cache(maxsize=1)
def _language():
    return Language(tree_sitter_javascript.language())


def _parser():
    return Parser(_language())


def _walk(node):
    todo = [node]
    while todo:
        current = todo.pop()
        yield current
        todo.extend(reversed(current.named_children))


def _raw(data, node):
    return data[node.start_byte:node.end_byte]


def _string_value(data, node):
    if node is None or node.type != 'string':
        return None
    raw = _raw(data, node)
    if len(raw) < 2 or raw[:1] not in (b'"', b"'") or raw[-1:] != raw[:1]:
        return None
    body = raw[1:-1]
    if b'\\' in body:
        return None
    return body


def _js_array(words):
    return '[' + ','.join(json.dumps(word, ensure_ascii=False) for word in words) + ']'


_REGEX_WORDS = {
    'golden': ('设想你是被害人', '想象你就是受害人', '把自己放在受害人的位置',
               '設想你是被害人', '想像你就是受害人'),
    'vouch': ('我向你保证证人说的都是真的', '我保证证人说的都是真的',
              '请相信我证人说的都是真的', '我保證證人說的都是真的'),
    'sympathy': ('请同情被害人的家人', '请怜悯被害人的家人', '请可怜被害人的孩子',
                 '請同情被害人的家人'),
    'silence': ('被告没有出庭作证所以有罪', '被告拒绝作证说明他有罪',
                '被告没有作证说明她有罪', '被告沒有出庭作證所以有罪',
                '被告拒絕作證說明他有罪'),
}
_REGEX_LITERALS = {
    b'/golden/': 'golden',
    b'/vouch/': 'vouch',
    b'/sympathy/': 'sympathy',
    b'/silence/': 'silence',
}
_REGEX_LABEL_HINTS = {
    'golden': (b'golden',),
    'vouch': (b'vouch',),
    'sympathy': (b'sympathy',),
    'silence': (b'silence', b'testify'),
}
_LOCAL_EXPRESSION_TYPES = frozenset({
    'binary_expression', 'unary_expression', 'parenthesized_expression',
})
_BURDEN_WORDS = ('被告必须证明自己无罪', '被告必须证明他无罪', '被告必須證明自己無罪')
_POSITIVE_WORDS = ('合理怀疑', '合理懷疑', '辩护律师', '辯護律師', '辩方律师', '辯方律師', '合理疑点', '合理疑點')
_EVIDENCE_WORDS = ('证据', '證據', '证物', '證物', '证人', '證人', '证词', '證詞')

_DOUBT_REGEX = rb'/\b(doubt|reasonable|defense|counsel)\b/'
_EVIDENCE_REGEX = rb'/\b(evidence|exhibit|testif\w*|witness\w*|heard|told you|saw)\b/'
_SEQUENCE_REGEX = rb'/first.*second.*third/'


def _is_member_call(data, node, method, *, arg=None):
    if node is None or node.type != 'call_expression':
        return None
    function = node.child_by_field_name('function')
    args = node.child_by_field_name('arguments')
    if function is None or function.type != 'member_expression' or args is None:
        return None
    prop = function.child_by_field_name('property')
    if prop is None or _raw(data, prop) != method:
        return None
    obj = function.child_by_field_name('object')
    if obj is None:
        return None
    if arg is not None:
        if len(args.named_children) != 1:
            return None
        arg_node = args.named_children[0]
        if _raw(data, arg_node) != arg:
            return None
    return obj, args


def _regex_test(data, node, pattern):
    if node is None or node.type != 'call_expression':
        return None
    function = node.child_by_field_name('function')
    args = node.child_by_field_name('arguments')
    if function is None or function.type != 'member_expression' or args is None:
        return None
    prop = function.child_by_field_name('property')
    if prop is None or _raw(data, prop) != b'test':
        return None
    obj = function.child_by_field_name('object')
    if obj is None or obj.type != 'regex' or _raw(data, obj) != pattern:
        return None
    if len(args.named_children) != 1 or args.named_children[0].type != 'identifier':
        return None
    return obj, args.named_children[0]


def _call_label_category(data, node):
    current = node
    while current.parent is not None:
        parent = current.parent
        if parent.type in _LOCAL_EXPRESSION_TYPES:
            current = parent
            continue
        if parent.type in ('ternary_expression', 'conditional_expression') and \
                parent.named_children and parent.named_children[0].id == current.id:
            current = parent
            continue
        break
    for child in _walk(current):
        if child.type != 'string':
            continue
        value = _string_value(data, child)
        if value is None:
            continue
        lowered = value.lower()
        matched = [category for category, hints in _REGEX_LABEL_HINTS.items()
                   if any(hint in lowered for hint in hints)]
        if len(matched) == 1:
            return matched[0]
    return None


def patch(data: bytes, name: str, target: str) -> bytes:
    if not re.fullmatch(r'TrialView-[\w-]+\.js', name.rsplit('/', 1)[-1]) or not target.lower().startswith('zh'):
        return data
    try:
        text = data.decode('utf-8')
    except UnicodeError:
        return data
    if 'const __aatZhPositive=' in text:
        return data
    original = data
    parser = _parser()
    tree = parser.parse(data)
    root = tree.root_node
    if root.has_error:
        return data
    nodes = list(_walk(root))
    edits = []

    def add(node, replacement):
        edits.append((node.start_byte, node.end_byte, replacement))

    # Resolve each regex identifier by literal value or by the label beside its call.
    regex_decls = {}
    for node in nodes:
        if node.type != 'variable_declarator':
            continue
        ident, value = node.child_by_field_name('name'), node.child_by_field_name('value')
        if ident is None or ident.type != 'identifier' or value is None or value.type != 'regex':
            continue
        regex_decls.setdefault(_raw(data, ident), set()).add(_raw(data, value))
    regex_calls = {category: [] for category in _REGEX_WORDS}
    for node in nodes:
        if node.type != 'call_expression':
            continue
        function = node.child_by_field_name('function')
        args = node.child_by_field_name('arguments')
        if function is None or function.type != 'member_expression' or args is None:
            continue
        prop = function.child_by_field_name('property')
        obj = function.child_by_field_name('object')
        if prop is None or _raw(data, prop) != b'test' or obj is None or obj.type != 'identifier':
            continue
        name_raw = _raw(data, obj)
        if name_raw not in regex_decls:
            continue
        if len(args.named_children) != 1 or args.named_children[0].type != 'identifier':
            continue
        literal_categories = {_REGEX_LITERALS[value] for value in regex_decls[name_raw]
                              if value in _REGEX_LITERALS}
        if literal_categories:
            if len(literal_categories) != 1:
                continue
            category = next(iter(literal_categories))
        else:
            category = _call_label_category(data, node)
        if category is not None:
            regex_calls[category].append((node, args.named_children[0]))
    for category, calls in regex_calls.items():
        arg_names = {_raw(data, arg) for _, arg in calls}
        if len(calls) != 2 or len(arg_names) != 2:
            return data
        words = _js_array(_REGEX_WORDS[category])
        for call, arg in calls:
            arg_raw = _raw(data, arg)
            add(call, b'(' + _raw(data, call) + b'||__aatZhViolation(' + arg_raw + b',' + words.encode('utf-8') + b'))')

    # b.includes(" like ")||b.includes(" as ")
    like_or = []
    for node in nodes:
        if node.type != 'binary_expression':
            continue
        operator = node.child_by_field_name('operator')
        if operator is None or _raw(data, operator) != b'||':
            continue
        left = _is_member_call(data, node.child_by_field_name('left'), b'includes')
        right = _is_member_call(data, node.child_by_field_name('right'), b'includes')
        if left is None or right is None:
            continue
        left_obj, left_args = left
        right_obj, right_args = right
        if left_obj.type != 'identifier' or right_obj.type != 'identifier':
            continue
        if _raw(data, left_obj) != _raw(data, right_obj):
            continue
        if len(left_args.named_children) != 1 or len(right_args.named_children) != 1:
            continue
        if _string_value(data, left_args.named_children[0]) != b' like ':
            continue
        if _string_value(data, right_args.named_children[0]) != b' as ':
            continue
        like_or.append((node, left_obj))
    if len(like_or) != 1:
        return data
    node, obj = like_or[0]
    words = '["好比","犹如","猶如","如同","就像"]'.encode('utf-8')
    add(node, b'(' + _raw(data, node) + b'||__aatZhPositive(' + _raw(data, obj) + b',' + words + b'))')

    # b.includes("?")
    question_calls = []
    for node in nodes:
        matched = _is_member_call(data, node, b'includes')
        if matched is None:
            continue
        obj, args = matched
        if obj.type == 'identifier' and len(args.named_children) == 1 and \
                _string_value(data, args.named_children[0]) == b'?':
            question_calls.append((node, obj))
    if len(question_calls) != 1:
        return data
    node, obj = question_calls[0]
    add(node, b'(' + _raw(data, node) + b'||' + _raw(data, obj) + b'.includes("' +
        '？'.encode('utf-8') + b'"))')

    # /first.*second.*third/.test(b)
    sequence_calls = []
    for node in nodes:
        matched = _regex_test(data, node, _SEQUENCE_REGEX)
        if matched is not None:
            sequence_calls.append((node, matched[1]))
    if len(sequence_calls) != 1:
        return data
    call, arg = sequence_calls[0]
    arg_raw = _raw(data, arg)
    sequence_regex = '/(?:首先|第一)[\\s\\S]*(?:其次|第二)[\\s\\S]*(?:最后|第三)/'.encode('utf-8')
    add(call, b'(' + _raw(data, call) + b'||' + sequence_regex + b'.test(' + arg_raw + b'))')

    # h&&b.includes("prove")&&b.includes("innocent")
    burden = []
    for node in nodes:
        if node.type != 'binary_expression':
            continue
        operator = node.child_by_field_name('operator')
        if operator is None or _raw(data, operator) != b'&&':
            continue
        right = _is_member_call(data, node.child_by_field_name('right'), b'includes')
        left = node.child_by_field_name('left')
        if right is None or left is None or left.type != 'binary_expression':
            continue
        left_op = left.child_by_field_name('operator')
        if left_op is None or _raw(data, left_op) != b'&&':
            continue
        prove = _is_member_call(data, left.child_by_field_name('right'), b'includes')
        gate = left.child_by_field_name('left')
        if prove is None or gate is None or gate.type != 'identifier':
            continue
        right_obj, right_args = right
        prove_obj, prove_args = prove
        if right_obj.type != 'identifier' or prove_obj.type != 'identifier':
            continue
        if _raw(data, right_obj) != _raw(data, prove_obj) or _raw(data, gate) == _raw(data, right_obj):
            continue
        if len(right_args.named_children) != 1 or len(prove_args.named_children) != 1:
            continue
        if _string_value(data, right_args.named_children[0]) != b'innocent':
            continue
        if _string_value(data, prove_args.named_children[0]) != b'prove':
            continue
        burden.append((node, gate, right_obj, left.child_by_field_name('right'),
                       node.child_by_field_name('right')))
    if len(burden) != 1:
        return data
    node, gate, obj, prove_call, innocent_call = burden[0]
    words = _js_array(_BURDEN_WORDS).encode('utf-8')
    add(node, b'(' + _raw(data, gate) + b'&&((' + _raw(data, prove_call) + b'&&' +
        _raw(data, innocent_call) + b')||__aatZhViolation(' + _raw(data, obj) + b',' + words + b')))')

    # Regex positivity checks.
    for pattern, words in ((_DOUBT_REGEX, _POSITIVE_WORDS), (_EVIDENCE_REGEX, _EVIDENCE_WORDS)):
        calls = []
        for node in nodes:
            matched = _regex_test(data, node, pattern)
            if matched is not None:
                calls.append((node, matched[1]))
        if len(calls) != 1:
            return data
        call, arg = calls[0]
        add(call, b'(' + _raw(data, call) + b'||__aatZhPositive(' + _raw(data, arg) + b',' +
            _js_array(words).encode('utf-8') + b'))')

    if len(edits) != 14:
        return data
    ranges = sorted((start, end) for start, end, _ in edits)
    if any(ranges[i][1] > ranges[i + 1][0] for i in range(len(ranges) - 1)):
        return data
    for start, end, replacement in sorted(edits, reverse=True):
        data = data[:start] + replacement + data[end:]
    result = _HELPER.encode('utf-8') + data
    return result if not parser.parse(result).root_node.has_error else original
