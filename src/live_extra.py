"""Additional display strings confirmed in the shipped case workspace."""

STRINGS = {
    'CaseWorkspaceView': {
        'relationships', 'resources', 'communications', 'evidence', 'depositions', 'arraignment',
        '1-4 weeks', '1-3 days', '0-2 days', '1-2 days', '2-8 weeks', '1-3 weeks',
        '2-6 weeks', '1-7 days', '2-4 weeks',
    },
}


def collect(screen, data, root, walk, literal, record, dest, path, groups):
    allowed = STRINGS.get(screen, set())
    if not allowed:
        return
    for node in walk(root):
        found = literal(node, data)
        if found is None:
            continue
        source, tokens = found
        if source in allowed and not tokens:
            record(dest, source, f'{screen} • visible label', f'renderer/{screen}/visible label', (), 3,
                   groups=groups, group=(path, 'visible label'), position=(node.start_byte, 0), preserve_existing=True)

DATE_RENDERER = r'''
function __aatZhVariant() {
  const locale=String((typeof localization!=='undefined' && localization && localization.targetLocale) || '').toLowerCase().replace(/_/g,'-');
  if (!/^zh(?:-|$)/.test(locale)) return '';
  const parts=locale.split('-');
  return parts.some(part => part==='hant' || part==='tw' || part==='hk' || part==='mo') ? 'hant' : 'hans';
}
function __aatDate(value) {
  if (typeof value !== 'string') return value;
  const variant=__aatZhVariant();
  if (!variant) return value;
  const completed = /^Completed (\d{4}) (\d{2}) (\d{2})$/.exec(value);
  if (completed) {
    const year=Number(completed[1]), month=Number(completed[2]), day=Number(completed[3]);
    if (!__aatValidDate(year,month,day)) return value;
    return '已完成：'+year+'年'+month+'月'+day+'日';
  }
  const m = /^(?:(Sun(?:day)?|Mon(?:day)?|Tue(?:sday)?|Wed(?:nesday)?|Thu(?:rsday)?|Fri(?:day)?|Sat(?:urday)?),\s+)?(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(\d{1,2})(?:,\s+(\d{4}))?$/i.exec(value);
  if (!m) return value;
  if (!m[1] && !m[4]) return value;
  const days={sun:'日',mon:'一',tue:'二',wed:'三',thu:'四',fri:'五',sat:'六'};
  const months=['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'];
  const month=months.indexOf(m[2].slice(0,3).toLowerCase())+1, day=Number(m[3]), year=m[4] ? Number(m[4]) : 2000;
  if (!__aatValidDate(year,month,day)) return value;
  if (m[1] && m[4] && new Date(Date.UTC(year,month-1,day)).getUTCDay() !== ['sun','mon','tue','wed','thu','fri','sat'].indexOf(m[1].slice(0,3).toLowerCase())) return value;
  return (m[4] ? m[4]+'年' : '')+month+'月'+day+'日'+(m[1] ? '（星期'+days[m[1].slice(0,3).toLowerCase()]+'）' : '');
}
function __aatValidDate(year,month,day) {
  if (year < 100 || year > 9999 || month < 1 || month > 12 || day < 1) return false;
  const leap = year%4 === 0 && (year%100 !== 0 || year%400 === 0);
  return day <= [31,leap?29:28,31,30,31,30,31,31,30,31,30,31][month-1];
}
function __aatCourtToday(value) {
  if (typeof value !== 'string') return value;
  const variant=__aatZhVariant();
  if (!variant) return value;
  const m = /^(Court today:\s*)?((?:[01]\d|2[0-3]):[0-5]\d) (ARRAIGNMENT|Arraignment|First Appearance)( \([^()\r\n]{1,200}\)) (Free: )((?:1[0-2]|[1-9]):[0-5]\d (?:AM|PM) - (?:1[0-2]|[1-9]):[0-5]\d (?:AM|PM)(?:; (?:1[0-2]|[1-9]):[0-5]\d (?:AM|PM) - (?:1[0-2]|[1-9]):[0-5]\d (?:AM|PM))?\.)$/.exec(value);
  if (!m) return value;
  const hearing = m[3] === 'First Appearance' ? '首次出庭' : (variant === 'hant' ? '傳訊' : '传讯');
  return (m[1] ? (variant === 'hant' ? '今日開庭：' : '今日开庭：') : '') + m[2] + ' ' + hearing + m[4] + (variant === 'hant' ? ' 空閒：' : ' 空闲：') + m[6];
}
'''
