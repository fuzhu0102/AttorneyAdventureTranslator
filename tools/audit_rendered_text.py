"""Read-only aggregate audit of captured strings against the project's localizer."""
from __future__ import annotations
import argparse
import base64
from collections import Counter
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.environ.get('AUDIT_TRUSTED_SOURCE', str(Path(__file__).resolve().parents[1] / 'src')))
import backend
import game
import runtime_store

NODE_RUNNER = r'''const fs = require('fs');
(async () => {
  const data = JSON.parse(fs.readFileSync(0, 'utf8'));
  const moduleUrl = 'data:text/javascript;base64,' + data.module;
  const {localize} = await import(moduleUrl);
  const after = data.texts.map(text => localize(text));
  let before = null;
  if (data.before_module) {
    const baseline = await import('data:text/javascript;base64,' + data.before_module);
    before = data.texts.map(text => baseline.localize(text));
  }
  process.stdout.write(JSON.stringify({after, before}));
})().catch(() => { process.stderr.write('Localizer replay failed.'); process.exit(1); });'''
VENDOR = 'data:text/javascript,export%20const%20j%3D%7Bjsx%3A()%3D%3Enull%2Cjsxs%3A()%3D%3Enull%7D%3B'
_WORDS = re.compile(r'[A-Za-z]{2,}')
_HAN = re.compile(r'[\u3400-\u9fff]')
_CASE = re.compile(r'\b[A-Z]{1,8}-\d{4}-\d+\b')
_NOISE = re.compile(r'^(?:[A-Z0-9._:/()\-]{1,12}|(?:CrR|CrRLJ|RCW|GR|ER|APR|RAP)\s*[\w.()§ -]+|[A-Z]{1,8}-\d{4}-\d+)$')
_PERSON_NAME = re.compile(r'^[A-Z][a-z]+(?: [A-Z][a-z]+){1,3}$')


def read_records(path):
    total = invalid = 0
    unique = {}
    with Path(path).open('r', encoding='utf8') as file:
        for line in file:
            total += 1
            try:
                record = json.loads(line)
                text = record.get('text') if isinstance(record, dict) else None
                kind = record.get('kind', 'text') if isinstance(record, dict) else None
                if not isinstance(text, str) or not text or len(text) > 30000 or any(0xD800 <= ord(c) <= 0xDFFF for c in text) or not isinstance(kind, str):
                    raise ValueError
            except (ValueError, TypeError):
                invalid += 1
                continue
            kind = kind if kind in {'text', 'variable', 'failed', 'slot'} else 'other'
            unique.setdefault(text, set()).add(kind)
            if isinstance(record.get('template'), str) and record['template']:
                unique[text].add('template_associated')
    return total, invalid, unique


_CITATION = re.compile(r'(?i)\b(?:CrRLJ|CrR|RCW|GR|ER|APR|RAP)\s*\d[\w.()\-]*')
_PERSON = re.compile(r'\b(?:Judge|Officer|Attorney|Defendant|Mr|Mrs|Ms|Dr)\.?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\b')
_SAFE_WORDS = frozenset('the a an is are was were has have had in on for of to from by with and or not no your you this that case court hearing trial sentence charges evidence counsel client defense prosecution state judge witness jury date due past today day days ago paid checking offer plea filing discovery schedule completed scheduled waiting action question answer reason evidence guilty acquitted jury juror defendant objection count counts under will please continue file filed law'.split())


def classify(source, rendered):
    clean = source.strip()
    if _NOISE.fullmatch(clean) or not _WORDS.search(clean):
        return 'suspected_noise'
    if _PERSON_NAME.fullmatch(clean) and not any(x.lower() in _SAFE_WORDS for x in _WORDS.findall(clean)):
        return 'suspected_noise'
    stripped = _PERSON.sub('', _CITATION.sub('', _CASE.sub('', rendered)))
    english = _WORDS.findall(stripped)
    if rendered == source:
        return 'unchanged_candidate' if len(english) >= 4 else 'short_or_identifier_candidate'
    if _HAN.search(rendered) and len(english) >= 2:
        return 'mixed_language_candidate'
    return 'chinese_or_other'


def anonymized_pattern(text):
    # No user-supplied names, numbers or free-form words are emitted.
    text = _PERSON.sub(' <person> ', _CITATION.sub(' <law> ', _CASE.sub(' <case> ', text)))
    out = []
    for match in re.finditer(r'<(?:person|law|case)>|[A-Za-z]+|[\u3400-\u9fff]+|\d+|[^\w\s]', text):
        token = match.group()
        if token.startswith('<'):
            item = token
        elif token.isascii() and token.isalpha():
            item = token.lower() if token.lower() in _SAFE_WORDS else '<word>'
        elif token.isdigit():
            item = '<number>'
        elif _HAN.search(token):
            item = '<zh>'
        else:
            item = token
        if item not in ('<word>', '<zh>') or not out or out[-1] != item:
            out.append(item)
    return ' '.join(out)[:500]


def sample_differences(texts, records, before, after):
    """Keep per-sample results in memory; never serialize raw text by default."""
    return [{'source': text, 'before': previous, 'after': current,
             'kinds': records[text], 'category': classify(text, current)}
            for text, previous, current in zip(texts, before, after)]


def baseline_module(source, original, database, target):
    helper = ('import base64,sys; import audit_rendered_text as a; '
              'print(base64.b64encode(a.make_module(sys.argv[1],sys.argv[2],sys.argv[3])).decode())')
    env = dict(os.environ, AUDIT_TRUSTED_SOURCE=str(Path(source).resolve()))
    env['PYTHONPATH'] = os.pathsep.join([str(Path(__file__).resolve().parent), env.get('PYTHONPATH', '')])
    result = subprocess.run([sys.executable, '-c', helper, str(original), str(database), target],
                            env=env, capture_output=True, timeout=120, check=True)
    return result.stdout.decode('ascii').strip()


