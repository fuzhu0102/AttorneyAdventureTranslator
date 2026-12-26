"""Short, source-grounded reading cues for the standard translator and reviewer."""
import re

# These describe the source meaning. They are not replacement strings.
_SENSE_ZH = {
    'gross misdemeanor': '这是轻罪中较重的一档，仍属于轻罪。保留与普通轻罪、重罪的层级区别。',
    'diversion': '刑事案件分流处理。注意协议的签订、履行和违约，勿误作案件移送。',
    'deposition': '这里是请求法院命令证人在庭前接受正式询问并录取证言，区别于普通访谈。',
    'impeach': '庭审中用证据质疑证人或证言的可信度。玩家应能看出质疑的对象，不涉及罢免公职。',
    'practice': '这是开始执业生涯的入口。可选的是是否跟随教程，跳过教程仍进入生涯。',
    'police referral': '检察官收到警方移送的案件。与民事案源或医疗转介区分。decline 表示决定不起诉。',
    'or let': '这是玩家可选的两种操作。保留不采取行动的选项，区分行动时限与强制义务。',
    'any rational': '只问是否存在一位理性裁判者能如此认定。把要求扩展到所有裁判者会改变证明门槛。要件本身的全称量词仍须保留。',
    'prior convictions': '数字仅指陪审团将听到的前科条数，前科总数未知。',
    'likelihood': '有这种可能，保留原话把握程度。不可写成必然发生。',
    'a couple': '口头估计，约两杯，不能引申为确切计数。',
    'collect call': '由接听方承担电话费。留意玩家接到来电时谁付费，勿添加费用数额。',
    'DOL': '此处办理驾驶执照和停牌听证，DOL 指驾照主管机关，和劳动事务无关。',
    'probation': '受处分的是律师本人，涉及执业资格监管。译成缓刑会误导玩家以为律师被判了刑。',
    'decline': '检方已决定不予起诉。退回补查则尚未作决定，两种操作后果不同。',
    'offer': '刑事案件的协商提议。保留认罪与无需认罪的区别，避免商品定价或民事和解含义。',
    'continued': '审理延期的申请已经获准。这里显示的是本次开庭已改期的结果。',
    'reviewed under': '上诉争点在左，审查标准在右。连接短语应引出右侧的标准。不要填入变量的具体值。',
    'plain error': '未及时提出异议时适用的上诉审查标准。plain 描述错误明显，不是程度普通。',
    'wellness capacity': '剩余精力以小时计。休息会补充，加班会消耗，不能写成健康分数或固定上限。',
    'charge format': '这是输入格式示例，不是案件建议。说明用逗号分隔。保留示例里的英文输入和逗号，不把它们说成可识别的罪名。',
    'plea accepted': '双方已达成认罪协议。结果表示协商成功，不能译成驳回或撤销。',
    'plea rejected': '认罪协商提议未被接受。谈判历史没有说法院驳回抗辩。',
    'Practice V2': '管理执业案件的系统，pacing 指办案进度，与练习无关。',
    'discipline': '标签页显示律师自己的倦怠情况和执业纪律处分风险，和自律习惯无关。',
    'aggravated felony': '移民法中的特定犯罪类别，不能丢掉 aggravated 的限定。若要求在 entry 前核对认罪记录，指正式作出认罪答辩前，不是入境前。',
    'assignment of error': '上诉方指明原审犯了什么错误。不是系统分派任务，也不表示上诉已胜诉。',
    'preserve instruction': '通知的是己方将主张的抗辩理由，目的是保留请求法官向陪审团作相应指示的机会。不要误作当庭提出异议。',
    'photo array': '照片辨认所用的一组照片，与让真人排队供人辨认不同。保留选项原有立场。',
    'moved off': '被动摇的是陪审团原先对该方说法的信任。否定表示陪审团似乎仍然相信该方。',
    'sent the jury out': '控方最后发言，随后陪审团退庭评议。on 指听完谁的发言后退庭，并非根据谁的说法进行评议。',
    'objectionable': '此阶段这样陈述可能引来对方提出异议，尚无法官裁定。',
    'current offenses': '同次量刑所涉及的多项罪行。这里用来区别前科，不表示正在实施。',
    'sat in': '该人列席的是证人访谈，未提到开庭。',
    'welfare check': '警察到场确认当事人是否平安，与社会福利无关。保留到场、通报和入屋的时序。',
    'under the influence': '前一条件未限定致醉物。若另列酒精检测标准，不能把酒精限制倒推到前一条件。',
    'officer interviews': '被访者是警员，检察官办公室负责安排。',
    'bench risk': '出庭或排期问题可能导致法院签发拘票。风险提示不代表已经签发。',
    'competency': '被告目前能否理解诉讼、协助辩护。恢复程序针对受审能力，不判断案发时是否负刑事责任。',
    'APR': '华盛顿州律师准入及执业规则的编号，保留缩写和条号，不能当作日期。',
    'lead': '证据调查方向，冒号后列出有待追查的线索。',
    'strike': '玩家可以提出异议让法院审查，也可以不反对这次排除。最后的 or 分隔玩家的两种选择。',
    'advocacy': '这里是控方发表结案陈词，涉及论辩的正当界限，不是站在被告一方进行辩护。',
    'intake': '在押的是嫌疑人，案件在“案件受理”页等候处理。Intake 不是羁押场所。看守所只执行释放，不作起诉决定。',
    'change of plea': '变更先前的答辩，不是法院改判。enter a plea 是正式作出答辩，enter an agreement 是达成协议。保留无需答辩的区别。',
    'rest on': '论证所依赖的依据。rest on 相当于 rely on，不能由此推断庭审或发言结束。',
    'rest the case': '举证一方表示不再提出证据，接下来进入下一庭审阶段。法庭没有暂停审理。',
    'per-se limit': '酒精检测值的法定阈值。区分读数与采样时限，不能据此直接断定有罪。',
    'one hundredth over': '指检测读数高出 0.01，不能写成相对百分比增幅。',
    'reporting conditions': '审前释放条件，指被告按要求报到。没有索要书面报告，也未说明频率。',
    'set release': '首次出庭时决定是否释放及附加条件。时间限定的是作出决定，不是保证到时获释。',
    'take a plea': '提审时法官听取被告对指控的答辩，被告可以认罪或不认罪。未说明答辩内容。',
    'received': '法官在裁定证据能否采纳。区分是否准许作为证据与证明力高低，保留否定。',
    'struck': '日程中原定事项被取消，变量依次为事项与案号。不能据此推断判决结果。',
    'quarter hour': '一刻钟为15分钟。an hour and a quarter 共75分钟。保留时间先后和参照点。',
    'log button': '最后一步的按钮把本次出庭结果记入案卷，不是打开日志。',
    'advocacy risk': '出庭时采取该主张的风险等级，控方和辩方均可见，不应限定为辩护方。',
    'remove': '题目问在哪个法院审理，移送的是案件。不要与法官回避混同，也不要替玩家判断选项对错。',
}


