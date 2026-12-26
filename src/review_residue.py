"""Conservative review hints for untranslated prose in Chinese translations."""
import re

_WORDS = re.compile(r"(?<![A-Za-z0-9_])[a-z]+(?:[-'][a-z]+)*(?:\s+[a-z]+(?:[-'][a-z]+)*){0,3}(?![A-Za-z0-9_])")
_NOTE = re.compile(r'[「“\"]([^」”\"]{2,60})[」”\"]\s*(?:意为|意思是|译为|翻译为)')
_PARENS = re.compile(r'[（(][^（）()]*[）)]')
_URL = re.compile(r'https?://\S+|\b[\w.-]+\.(?:com|org|net|gov|edu)(?:/\S*)?', re.I)
_MONTHS = ('January February March April May June July August September October November December').split()
_MONTH_YEAR = re.compile(r'\b(' + '|'.join(_MONTHS) + r')\s+((?:19|20)\d\d)\b', re.I)


def borrowed_date(source, current, window):
    """Find an explicit month-year shared with a reference but absent in the source."""
    if not window or '年' not in current:
        return False
    for side in ('before', 'after', 'related'):
        for ref in window.get(side, ()):
            for month, year in _MONTH_YEAR.findall(ref.get('source', '')):
                number = _MONTHS.index(month.title()) + 1
                if not re.search(year + r'\s*年\s*0?' + str(number) + r'\s*月', current):
                    continue
                if (re.search(r'\b' + month[:3], source, re.I)
                        or re.search(r'(?<!\d)0?' + str(number) + r'[-/]' + year + r'\b', source)
                        or re.search(year + r'[-/]0?' + str(number) + r'\b', source)):
                    continue
                return True
    return False

def candidates(source, current):
    if not isinstance(source, str) or not isinstance(current, str) or not re.search(r'[\u3400-\u9fff]', current):
        return []
    found=[]
    for match in _NOTE.finditer(current):
        if not re.search(r'[\u3400-\u9fff]', match.group(1)):
            found.append(match.group(0))
    masked=list(current)
    for pattern in (_PARENS, _URL):
        for match in pattern.finditer(current):
            masked[match.start():match.end()]=' '*(match.end()-match.start())
    text=''.join(masked)
    if re.search(r'例如|示例|举例|输入示例', current):
        return found[:3]
    for match in _WORDS.finditer(text):
        value=match.group().strip()
        if len(value)<4 or not re.search(r'[\u3400-\u9fff]', text[max(0,match.start()-3):match.start()]+text[match.end():match.end()+3]):
            continue
        before=current[max(0,match.start()-12):match.start()]
        after=current[match.end():match.end()+30]
        if re.match(r'\s*[（(][^）)]*[\u3400-\u9fff][^）)]*[）)]', after):
            continue
        if re.search(r'(?:名为|文件名|名叫)[“"「]?[ ]*$', before) or re.match(r'\s*(?:街|路|大道|\.\.\.|…)', after):
            continue
        if any(re.search(r'(?<![A-Za-z])'+re.escape(word)+r'(?![A-Za-z])', source) for word in (value.title(), value.upper())):
            continue
        if any(value in item for item in found):
            continue
        if value not in found:
            found.append(value)
    return found[:3]
