"""Add conservative Chinese recognition to closing-argument scoring."""
import re

_HELPER = r'''const __aatZhPositive=(s,words)=>words.some(w=>s.includes(w));
const __aatZhViolation=(s,words)=>s.split(/[。！？!?；;\n]/).some(c=>words.includes(c.trim()));
'''


def patch(data: bytes, name: str, target: str) -> bytes:
    if not re.fullmatch(r'TrialView-[\w-]+\.js', name.rsplit('/', 1)[-1]) or not target.lower().startswith('zh'):
        return data
    try:
        text = data.decode('utf-8')
    except UnicodeError:
        return data
    edits = {
        'b.includes(" like ")||b.includes(" as ")': '(b.includes(" like ")||b.includes(" as ")||__aatZhPositive(b,["好比","犹如","猶如","如同","就像"]))',
        'b.includes("?")': '(b.includes("?")||b.includes("？"))',
        '/first.*second.*third/.test(b)': '(/first.*second.*third/.test(b)||/(?:首先|第一)[\\s\\S]*(?:其次|第二)[\\s\\S]*(?:最后|第三)/.test(b))',
        'Ls.test(b)': '(Ls.test(b)||__aatZhViolation(b,["设想你是被害人","想象你就是受害人","把自己放在受害人的位置","設想你是被害人","想像你就是受害人"]))',
        'zs.test(b)': '(zs.test(b)||__aatZhViolation(b,["我向你保证证人说的都是真的","我保证证人说的都是真的","请相信我证人说的都是真的","我保證證人說的都是真的"]))',
        'Fs.test(b)': '(Fs.test(b)||__aatZhViolation(b,["请同情被害人的家人","请怜悯被害人的家人","请可怜被害人的孩子","請同情被害人的家人"]))',
        'Ws.test(b)': '(Ws.test(b)||__aatZhViolation(b,["被告没有出庭作证所以有罪","被告拒绝作证说明他有罪","被告没有作证说明她有罪","被告沒有出庭作證所以有罪","被告拒絕作證說明他有罪"]))',
        'Ws.test(s)': '(Ws.test(s)||__aatZhViolation(s,["被告没有出庭作证所以有罪","被告拒绝作证说明他有罪","被告没有作证说明她有罪","被告沒有出庭作證所以有罪","被告拒絕作證說明他有罪"]))',
        'Ls.test(s)': '(Ls.test(s)||__aatZhViolation(s,["设想你是被害人","想象你就是受害人","把自己放在受害人的位置","設想你是被害人","想像你就是受害人"]))',
        'zs.test(s)': '(zs.test(s)||__aatZhViolation(s,["我向你保证证人说的都是真的","我保证证人说的都是真的","请相信我证人说的都是真的","我保證證人說的都是真的"]))',
        'Fs.test(s)': '(Fs.test(s)||__aatZhViolation(s,["请同情被害人的家人","请怜悯被害人的家人","请可怜被害人的孩子","請同情被害人的家人"]))',
        'h&&b.includes("prove")&&b.includes("innocent")': '(h&&((b.includes("prove")&&b.includes("innocent"))||__aatZhViolation(b,["被告必须证明自己无罪","被告必须证明他无罪","被告必須證明自己無罪"])))',
        '/\\b(doubt|reasonable|defense|counsel)\\b/.test(s)': '(/\\b(doubt|reasonable|defense|counsel)\\b/.test(s)||__aatZhPositive(s,["合理怀疑","合理懷疑","辩护律师","辯護律師","辩方律师","辯方律師","合理疑点","合理疑點"]))',
        '/\\b(evidence|exhibit|testif\\w*|witness\\w*|heard|told you|saw)\\b/.test(s)': '(/\\b(evidence|exhibit|testif\\w*|witness\\w*|heard|told you|saw)\\b/.test(s)||__aatZhPositive(s,["证据","證據","证物","證物","证人","證人","证词","證詞"]))',
    }
    if any(text.count(old) != 1 for old in edits):
        return data
    for old, new in edits.items():
        text = text.replace(old, new, 1)
    # Insert before the scoring helpers, retaining the bundle's module syntax.
    anchor = 'const __aatZhPositive='
    if anchor in text:
        return data
    return (_HELPER + text).encode('utf-8')