def _readings(source, key, role):
    """Yield a source phrase, its sense and optional Chinese signs of a conflict."""
    def match(pattern):
        return re.search(pattern, source, re.I)

    trial = key.startswith(('renderer/TrialView/', 'renderer/VersusApp/'))
    case = key.startswith('renderer/CaseWorkspaceView/')
    if (key.startswith(('renderer/Main game/game data', 'renderer/ArraignmentOverlay/')) and
            match(r'\breporting\b') and match(r'\b(?:no-contact order|no new law violations|conditions of release)\b')):
        yield ('reporting conditions', 'Defendant check-in requirement for pretrial release. No frequency specified.', r'报告|汇报|报道')
    if case and match(r'\bset release\b') and match(r'\b(?:hearing|appearance)\b'):
        yield ('set release', 'The hearing decided release terms. The deadline applies to that decision, not guaranteed release.', r'小时内(?:予以|必须)?释放|必须获释')
    if (key.startswith('renderer/ArraignmentOverlay/') or case) and match(r'^(?:the )?plea$|\btakes? (?:the |a )?plea\b'):
        yield ('take a plea', 'Arraignment. Taking the plea does not imply the defendant pleads guilty.', r'接受.{0,6}认罪|抗辩')
    if trial and match(r'\breceived\b') and match(r'\b(?:admissibility|foundation|exhibit)\b'):
        yield ('received', 'Evidence ruling. Distinguish admission from weight. Preserve negation.', r'已收到|已接收')
    if key == 'renderer/Main game/planner outcome' and match(r'\{0\} on \{1\} was struck\b'):
        yield ('struck', 'A scheduled item on a case was removed from the court calendar.', r'击中|敲击')
    if match(r'\ban hour and a quarter\b'):
        yield ('quarter hour', 'An hour and a quarter is 75 minutes. Preserve the point of reference.', r'半小时|半个小时')
    if key.startswith('renderer/ArraignmentOverlay/') and match(r'\blog button\b'):
        yield ('log button', 'Records this hearing outcome in the case file.', r'日志|查看记录')
    if key.startswith('renderer/ArraignmentOverlay/') and match(r'^advocacy risk:'):
        yield ('advocacy risk', 'Risk of taking this position in court, independent of which side the player represents.', r'辩护|辩方|检方|控方')
    if (trial and match(r'^move to remove$') and
            re.search(r'\b(?:venue|filed in federal court)\b', role, re.I)):
        yield ('remove', 'A venue option about transferring the case, not judicial recusal. Preserve the choice even if incorrect.', r'回避|撤换法官')
    if (trial or case or key.startswith('renderer/Main game/')) and match(r'\brests? on\b') and not match(r'\b(?:take a|the) rest on\b'):
        yield ('rest on', 'A claim or judgment relies on evidence or facts.', r'休庭|休息|结束举证')
    elif (trial or key.startswith('renderer/TutorialManager/')) and match(r'\b(?:rest the (?:defense|state|prosecution)|(?:defense|state|prosecution) rests)\b'):
        yield ('rest the case', 'A party finishes presenting evidence. The court is not taking a break.', r'休庭|休息|暂停审理')
    if match(r'\bper[- ]se limit\b') and match(r'\b(?:breath|blood|alcohol|BAC)\b'):
        if match(r'\bone hundredth over\b'):
            yield ('one hundredth over', 'An absolute difference of 0.01, not a percentage change.', r'百分之一|1[%％]')
        yield ('per-se limit', 'Statutory alcohol threshold. Distinguish level, margin above the limit and sampling window.', r'(?i:per[- ]se)|本身即违法|当然违法')
    if (match(r'\breferrals?\b') and
            (key.startswith('renderer/PracticeDashboard/span intake-referral-count/aria-label')
             or (key == 'renderer/PracticeDashboard/component/title' and match(r'^Referral Queue$'))
             or (key == 'renderer/OpeningIntro/game data begin/heading' and match(r'^The referrals are waiting$'))
             or (key.startswith('renderer/PracticeDashboard/') and
                 match(r'\b(?:from law enforcement|charging decision|file charges|before reviewing the referral)\b')))):
        yield ('police referral', 'Police submit a case to a prosecutor for a charging decision. Declining means not prosecuting.', r'转介|案源|不予受理')
    if match(r'\bgross misdemeanors?\b'):
        yield ('gross misdemeanor', 'A higher grade of misdemeanor, distinct from a felony.', r'重罪轻罪|轻罪重罪')
    if match(r'\b(?:pretrial diversion|diversion agreement)\b'):
        yield ('diversion', 'A criminal diversion program, not transfer to another court.', r'转移|移送')
    if match(r'\border a deposition\b') and match(r'\b(?:interviewed|witness|victim)\b'):
        yield ('deposition', 'Court-ordered formal pretrial testimony, distinct from an informal interview.', r'保全|证言笔录')
    if (match(r'\bimpeach(?:ed|ment|ing|es)?\b')
            and match(r'\b(?:witness(?:es)?|testif\w*|credibility|prior convictions?|ER 609|Giglio)\b')
            and not match(r'\b(?:president|congress|senate|officeholder)\b')):
        yield ('impeach', 'Challenging witness credibility through evidence.', r'弹劾(?!证言可信度|可信度)')
    if (key.startswith(('renderer/TutorialWelcomeScreen/', 'renderer/Main game/game data/subtitle'))
            and match(r'\b(?:into|fresh) practice\b') and not match(r'\b(?:exam|replay|MPRE)\b')):
        yield ('practice', 'Starting a legal career, with or without the tutorial.', r'练习|训练')
    if (trial or case) and match(r'\bor (?:let|waive|pass|allow)\b') and not match(r'\b(?:must|required)\b'):
        yield ('or let', 'The player can act or refrain. A time limit on one choice does not make it mandatory.', r'必须|务必|须在|否则')
    if key.startswith('renderer/TutorialManager/') and match(r'\bPractice\b') and match(r'\bdiscipline\b') and match(r'\b(?:burnout|wellness)\b'):
        yield ('discipline', 'Professional discipline of the lawyer in the Practice panel.', r'自律|练习')
    if (key.startswith(('renderer/PracticeDashboard/input referral-charges-input/', 'renderer/TutorialManager/game data pros_set_charges/'))
            and match(r'\be\.g\.\s*["“]?[A-Z][A-Za-z ]+\d?,\s*[A-Z]')):
        yield ('charge format', 'Input syntax example only. Keep the example as typed in English, including the comma. Do not imply it is a suggested or recognized charge.', r'、|，拒捕')
    if 'visible outcome label' in role.lower() and match(r'^plea\b'):
        if 'plea accepted' in role.lower():
            yield ('plea accepted', 'Negotiation succeeded. The parties reached a plea agreement.', r'驳回|撤销|被拒')
        if 'plea rejected' in role.lower():
            yield ('plea rejected', 'A negotiated plea proposal was declined. It is not a ruling on a defense.', r'抗辩|法院')
    if match(r'\baggravated felon(?:y|ies)\b') and match(r'\b(?:immigration|INA|CIMTs?|deportation)\b'):
        yield ('aggravated felony', 'Specific immigration classification. In advice on entering a plea, entry refers to the plea, not crossing a border.', r'(?<!加重)重罪|入境')
    if case and match(r'\bassignments? of error\b'):
        yield ('assignment of error', 'Alleged trial court errors raised on appeal.', r'分派|指派|分配')
    if key.endswith('VersusApp/game data/options'):
        if match(r'\bpreserve (?:the )?instruction\b'):
            yield ('preserve instruction', 'Preserve the opportunity to seek a jury instruction by giving notice.', r'(?:保留|保存)指示')
        if match(r'\b(?:the|photo) array\b'):
            yield ('photo array', 'Identification from a set of photos rather than a live lineup.', r'(?<!照片)列队辨认')
    if key == 'renderer/PracticeDashboard/span/children' and source == 'Offers':
        yield ('offer', 'Count of negotiation offers shown beside the acceptance rate.', r'报价')
    if key == 'renderer/PracticeDashboard/div/children':
        if source == 'Wellness Capacity':
            yield ('wellness capacity', 'Remaining energy reserve in hours. Replenished by rest, consumed by overtime.', r'健康值|健康分|上限')
        if match(r'\bPractice V2\b'):
            yield ('Practice V2', 'Career case management feature. Pacing is case progress, not a practice drill.', r'练习')
    if case and match(r'\bplain error\b'):
        yield ('plain error', 'Appellate review for an obvious error not preserved below.', r'普通错误|一般错误')
    if key.endswith('/game data review-referrals/detail') and match(r'\bwaiting in Intake\b') and match(r'\bjail releases\b'):
        yield ('intake', 'Intake is a work queue for the referral. The suspect is in custody. The jail releases the suspect if uncharged.', r'收押|看守所将不予指控')
    if match(r'\bprosecutorial misconduct\b') and match(r'\badvocacy\b'):
        yield ('advocacy', 'The prosecution is speaking. Advocacy here is the making of arguments by counsel.', r'辩护')
    if match(r'\bchange[- ]of[- ]plea\b|\benter (?:the|an) (?:plea|agreement) from (?:this|the) offer card\b'):
        yield ('change of plea', 'Changing a plea, not a verdict. An agreement can also be entered without a plea.', r'改判|进入协议|进入认罪')
    if match(r'\bunder the influence,? or\b') and match(r'\b(?:breath|blood) alcohol\b'):
        yield ('under the influence', 'The impairment alternative specifies no substance. Keep it distinct from the alcohol test.', r'受(?:到)?酒精影响|处于酒精影响')
    if match(r'\bofficer interviews? (?:are|is) arranged through the prosecutor'):
        yield ('officer interviews', 'The officers are being interviewed.', r'警方询问|警察讯问')
    if match(r'\bwelfare checks?\b') and not match(r'\b(?:checks? (?:for|worth) \$|benefits?|subsidy)\b'):
        yield ('welfare check', 'Police visit to check on someone’s safety.', r'福利')
    if match(r'\bbench risk\b') and key.startswith(('renderer/Main game/', 'renderer/CaseWorkspaceView/', 'renderer/TutorialManager/')):
        yield ('bench risk', 'Risk of a bench warrant. This does not mean one was issued.', r'调试|法官席|法官风险|不利裁断|法庭上的风险')
    if (match(r'\bcompetency (?:proceedings?|hearings?|evaluation|restoration|to stand trial)\b|\brestoration (?:track|commitment|treatment)\b')
            and not match(r'\b(?:professional|attorney|license) (?:competency|restoration)\b')):
        yield ('competency', 'Competence to stand trial or its restoration. Distinguish criminal responsibility at the time of the offense.', r'修复|责任能力')
    if re.search(r'\bAPR\s+\d+\b', source) and match(r'\b(?:supervis\w*|lawyer|intern|admission|attorney|practice)\b'):
        yield ('APR', 'Rule citation for admission to practice. Preserve the reference.', r'四月|4\s*月')
    if match(r'^Defense lead:\s*\{\d+\}') and key.endswith('/description'):
        yield ('lead', 'An investigative lead for the defense.', r'负责人|主管|领队')
    if trial and match(r'\bor let the strike stand\b') and match(r'\b(?:race|ethnicity|observer)\b'):
        yield ('strike', 'The player can object and have the court examine the strike, or let it stand.', r'还是维持|或者维持')
    if match(r'\b(?:could\s+any|(?:whether|if)\s+any)\s+rational\s+(?:juror|trier|fact[- ]?finder)\b'):
        yield ('any rational', 'Could at least one reasonable fact finder reach this conclusion? Check every element separately if present.', r'(?:陪审员|裁判者|认定者|裁决者).{0,5}都(?:能|可以|会)|(?:所有|每一位).{0,6}(?:陪审员|裁判者|认定者|裁决者)')
    if match(r'\{\d+\}\s+of (?:your|the|his|her|their) prior convictions\b') and match(r'\bjur(?:y|ors?)\b'):
        yield ('prior convictions', 'The number is the subset disclosed to the jury. The total number of convictions is unspecified.', r'此前有|共有|总共')
    if match(r'\b(?:likely|probably|might)\b') and not match(r'\b(?:certain|certainly|inevitabl\w*|guarantee\w*|definitely|must|will)\b'):
        yield ('likelihood', 'Keep the degree of uncertainty. A probable outcome is still uncertain.', r'必然|肯定会|必定|一定会')
    if match(r'\ba couple (?:of )?(?:drinks|beers|glasses|shots)\b'):
        yield ('a couple', 'An informal estimate near two. Preserve the witness’s imprecision.', r'多杯|好几|数杯')
    if match(r'\bcollect (?:call|line)s?\b'):
        yield ('collect call', 'The recipient pays if the call is accepted. Do not infer a dollar amount.', r'对方付费|主叫付费')
    if match(r'\bDOL\b') and ('game data license/' in key or match(r'\b(?:driver|license|licensing|licence|suspension)\b')):
        yield ('DOL', 'Driver licensing authority in this case.', r'劳工|劳动部')
    if match(r'\bprobation\b') and match(r'\b(?:disbarment|bar discipline|judicial reprimand|lawyer discipline)\b') and not match(r'\b(?:defendant|client)\b'):
        yield ('probation', 'Professional discipline of the lawyer. Distinguish supervision of a license from criminal sentencing.', r'缓刑')
    if match(r'\bdeclin(?:e|es|ed|ing)\s+(?:the |this |a )?referral\b') and match(r'\b(?:jury|information|prosecut\w*|charg\w*|filing)\b'):
        yield ('decline', 'A decision against prosecuting the referral. Sending the file back for more work leaves the decision open.', r'退回|退还|补查')
    noun = match(r'\b(?:(?:the|an?|written|formal|plea|range|outstanding|no|rejected|your|state[’\x27]s) offers?|offers? (?:card|pending|rejected|withdrawn|expired))\b')
    if (match(r'\boffers?\b') and (match(r'\bplea (?:offers?|bargaining)\b')
            or (noun and (match(r'\b(?:plea|prosecutor|defense leverage|sentencing|state[’\x27]s (?:standard-range )?offer)\b')
            or 'plea' in role.lower() or ('offer rejected' in role.lower() and match(r'\bon case\b'))
            or key.startswith('renderer/PreTrialView/')
            or (case and match(r'\boffer card\b')))))
            and not match(r'\b(?:settlement|civil|offer (?:of proof|into evidence|the exhibit))\b')):
        yield ('offer', 'A proposed resolution of a criminal case. Preserve whether a plea is required. Avoid sales jargon or treating it as a civil settlement.', r'报价|和解方案|出价|报盘')
    if trial and match(r'^Continued\.(?:\{\d+\})?$'):
        yield ('continued', 'Result of a continuance request. The trial was postponed.', r'待续|未完|继续进行')
    if case and match(r'\breviewed under\b'):
        yield ('reviewed under', 'Connects an appeal issue on the left to its standard of review on the right. Read as a compact label.', r'审阅')
    if trial and match(r'\b(?:not|never)\b.{0,28}\bmoved off\b') and match(r'\b(?:jurors?|jury)\b'):
        yield ('moved off', 'Moved away from a previously held view. Preserve negation and whose account still persuades the jury.', r'没有因|未因')
    if trial and match(r'\bsent the jury out\b') and match(r'\b(?:rebuttal|last word)\b'):
        yield ('sent the jury out', 'Closing argument ends and the jury retires. Identify the last speaker without implying what the jury believed.', r'一面之词|仅凭')
    if trial and match(r'\bobjectionable\b'):
        yield ('objectionable', 'Counsel may object to this as improper during the current trial stage.', r'不可接受|讨厌')
    if 'objection ruling' in key:
        if match(r'^overruled\b'):
            yield ('overruled', 'The judge rejects the objection.', r'(?:反对|异议)(?:有效|成立)')
        if match(r'^sustained\b'):
            yield ('sustained', 'The judge upholds the objection.', r'(?:反对|异议)(?:无效|不成立)')
    if match(r'\bmultiple current offenses\b') and 'rcw_' in key:
        yield ('current offenses', 'Offenses being sentenced together, distinguished from prior convictions.', r'现行罪|正在实施')
    if 'witness interview' in role.lower() and match(r'\bsat in\b'):
        yield ('sat in', 'The person attended the interview as an observer.', r'庭审|开庭')


