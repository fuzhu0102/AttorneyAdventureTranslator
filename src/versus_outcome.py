"""Display-only verdict and preserved-objection localization for versus mode."""

APPEAL = '{0} objection to “{1}” ruled {2}; the record does not support it.'
VERDICTS = ('Guilty on {0}', 'not guilty on {0}', 'deadlocked on {0}')


def collect(screen, data, record, dest):
    if screen != 'VersusApp':
        return
    if all(marker in data.lower() for marker in (b'guilty on all counts.', b'anyguilty', b'not guilty on all counts.')):
        for source in ('Guilty on all counts.', 'Not guilty on all counts.',
                       'The jury could not reach a unanimous verdict.'):
            record(dest, source, 'VersusApp • verdict summary', 'renderer/VersusApp/verdict summary', (), 2, preserve_existing=True)
        for source in VERDICTS:
            record(dest, source, 'VersusApp • verdict summary', 'renderer/VersusApp/verdict summary', ('{0}',), 2, preserve_existing=True)
    if b'objection to \xe2\x80\x9c${' in data and b'the record does not support it.' in data:
        record(dest, APPEAL, 'VersusApp • preserved objection', 'renderer/VersusApp/preserved objection', ('{0}', '{1}', '{2}'), 2, preserve_existing=True)
        for source in ('sustained', 'overruled'):
            record(dest, source, 'VersusApp • objection ruling', 'renderer/VersusApp/objection ruling', (), 2, preserve_existing=True)


RENDERER = r'''
function versusOutcome(value) {
  if (typeof value !== 'string') return value;
  const appeal = /^(.+?) objection to “(.+?)” ruled (sustained|overruled); the record does not support it\.$/.exec(value);
  if (appeal) {
    const rule = versusRules.get('{0} objection to “{1}” ruled {2}; the record does not support it.');
    if (!rule) return value;
    const values = [versusExact(appeal[1]) ?? appeal[1], versusExact(appeal[2]) ?? appeal[2], versusExact(appeal[3]) ?? appeal[3]];
    return rule.replace(/\{([012])\}/g, (_,i)=>values[Number(i)]);
  }
  if (!/^(?:Guilty on |not guilty on |deadlocked on )/.test(value) || !value.endsWith('.')) return value;
  const pieces=value.slice(0,-1).split('; ');
  if (pieces.length > 3) return value;
  const translated=[];
  for (const part of pieces) {
    const match=/^(Guilty on |not guilty on |deadlocked on )(.+)$/.exec(part);
    if (!match) return value;
    const key=match[1]+'{0}', rule=versusRules.get(key), charges=versusCharges(match[2]);
    if (!rule || charges === undefined) return value;
    translated.push(rule.replace('{0}',()=>charges));
  }
  const locale=typeof localization!=='undefined' ? localization.targetLocale : '';
  const zh=/^zh(?:-|$)/i.test(locale || '');
  return translated.join(zh ? '；' : '; ') + (zh ? '。' : '.');
}
'''