def make_module(original, database, target):
    scan = game.scan(str(original))
    with closing(sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro', uri=True)) as source, \
            closing(sqlite3.connect(':memory:')) as memory:
        source.backup(memory)
        project = object.__new__(backend.Project)
        project.scan = scan
        project.target = target
        project.entries = [dict(e, translation='', locked=False, previous='') for e in scan.entries]
        project.by_id = {e['id']: e for e in project.entries}
        @contextmanager
        def database_in_memory():
            with memory:
                yield memory
        project._database = database_in_memory
        runtime_store.restore(project)
        for ident, source_text, translation, locked in memory.execute('select id,source,translation,locked from memory where lang=?', (target,)):
            entry = project.by_id.get(ident)
            if entry and entry['source'] == source_text:
                entry.update(translation=translation, locked=bool(locked))
        prepared = game._prepare_translations(scan, {e['id']: e['translation'] for e in project.entries if e['translation']})
        return game._localization(VENDOR, prepared, target=target, catalog=scan._charge_catalog,
            plural_suffixes=scan._plural_suffixes, inline_skeletons=scan._inline_skeletons,
            static_inline_texts=scan._static_inline_texts, dynamic_candidates=scan._dynamic_candidates,
            dynamic_sources=scan._dynamic_sources, event_candidates=scan._event_candidates,
            career_local_candidates=scan._career_local_candidates, entries=project.entries)


def audit(original, database, log, target='zh-CN', *, before_source=None,
          before_original=None, before_database=None, include_patterns=False):
    total, invalid, records = read_records(log)
    module = make_module(original, database, target)
    baseline = baseline_module(before_source, before_original or original, before_database or database, target) if before_source else None
    texts = list(records)
    data = json.dumps({'module': base64.b64encode(module).decode('ascii'), 'before_module': baseline,
                       'texts': texts}, ensure_ascii=True).encode('utf8')
    result = subprocess.run(['node', '-e', NODE_RUNNER], input=data, capture_output=True, timeout=120, check=False)
    if result.returncode:
        raise RuntimeError('本地回放失败，请检查 Node 环境。')
    values = json.loads(result.stdout)
    rendered = values.get('after') if isinstance(values, dict) else None
    before = values.get('before') if isinstance(values, dict) else None
    if not isinstance(rendered, list) or len(rendered) != len(texts) or not all(isinstance(x, str) for x in rendered):
        raise RuntimeError('本地回放结果格式异常。')
    if before is not None and (not isinstance(before, list) or len(before) != len(texts) or not all(isinstance(x,str) for x in before)):
        raise RuntimeError('基线回放结果格式异常。')
    samples = sample_differences(texts, records, before if before is not None else texts, rendered)
    categories = Counter(item['category'] for item in samples)
    kinds = Counter(kind for values in records.values() for kind in values if kind != 'template_associated')
    result = {'total_lines': total, 'invalid_lines': invalid, 'valid_lines': total-invalid,
              'unique_texts': len(texts), 'duplicate_valid_lines': total-invalid-len(texts),
              'unique_texts_by_kind': dict(sorted(kinds.items())), 'candidate_categories': dict(sorted(categories.items())),
              'note': '分类仅供人工复核，可能包含误报；类型计数可重叠。'}
    if before is not None:
        transitions = Counter((classify(item['source'], item['before']), item['category']) for item in samples)
        result['comparison'] = {'changed_samples':sum(item['before'] != item['after'] for item in samples),
                                'possible_returned_to_source':sum(item['before'] != item['source'] and item['after'] == item['source'] for item in samples),
                                'possible_lost_chinese':sum(bool(_HAN.search(item['before'])) and not _HAN.search(item['after']) for item in samples),
                                'possible_new_mixed':sum(classify(item['source'],item['before']) == 'chinese_or_other' and item['category'] == 'mixed_language_candidate' for item in samples),
                                'transitions': [{'before':a,'after':b,'count':n} for (a,b),n in sorted(transitions.items())]}
    if include_patterns:
        patterns = Counter()
        for item in samples:
            if item['category'] not in ('unchanged_candidate','mixed_language_candidate'): continue
            kinds = item['kinds']
            scope = 'jsx_slot' if 'slot' in kinds else 'associated_template' if 'template_associated' in kinds else 'ordinary_text'
            patterns[(scope,item['category'],anonymized_pattern(item['after']))] += 1
        result['redacted_patterns'] = [{'scope':scope,'category':category,'pattern':pattern,'count':count}
                                       for (scope,category,pattern),count in sorted(patterns.items())]
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original', required=True, help='原版游戏根目录或 app.asar')
    parser.add_argument('--database', required=True, help='只读译文库路径')
    parser.add_argument('--log', required=True, help='显式指定的 JSONL 日志')
    parser.add_argument('--target', default='zh-CN')
    parser.add_argument('--before-source', help='可信旧版项目 src 目录；提供后逐条比较')
    parser.add_argument('--before-original', help='旧版使用的原包，默认使用同一原包')
    parser.add_argument('--before-database', help='旧版译文库快照，默认使用同一数据库')
    parser.add_argument('--patterns', action='store_true', help='输出脱敏候选模式和计数')
    args=parser.parse_args()
    print(json.dumps(audit(args.original,args.database,args.log,args.target,before_source=args.before_source,before_original=args.before_original,before_database=args.before_database,include_patterns=args.patterns),ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