def _attachment(source, meanings):
    """Only disambiguate prepositions with evidence from the bound game field."""
    for token, meaning in meanings.items():
        if not re.search(r'\b(?:on|in|for|at|by)\s+' + re.escape(token), source, re.I):
            continue
        if meaning.startswith(('case number', 'case identifier')):
            yield token, '案号', 'case reference'
        elif meaning.startswith(('case caption', 'case title')):
            yield token, '案名', 'case caption'
        elif meaning.startswith(('criminal charge', 'list of criminal charges')):
            yield token, '罪名', 'offense'


def apply(row, entry, *, review, chinese, glossary):
    source = entry['source']
    key = entry.get('key') or ''
    role = ' '.join(str(entry.get(k) or '') for k in ('field_role', 'action_context'))
    if not isinstance(key, str) or entry.get('context_kind') == 'shared':
        return
    if row.get('existing_tab_labels'):
        row['label_usage'] = ('提到操作入口时，按界面已有按钮名指引玩家。普通叙述不必照搬。' if chinese
                              else 'Use existing control labels when directing the player to click them.')
    cues, risks = [], []
    severity = entry.get('charge_severity')
    if severity in ('FELONY', 'MISDEMEANOR', 'GROSS_MISDEMEANOR'):
        note = (f'罪名表单列分类为 {severity}。Degree 是罪名的级别。只译名称并保留级别，勿把分类添进名称。'
                if chinese else f'Catalog class: {severity}. Preserve the degree in the offense name. Do not append the separate classification.')
        current = entry.get('translation', '')
        if (review and chinese and
                ((severity == 'FELONY' and '轻罪' in current) or
                 (severity != 'FELONY' and re.search(r'(?<!加)重罪', current)))):
            risks.append('译名中的轻重罪类别与游戏数据冲突。' + note)
        else:
            cues.append(note)
    bound = list(_attachment(source, entry.get('slot_meanings') or {}))
    if bound:
        refs = '、'.join(t + ' 是' + zh for t, zh, _ in bound)
        if chinese:
            note = refs + '。说清动作涉及哪个案件或罪名，勿作日期、地点。'
            if review and any(re.search(r'(?:已于|定于|时间为|日期为|在|(?<![关用属基])于)\s*' + re.escape(t) + r'(?!\s*(?:案|中|一案|项下))',
                                        entry.get('translation', '')) for t, _, _ in bound):
                risks.append(note + '代入后核对介词和量词，原义已清楚则保留。')
            else:
                cues.append(note)
        else:
            cues.append(', '.join(t + ' = ' + en for t, _, en in bound) + '. The reference is not a time or place.')
    if role.startswith('A selectable visual color or tone') and not glossary:
        cues.append('这是调色板上的色名。译成颜色名称，避免译成人物、动作、物品或植物本身。' if chinese
                    else 'Use a color name for this palette swatch.')
    for term, meaning, conflict in _readings(source, key, role):
        if term == 'impeach' and any(t.lower().startswith('impeach') for t in row.get('term_senses', {})):
            continue
        if glossary and term.casefold() in glossary.casefold():
            continue
        note = _SENSE_ZH.get(term, meaning) if chinese else meaning
        hit = review and chinese and re.search(conflict, entry.get('translation', ''))
        if hit:
            risks.append('核对“' + hit.group() + '”。' + note)
        else:
            cues.append(note)
        if len(cues) + len(risks) >= 3:
            break
    if review and chinese:
        current = entry.get('translation', '')
        for token, meaning in (entry.get('slot_meanings') or {}).items():
            if ('character count' in meaning and
                    re.search(re.escape(token) + r'\s*(?:分钟|秒钟|小时|天数)', current)):
                risks.append(token + ' 表示文本长度，核对字符数与时长单位是否混淆。')
            if ('number of criminal charges' in meaning and
                    re.search(r'案号\s*[:：]?\s*' + re.escape(token), current)):
                risks.append(token + ' 说明指控有几项，不能当作案件编号。')
            if (re.match(r'^(?:criminal )?charge(?: name| label)?(?:,|$)', meaning)
                    and re.search(re.escape(token) + r'\s*[宗项条个]', current)):
                risks.append(token + ' 代表罪名。原译在变量后使用数量单位，代入罪名后核对语法。')
            if meaning.startswith('applicable standard of proof') and re.search(re.escape(token) + r'\s*(?:中?的)?每一', current):
                risks.append(token + ' 是证明须达到的标准，不是构成要件所属的罪名。核对修饰关系。')
            if meaning.startswith('level of ') and re.search(re.escape(token) + r'\s*[宗项条个]', current):
                risks.append(token + ' 是等级，不能当作条数。')
        if 'multiple available actions' in role and re.search(r'\b(?:Demand|Request|Response)\?$', source) and re.search(r'吗[?？]', current):
            risks.append('玩家须选择提出何种要求。原译将多种行动缩成了是否提出请求。')
        if 'Evidence item title.' in role and 'during execution of the search warrant' in row.get('source', '') and '现场' not in current:
            risks.append('据同一证物说明，照片拍的是执行搜查时的现场，不能让人理解为令状文件的照片。')
    if cues:
        row['reading'] = ' '.join(cues)
    if risks:
        prior = row.get('review_check', '')
        row['review_check'] = (prior + ' ' + ' '.join(risks) +
            ' 若 current 与这一语义冲突，须 revise。').strip()
