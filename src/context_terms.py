"""Conservative, source-local terminology hints for built-in prompts."""
import re

_FLAGS = re.IGNORECASE
_BOUNDARY_LEFT = r"(?<![A-Za-z0-9_])"
_BOUNDARY_RIGHT = r"(?![A-Za-z0-9_])"

def _pattern(text):
    return re.compile(_BOUNDARY_LEFT + text + _BOUNDARY_RIGHT, _FLAGS)

# Order is deliberately independent of source order; longer matches win.
_RULES = (
    (_pattern(r"probable\s+cause"), "Legal threshold for believing an offense occurred. Distinguish it from a possible cause of an event."),
    (_pattern(r"reasonable\s+suspicion"), "Investigative threshold distinct from probable cause."),
    (_pattern(r"beyond\s+a\s+reasonable\s+doubt"), "Trial standard of proof."),
    (_pattern(r"chain\s+of\s+custody"), "Documented handling of evidence, not detention."),
    (_pattern(r"four\s+corners\s+of\s+(?:the|an)\s+(?:affidavits?|documents?)"), "Limited to what the document itself says."),
    (_pattern(r"(?:extend|extended|extending)\s+(?:(?:a|the|this|an)\s+)?(?:plea\s+)?offers?"), "Communicate an offer."),
    (_pattern(r"constructive\s+possession"), "Control without requiring physical possession."),
    (_pattern(r"withdraw\s+as\s+counsel"), "Cease representing a client."),
    (_pattern(r"discovery"), "Exchange of case materials between parties."),
    (_pattern(r"complaining\s+witness(?:es)?"), "Witness making the complaint, not any prosecution witness."),
)
_DISCOVERY_CONTEXT = _pattern(r"(?:evidence|brady|disclosures?|discovery\s+requests?|motions?\s+to\s+compel)")
_DISCOVERY_OF = _pattern(r"discovery\s+of")
_TIME_EXTENSION = _pattern(r"(?:deadline|extension|by|until|for)")
_EPONYM = _pattern(r"Brady|Giglio|Terry|Batson|Daubert|Franks|Frye|Strickland")
_LEGAL_USE = _pattern(r"v\.|motion|challenge|violation|disclos(?:e|ure)|ledger|audit|material|rule|evidence|impeachment|hearing|stop|corroboration|adjacent")

def visible_labels(entry, placeholders, batch=()):
    """A placeholder is not evidence that the surrounding text uses the term."""
    from evidence_references import reviewed_together
    source = placeholders.sub(' ', entry['source'])
    return {term: label for term, label in entry['legal_labels'].items()
            if _pattern(re.escape(term)).search(source) and not reviewed_together(term, batch)}


