"""Translate each proven accessible-toast segment before its display join."""
import re

_JOIN = re.compile(rb'(?P<out>[\w$]+)=\[(?P<obj>[\w$]+)\.title,(?P=obj)\.message\]\.map\((?P<item>[\w$]+)=>(?P=item)\.trim\(\)\)\.filter\(Boolean\)\.join\(["\']: ["\']\)')


def patch(data, path):
    if not re.search(r'(?:^|/)index-[\w-]{8}\.js$',path):return data
    valid=[]
    for match in _JOIN.finditer(data):
        tail=data[match.end():match.end()+700]
        announcement=rb'\?\.announce\('+re.escape(match.group('out'))+rb',[\w$]+\)'
        if (re.search(announcement,tail) and re.search(rb'role:["\']status["\']',tail)
                and re.search(rb'["\']aria-live["\']:',tail)):
            valid.append(match)
    if len(valid)!=1:return data
    match=valid[0];old=match.group(0);item=match.group('item')
    source=item+b'=>'+item+b'.trim()'
    if old.count(source)!=1:return data
    new=old.replace(source,item+b'=>__aatNoticeText('+item+b'.trim())',1)
    return b'import {searchLocalize as __aatNoticeText} from "./attorney-adventure-localization.js";\n'+data[:match.start()]+new+data[match.end():]
