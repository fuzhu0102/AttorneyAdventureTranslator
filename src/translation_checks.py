"""Conservative translation rejection checks for clear reversals and duplicate conditions."""
import re

_RULING = re.compile(r'^\s*[“"\'「『(（\[]*\s*(overruled|sustained)\s*(?=[.!?。！？]|$)', re.I)
_POSITIVE = re.compile(r'(?:异议|反对)(?:意见)?\s*(?:予以|已被|被|予|应予|已经|已)?\s*(?:成立|有效|获准|准许|支持)')
_NEGATIVE = re.compile(r'(?:异议|反对)(?:意见)?\s*(?:不成立|无效|(?:已被|被|遭|予以)?驳回)|(?<!未)(?<!不)驳回\s*(?:该|此|这项|这一)?\s*(?:异议|反对)')
_CONDITION = re.compile(r'^\s*(?:[-•*]\s*)?(?:若|如果|除非|只要|假如|倘若|当.{1,20}时|在.{1,20}(?:时|情况下))')

def validate(source, translated, target, slot_meanings=None):
    """Return a concise rejection reason for an unambiguous error, else None."""
    if not isinstance(source, str) or not isinstance(translated, str) or not isinstance(target, str):
        return None
    if not target.lower().replace('_','-').startswith('zh'):
        return None
    for token, meaning in (slot_meanings or {}).items():
        if token not in source or not isinstance(meaning, str):
            continue
        slot = re.escape(token)
        if (meaning.startswith('discovery deadline phrase')
                and re.search(r'在\s*' + slot, translated)
                and not re.search(r'\b(?:on|at|by|within|before|after|during|in)\s+' + slot, source, re.I)):
            return f'{token} 已包含时间介词；请去掉紧邻占位符前的“在”，避免时间表达重复。'
        if meaning.startswith(('case number', 'case identifier', 'case caption', 'case title',
                               'criminal charge', 'list of criminal charges')):
            suffix = r'(?!\s*(?:案(?:件|号)?|一案|中|项下|所涉|有关))'
            explicit_date = r'(?:日期|时间)\s*(?:为|是|：|:)\s*' + slot + suffix
            scheduled_date = r'定于\s*' + slot + suffix
            completed_date = (r'(?<![关基])已于\s*' + slot + suffix +
                              r'[^，。；;！？!?\n案]{0,8}?(?:提交|撤回|提出|送达|提起|签署|受理|开庭|提出了)')
            if re.search(explicit_date + '|' + scheduled_date + '|' + completed_date, translated):
                return f'{token} 是案件或罪名引用，不是日期；请调整译文。'
        if (meaning.startswith(('criminal charge name', 'level of public interest'))
                and re.search(slot + r'\s*[项宗条个](?:指控|罪名|公共利益|公众关注)', translated)):
            return f'{token} 是名称或等级，不是数目。把它当作文本代入，去掉不成立的数量单位。'
        if (meaning.startswith('optional complete sentence')
                and re.search(r'(?:改期至|延期至|定于|改至|推迟至)\s*' + slot, translated)):
            return f'{token} 是可为空的完整句子，不能放在需要具体日期的位置。'
        if (meaning.startswith('applicable standard of proof')
                and re.search(slot + r'\s*(?:中?的)?每一?(?:个|项)?(?:构成)?要件', translated)):
            return f'{token} 是证明须达到的标准。请修正它与各项要件之间的修饰关系。'
    ruling = _RULING.match(source)
    if ruling:
        first = re.split(r'[。！？.!?\r\n]', translated.lstrip(' \t“"\'「『(（['), maxsplit=1)[0]
        if ruling.group(1).lower() == 'overruled' and _POSITIVE.match(first):
            return '原文驳回异议，译文却表明异议成立。'
        if ruling.group(1).lower() == 'sustained' and _NEGATIVE.match(first):
            return '原文支持异议，译文却表明异议被驳回。'
    original = [line for line in source.splitlines() if line.strip()]
    if len(original) < 2 or len(set(original)) != len(original):
        return None
    lines = translated.splitlines()
    for first, second in zip(lines, lines[1:]):
        if first != second or len(first.strip()) < 24 or not _CONDITION.match(first):
            continue
        if len(re.findall(r'[\u3400-\u9fff]', first)) < 10 or not re.search(r'[，,；;]', first):
            continue
        if re.search(r'\s{3,}|[|\t]', first):
            continue
        return '译文中同一条较长条件被连续重复，原文没有重复行。'
    return None