def senses(source, glossary="", protected_spans=(), *, target="", context="", field_role=""):
    if not isinstance(source, str):
        return {}
    glossary = glossary if isinstance(glossary, str) else ""
    searchable = list(source)
    for start, end in protected_spans:
        searchable[start:end] = ' ' * (end - start)
    searchable = ''.join(searchable)
    matches = []
    chinese = isinstance(target, str) and target.lower().replace('_', '-').startswith('zh')
    context = context if isinstance(context, str) else ''
    field_role = field_role if isinstance(field_role, str) else ''
    contextual = searchable + ' ' + context + ' ' + field_role
    extra = []
    def local_hint(zh, en):
        return zh if chinese else en
    if chinese:
        extra.append((_pattern(r'arraign(?:ments?|ed|ing|s)?'), '宣读指控并由被告答辩的程序。区别于首次出庭、传唤和庭审。'))
        from evidence_references import political_context
        if not political_context(searchable):
            extra.append((_pattern(r'impeach(?:ment|able|ed|ing|es)?'), '对象是证人或证言的可信度，即使英文省略也成立。写清谁用什么来质疑谁，勿用易误解为罢免的“弹劾”。'))
        extra.append((_pattern(r'inculpatory'), '描述支持指控的证据。用证据指向归类，不能用“有罪”代替分类。'))
    if (_pattern(r'torts?|harmful\s+or\s+offensive\s+contact').search(contextual)
            and not _pattern(r'(?:neuropsych|test)\s+battery|battery\s+power').search(searchable)):
        extra.append((_pattern(r'battery'), local_hint(
            '民事侵权语境，指侵害身体的非法接触，包含间接接触。勿限缩成打人或写成刑事罪名。',
            'Civil tort of unlawful physical contact, including indirect contact. Do not narrow it to striking someone or imply a criminal charge.')))
    disposition = r"(?:dismiss(?:ed|es|ing|al)?)(?:\s+(?:(?:is|was|were|be|been)|(?:the|a|an|these|those)|(?:case|cases|charge|charges|action|actions|claim|claims|indictment|indictments|complaint|complaints))){0,4}\s+"
    extra.extend([
        (_pattern(r"show-?up"), local_hint('只给证人看一名嫌疑人进行辨认，与多人列队或照片组辨认不同。', 'One suspect is presented for identification, not a lineup.')),
        (_pattern(r"exculpatory"), local_hint('证据有利于被告，可能否定罪责或减轻处罚，不一定能证明无罪。', 'Evidence tending to negate guilt or mitigate punishment.')),
        (_pattern(disposition + r"without\s+prejudice"), local_hint('该驳回不排除依法再次起诉；不要译成偏见或对某方不利。', 'Dismissal does not bar refiling; this is not a reference to bias.')),
        (_pattern(disposition + r"with\s+prejudice"), local_hint('该驳回排除就同一事项再次起诉；不要译成偏见或对某方不利。', 'Dismissal bars refiling the same claim; this is not a reference to bias.')),
        (_pattern(r"line\s+of\s+questioning"), local_hint('指当前追问的主题或方向，不是让出全部发问权。', 'The current subject of questioning, not surrendering all questioning rights.')),
        (_pattern(r"plea\s+offers?"), local_hint('认罪协商方案，不涉及商品价格。', 'A proposed plea agreement, not a price quote.')),
    ])
    if 'planner-open-offer' in context:
        extra.append((_pattern(r"offer"), local_hint('此按钮打开认罪协商方案供查看，点击不等于接受。', 'View a plea offer without accepting it.')))
    if re.search(r'\b(?:jurors?|jury|peremptory|voir dire|for cause)\b', searchable, re.I) or (
            'VersusApp' in context and searchable.startswith('The challenge is ')):
        if re.search(r'\b(?:the challenge is (?:allowed|denied)|peremptory challenge|challenge for cause)\b', searchable, re.I):
            extra.append((_pattern(r'challenge'), local_hint('请求排除某名候选陪审员。裁定针对这项申请，objection 则是对申请的反对，二者结果相反。', 'A request to exclude a prospective juror. An objection to that request takes the opposing position.')))
    if re.search(r'\b(?i:prior|no|past)\s+FTAs?\b', searchable):
        extra.append((_pattern(r'FTAs?'), local_hint('此前未按时出庭的记录。不能据此断言将来不会缺席。', 'Past failures to appear, not a prediction of future attendance.')))
    if _pattern(r"(?:Strickland|outcomes?)").search(contextual):
        extra.append((_pattern(r"prejudice\s+prong"), local_hint('律师表现对案件结果的实质不利影响，与驳回是否允许再诉或个人偏见不同。', 'The material effect of counsel’s performance on the case outcome, distinct from dismissal and personal bias.')))
    if _pattern(r"(?:breath|blood|BAC|alcohol)").search(contextual):
        extra.append((_pattern(r"per(?:\s+|-)+se\s+limit"), local_hint('酒精检测的法定界限；数值高低和采样时间范围是不同判断，须对照问题保留比较方向。', 'The legal alcohol limit; measured level and sampling time are distinct. Preserve the comparison asked in the question.')))
    if 'One element of an alleged offense, not the offense name.' in field_role:
        extra.append((_pattern(r"assault"), local_hint('这是一个构成要件；不得无依据缩窄为殴打等具体行为。', 'An offense element; do not narrow it to a specific act such as a beating without evidence.')))
    if (_pattern(r'sentenc(?:e|es)').search(searchable)
            and _pattern(r'enhancements?').search(searchable)
            and _pattern(r'(?:judge|sentencing)').search(searchable)):
        extra.append((_pattern(r'sentenc(?:e|es)'), 'Court-imposed sentence or punishment, not wording.'))
    if 'Assignment of a judicial assistant, not a judge.' in field_role:
        extra.append((_pattern(r'JA'), 'Judicial assistant, not a judge.'))
    if chinese:
        # A rule can share its name with a witness in the same case.
        for term in {m.group().title() for m in _EPONYM.finditer(searchable)}:
            if re.search(r'\b(?:officer|detective|judge|deputy|mr\.?|ms\.?|mrs\.?|dr\.?|sgt\.?)\s+' + term + r'\b', searchable, re.I):
                continue
            if _LEGAL_USE.search(searchable) or (term == 'Brady' and searchable.lower() == 'brady'):
                extra.append((_pattern(term), f'判例或以判例命名的规则。保留 {term} 拼写，译出其余内容，以便与游戏内的名称对应。'))
        if 'Ground for a courtroom objection to the question.' in field_role:
            extra.extend([
                (_pattern(r"argumentative"), '异议理由。发问者在与证人争辩或借提问陈词。突出“争辩”，不得与暗示答案的诱导性提问混同。'),
                (_pattern(r"leading"), '异议理由。问题本身已向证人暗示所要的回答。'),
            ])
        if _pattern(r"(?:lawyers?|attorneys?|counsel|trial|cases?)").search(contextual):
            extra.append((_pattern(r"second\s+chair"), '辅助主办律师的次席律师，保留分工。'))
        if _pattern(r"(?:jury|guilty|not\s+guilty|returned)").search(contextual):
            extra.append((_pattern(r"verdicts?"), '陪审团作出的裁决，须与法官的判决、量刑区分。'))
    for pattern, hint in _RULES + tuple(extra):
        for match in pattern.finditer(searchable):
            phrase = source[match.start():match.end()]
            if (pattern.search(glossary)
                    or (hint == "Communicate an offer." and _pattern(r"(?:plea\s+)?offers?").search(glossary))
                    or (hint.startswith("Limited to what") and _pattern(r"four\s+corners").search(glossary))
                    or (_pattern(disposition + r"(?:with|without)\s+prejudice").fullmatch(phrase) and _pattern(r"(?:with|without)\s+prejudice").search(glossary))):
                continue
            if hint.startswith("Exchange of case") and (_DISCOVERY_OF.search(searchable) or not _DISCOVERY_CONTEXT.search(searchable)):
                continue
            if chinese and hint.startswith("Legal threshold"):
                if not _pattern(r"(?:courts?|police|arrest|warrants?|affidavits?|offen[cs]es?|crimes?|criminal|charges?|search|seizure|judges?|prosecutors?|prosecution|counsel|evidence|custody|plea|indict|trial|legal|judicial)").search(contextual):
                    continue
                hint = '指采取司法行动所需的合理根据或相当理由。涉及事实依据，不是推测事件成因。'
            elif chinese and hint.startswith("Limited to what"):
                hint = '强调审查范围仅限文书所载内容，避免纸张方位词。'
            if hint == "Communicate an offer.":
                clause_start = max(source.rfind(c, 0, match.start()) for c in '.;!?') + 1
                ends = [p for c in '.;!?' if (p := source.find(c, match.end())) >= 0]
                clause = searchable[clause_start:min(ends) if ends else len(source)]
                if _TIME_EXTENSION.search(clause):
                    continue
            matches.append((match, phrase, hint))
    matches.sort(key=lambda item: (-(item[0].end() - item[0].start()), item[0].start()))
    result, spans = {}, []
    for match, phrase, hint in matches:
        if (any(match.start() < end and start < match.end() for start, end in spans)
                and not _pattern(r"plea\s+offers?").fullmatch(phrase)):
            continue
        if phrase.casefold() in (key.casefold() for key in result):
            continue
        result[phrase] = hint
        spans.append((match.start(), match.end()))
        if len(result) == 3:
            break
    return result

def review_check(senses_map, current, target):
    if not isinstance(target, str) or not target.lower().replace('_', '-').startswith('zh') or not isinstance(current, str):
        return ''
    checks = []
    for phrase, hint in senses_map.items():
        if phrase.lower().startswith('impeach') and '弹劾' in current:
            checks.append('若“弹劾”指质疑证言可信度，须 revise。按完整分句重组，勿把动词短语直接塞进名词位置。')
        elif phrase.lower() in ('inculpatory', 'exculpatory') and re.search(r'(?:证明|认定|判决|判定|确证|宣告)(?:被告)?[有无]罪|[有无]罪证据', current):
            checks.append('核对证据方向。若只是有利于一方，勿写成已经证明有罪或无罪。保留原文明确给出的结论。')
        elif phrase.lower().startswith('arraign') and re.search('传讯|传唤', current):
            checks.append('核对是否把有答辩环节的程序误写为通知某人到场。')
        elif _pattern(r'probable\s+cause').search(phrase) and ('可能原因' in current or '可能理由' in current):
            checks.append('这里是判断是否有事实根据的法律门槛。current 若写成事件的可能原因或可能理由，须 revise，勿将其理解为因果关系。')
        elif _pattern(r'four\s+corners').search(phrase) and '四角' in current:
            checks.append('这是文书内容的范围限制。current 如按纸张角落直译，须 revise，表达只能依据文书内记载的内容。')
        elif hint.startswith('Documented handling') and '羁押链' in current:
            checks.append('核对该处是否表达证据的保管和流转，而不是人身羁押；仅在确有误解时修订。')
    return ' '.join(checks)
