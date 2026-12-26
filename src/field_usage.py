"""Short source-side evidence for a single display field, independent of neighbors."""

import re
import career_usage
import versus_usage
import procedure_usage
from slot_patterns import DISPLAY_TYPES as _SLOTS

_VERSUS = "renderer/VersusApp/"
_TRIAL_CONTROLS = {
    ("div/children", "proven"): "Caption under a continuous 0–100 score for how strongly the evidence establishes an element. It appears even at zero. Name the degree of proof, never assert success or a verdict.",
    ("div/children", "Properly framed"): "Opening statement feedback. The lawyer previewed expected evidence without arguing the case. No question was asked.",
    ("div/children", " to "): "Between examining party and witness name. It connects the side asking questions to the person being questioned, not a destination.",
    ("game data/instruction", "The question is on the floor. Object now, on a ground, or let it be answered."): "A question is pending before a witness. Opposing counsel may state a legal basis for objecting now or let the witness answer.",
    ("game data/label", "Improper character"): "Ground for objecting to improper use of character evidence under ER 404(a).",
    ("game data/question/variable", "The State offers it."): "The prosecution offers the exhibit in evidence. Use the prosecution side label, parallel to defense.",
    ("game data/text", "Admitted as {0} exhibit — “{1}.”"): "Clerk announces admission. {0} is a possessive phrase such as the prosecution’s, already including possession. {1} is the exhibit title.",
}
_FIELDS = {
    "visible enum/role": "Witness capacity. Categories: ordinary fact witness (lay), expert witness, law enforcement witness (officer, including federal agents).",
    "visible enum/severity": "Classification of a criminal offense, e.g. felony or misdemeanor.",
    "visible enum/source": "Which side or agency supplied this exhibit.",
    "visible data/case charge": "Name of an alleged offense. Preserve the degree and mental state.",
    "visible data/objection ruling": "Judge deciding an objection to a question or answer.",
    "objection ruling": "Judge deciding an objection to a question or answer.",
    "motion ruling": "Court ruling on a motion or the argument supporting it.",
    "verdict summary": "Jury decision by count. A deadlock leaves the count unresolved.",
    "game data/options": "Possible trial actions. Preserve the scope of each choice without recommending one.",
    "juror traits": "A potential juror's disposition, used to assess how they evaluate testimony.",
    "sentencing outcome": "Sentence compared with the standard sentencing range.",
    "sentencing record": "Court announcing the standard sentencing range in months.",
    "generated case file": "Pretrial file shared by federal, state and city courts. The State denotes the prosecution. Charges are allegations.",
    "court introduction": "Judge addressing the jury pool. {0} is the defendant's name. Count means charge.",
    "court speech": "Spoken courtroom record during jury selection. Distinguish prospective jurors, seated jurors and alternates. Copy the exact court rule citation.",
}
_SHARED = {
    "juror occupation": "Prospective juror's day job. Read the entire job title in its trade.",
    "juror question": "Topic or question for a potential juror during jury selection.",
    "juror question category": "Type of question in jury selection.",
}
_SPECIFIC = {
    "renderer/PracticeDashboard/hearing schedule": "Today's hearing notice. Keep clock times and client names unchanged. The hearing type may already be localized. Free denotes an available time slot.",
    "renderer/ArraignmentOverlay/recorded appearance title": "Title of a court appearance in the case history. {0} identifies the person the hearing concerns. Preserve the hearing type.",
    "renderer/CaseWorkspaceView/case overview offer": "Short status of a plea bargain. Pending awaits a response. Acceptance of the offer precedes the change-of-plea hearing and sentencing.",
    "renderer/CaseWorkspaceView/court deadline": "Calendar badge. {0} is the hearing title. In the countdown, the number before d is days remaining and the final value is the hearing date. Keep all placeholders.",
    "renderer/career/visible evidence tag": "Short category tag in the evidence audit log. Interpret as the nature, source or evidentiary use of the item. Preserve recognizable forensic abbreviations.",
    "renderer/career/visible evidence type": "Type of evidence on an exhibit card and in the case file filter. Use a concise evidentiary category. Physical means tangible evidence, digital means electronic evidence.",
    "renderer/CaseWorkspaceView/visible data/display branch label": "Case workspace status or issue. For plea negotiations, extended to defense means the offer was sent to opposing counsel.",
    "renderer/PracticeDashboard/visible data/display branch label": "Professional wellbeing or practice status on a lawyer's dashboard.",
    "renderer/TrialView/visible data/display branch label": "Ground for a trial objection. Preserve evidence rule citations.",
    "renderer/VersusApp/visible data/display branch label": "Jury selection. Struck means removed from the panel by the named party.",
    "renderer/Main game/planner action": "Short name of a lawyer's scheduled activity. A continuance postpones a hearing. Depositions are sworn testimony outside trial.",
    "renderer/Main game/planner outcome": "End-of-day report on work performed. Preserve whether a request was filed, granted or merely planned. Paralegal bonuses affect game progress.",
    "renderer/Main game/planner suffix": "Extra effect of a scheduled action on bargaining leverage. This sentence follows the action report.",
    "renderer/Main game/communication duration": "Activity log. {0} is the complete contact report. {1} is the number of hours spent on it. Preserve fractional hours.",
    "renderer/PracticeDashboard/planner deadline": "Today's agenda. {0} is a scheduled activity. When present, {1} is a case number, never a date.",
    "renderer/Main game/event message": "Career event or notification. Preserve who acted, the outcome, conditions and outstanding steps.",
    "renderer/TrialView/event message": "In-trial notification. Preserve the judge's ruling or jury decision and its consequences.",
    "renderer/charge catalog/name": "Criminal offense in the charge picker. Keep the degree and mental state distinct.",
    "renderer/elements/game data/statement": "One element the prosecution must prove. Fits a numbered list in jury instructions.",
    "renderer/elements/game data/label": "Short name of a legal element of an offense, also inserted into oral arguments.",
    "renderer/Main game/game data/investigatorNotes": "Investigator's note. Preserve attribution and uncertainty.",
    "renderer/Main game/game data/washington": "Washington State law explained in the game's legal reference.",
    "renderer/PracticeDashboard/deadline": "Case deadline. Preserve the triggering event and the last permissible time.",
}
_CAREER = {
    "category": "Case preparation task category. Filing means submitting documents to court.",
    "priority": "Priority of a case preparation task.",
    "tab": "Short case workspace tab. Discovery is the exchange of evidence. Experts refers to expert witnesses.",
    "investigation": "Investigation area or action. Follow-up means further inquiries.",
    "chainOfCustody": "Continuity of an exhibit's chain of custody. Distinguish intact, questionable and broken.",
    "standardOfReview": "Appellate standard of review. Use established US appellate terminology.",
    "personality": "Short description of a judge's temperament.",
    "taskType": "Category of work booked on a lawyer's calendar.",
    "mitigation": "Wellbeing activity for managing stress or burnout.",
}


def unpack_referral(entry):
    """Disambiguate the two subjects of the generated intake notice for the model."""
    key = entry.get("key")
    source = entry.get("source", "")
    if key not in {"renderer/Main game/referral summary", "renderer/PracticeDashboard/game data/line"}:
        return None
    parts = re.fullmatch(
        r"\{0\} (suspect is|suspects are) held on a referral"
        r"( in Intake — file or release by \{1\}\.| waiting in Intake\. File charges or release by \{1\},"
        r" or the jail releases them uncharged\.(?: \{2\} more referrals? (?:is|are) waiting\.)?)", source)
    if not parts:
        return None
    detail = key.endswith("/referral summary")
    if detail != parts[2].startswith(" waiting"):
        return None
    # The game counts pending referrals with a suspect in custody and takes
    # the earliest custody deadline. Its singular "a referral" is generic.
    singular = parts[1] == "suspect is"
    subject = "Pending police referrals in Intake: {0} " + parts[1] + " in custody."
    task = ("File criminal charges or release the suspect by {1}." if singular else
            "The earliest deadline to file criminal charges or release a suspect is {1}.")
    if not detail:
        return "Pending referrals — {0} " + parts[1] + " in custody. " + task
    consequence = " If the deadline passes without charges, the jail releases the suspect."
    suffix = parts[2].partition("uncharged.")[2]
    return subject + " " + task + consequence + suffix


def expand_display_source(entry):
    """Expand compressed UI terms when a backing field proves the intended meaning."""
    key = entry.get('key')
    source = entry.get('source', '')
    if entry.get('context_kind') == 'shared':
        return None
    wording = procedure_usage.panel_wording(key, source)
    if wording:
        return wording
    if key == 'renderer/CaseWorkspaceView/section case-needs/aria-label' and source == 'What needs you':
        # The list includes scheduled calendar events as well as unfinished actions.
        return 'Case tasks and reminders'
    if key == 'renderer/CaseWorkspaceView/game data/help' and source == 'Tends to prove guilt. Normal discovery, no special duty.':
        return 'Tends to prove guilt. Ordinary discovery applies, with no special Brady duty.'
    if key == 'renderer/CaseWorkspaceView/timeline event title' and source == 'Trust Change':
        if any(body.startswith('Client trust ') for body in entry.get('event_examples', ())):
            return 'Change in the client’s level of trust in their lawyer'
    if key == 'renderer/CaseWorkspaceView/span/children':
        # standardReductionCap and noPleaCharges.length belong to office policy.
        if source in (' · standard cap {0}% · {1} no-plea charges tracked',
                      ' · standard cap ', ' no-plea charges tracked'):
            return source.replace('standard cap', 'standard reduction limit').replace(
                'no-plea charges tracked', 'listed offenses requiring approval for dismissal')
    if key == 'renderer/career/report display' and entry.get('context') == 'Career • plea policy • trigger':
        if source.startswith('Office no-plea list:'):
            return source.replace('Office no-plea list:', 'Special approval required by prosecution policy:')
    if key == 'renderer/ArraignmentOverlay/game data/result' and source.startswith('The court notes it. {0}, so that meets it,'):
        if (entry.get('slot_meanings') or {}).get('{0}', '').startswith('complete sentence explaining the discovery deadline'):
            return source.replace('{0}, so that meets it', '{0}. The promised delivery date meets that deadline')
    if key == 'renderer/TutorialManager/game data supervision_request_sent/description' and 'they decide when the day advances' in source:
        return source.replace('they decide when the day advances', 'when the game advances to the next day, they decide whether to approve your request')
    if key == 'renderer/CaseWorkspaceView/game data/help' and 'an extended plea before defense response' in source:
        return source.replace('an extended plea before defense response', 'a plea offer already made to the defense, before the defense responds')
    return unpack_referral(entry)


def _procedure_reading(entry, key, source):
    """Give a single applicable use, without borrowing facts from adjacent cases."""
    purpose = procedure_usage.reading(key, source)
    if purpose:
        return purpose
    role = str(entry.get('field_role') or '')
    for side, player in (('prosecution', '控方'), ('defense', '辩方')):
        if not role.startswith('Player side: ' + side + '.'):
            continue
        if key.startswith('renderer/TutorialManager/'):
            return '这是给' + player + '玩家的教程。分清对方先做的事和玩家要做的事，不要挪用另一分支的指令。'
        if key.startswith('renderer/TrialView/') and 'motion to continue' in role:
            return '玩家是' + player + '律师。it 指延期审判的动议，ask 指申请延期。保留由谁放弃哪种异议、谁仍可提出申请。'
    if key.startswith('renderer/ArraignmentOverlay/'):
        kind = (entry.get('slot_meanings') or {}).get('{0}', '')
        if kind.startswith('discovery deadline phrase'):
            return '控方说明移交材料的时间。{0} 是自带介词的完整时间短语，前面别再加“在”，也不要另加期限。'
        if kind.startswith('complete sentence explaining the discovery deadline'):
            if 'so that meets it' in source:
                return '控方尚未交付报告。{0} 说明法定期限，符合要求的是承诺的时间。协商要等辩方看到报告。'
            return '控方已先交部分材料。{0} 是完整的期限规则，不能当交付日期。'
    if key.startswith('renderer/CaseWorkspaceView/'):
        if ((key.endswith('/kanban evidence discovered percentage') and source == 'Discovery')
                or (key.endswith('/game data/label') and source == 'Discovery {0}%')
                or (key.endswith('/span/children') and source == 'Case Discovery')):
            return '独立显示的百分比标签，须同时写出统计对象（证据）和状态（已发现）。按已发现件数占全部证据的比例计算，与移交、阅读无关。'
        if ((key.endswith('/game data/label') and source == 'Disclosed {0}%')
                or (key.endswith('/game data/help') and source.startswith('Share of the evidence file turned over to the defense.'))):
            return '控方案件概览。百分比按台账中已向辩方移交的条目计算。材料可能已发现但尚未交付。'
        if key.endswith('/p/children') and source.startswith(('Review documents handed over by the prosecution,', 'No discovery packets received yet.')):
            return '控辩共用的材料面板。保留原文明示的移交方向，避免把玩家限定为接收方。收件列表为空不能说明向对方移交的进度。'
        if 'no-plea charges tracked' in source:
            return ('检方审批政策短标签。数字是撤销时须特批的罪名种数，不是本案指控数或被告的答辩。'
                    + ('百分比是常规授权减幅上限。' if 'standard cap' in source else ''))
        if 'standard cap' in source or 'Reduction from filed exposure' in source:
            return '协商权限依据起诉与拟议罪名的最高刑合计差额计算减幅，和建议监禁月数分列。'
        if 'default not-guilty' in source:
            return '首次出庭待办。默认的是被告的答辩立场，法院未判无罪。保留委托人可放弃这一默认安排的条件。'
    if key.startswith('renderer/Main game/'):
        if source.startswith('Plea draft ') and 'reduction ' in source:
            return '检方把认罪协商草案送审。百分比是拟议罪名相较原指控的最高刑减幅，尚未判刑。policy 数量是触发审批的规则数。'
        if (source == 'Dr. {0}' and key.endswith('/game data/name') or
                source.startswith('Doctor,') and (re.search(r'/(?:game data )?(?:dep_exp_|cross_exp_|stmt_dexp_|dep-chemist-|cx-iverson-)', key)
                                                   or key.endswith('/game data/q') and 'paid for your time' in source)):
            return '向司法鉴定专家使用的学术称谓。此人从事实验室分析，无行医信息。若有姓名变量，保留原样。'
    if key == 'renderer/career/report display' and entry.get('context') == 'Career • plea policy • trigger':
        if source.startswith('Office no-plea list:'):
            return '检方内部审批。{0} 是拟撤销的指控，{1} 是有权签批的民选检察官姓名。'
        if source.startswith('Policy floor:'):
            return '检方协商政策下限。依次是最低监禁月数、罪名和政策依据。不是法院已判刑期。'
    if key.startswith('renderer/PreTrialView/') and source.strip('"') == 'No Deals.':
        return '庭前标题。检方已撤回所有认罪协商提议，案件将进入庭审。'
    if key.startswith(('renderer/PracticeDashboard/', 'renderer/TrialView/', 'renderer/ElectionResultsScreen/')) and source.endswith('Return to Practice'):
        return '返回律师执业界面的操作，和练习或训练无关。'


def planner_reading(entry, target):
    """Inline role evidence for fields where literal readings change the player's decision."""
    if not isinstance(target, str) or target.lower().split('-')[0] != 'zh':
        return None
    key, source = entry.get('key'), entry.get('source')
    if not isinstance(source, str):
        return None
    if entry.get('context_kind') != 'shared':
        reading = _procedure_reading(entry, key if isinstance(key, str) else '', source)
        if reading:
            return reading
        if key == 'renderer/career/report display':
            purpose = {
                'Wellness warnings': '律师工作量和身心状态的预警，说明风险或建议。',
                'Testimony advice': '律师向被告解释作证利弊。case 指控方的论证，是否有说服力不等于有无指控。answer 指反驳该论证，you 是被告。',
                'Closing argument errors': '法官指出结案陈词的问题。分清谁负有举证责任。',
                'Discovery court remarks': '法官对律师提出的证据开示请求作出评价。served 指送达文书。',
            }.get(str(entry.get('context', '')))
            if purpose:
                return purpose
        if key == 'renderer/career/report display' and str(entry.get('context', '')).startswith('Career • first appearance •'):
            if 'civil standby' in source:
                return '禁止接触令的例外。被告取回物品，执法人员在场维持秩序。第三方仅传达必要安排。'
            if 'personal recognizance' in source:
                return '法院裁定。控方不反对，被告本人具结，无需第三人担保。不要添加原文未提及的条件。'
            if 'presumption of release' in source:
                return '法院认定的是控方未推翻释放推定。变量是规则名称的缩写，后接条号。'
            if re.search(r'\bheld pending (?:bond|bail)\b', source, re.I):
                return '羁押状态。保释金尚未落实，被告仍在押，不能让玩家以为已获释。'
            if 'release conditions' in entry['context']:
                return '首次出庭时法院规定的释放条件。短标签，写清被告要做什么或不得做什么。'
            return '首次出庭时法官说明释放或羁押的理由。State 是控方，区分其主张和法院认定。相邻句可能属于相反裁定。'
        if key == 'renderer/Main game/day report next heading':
            return '日报中下一项待办的标题，下方显示任务和阻碍条件。没有翻页操作。'
        if key == 'renderer/Main game/visible status':
            # The report groups events by outcome. "docket" is its catch-all.
            section = {
                'Missed in court': '错过的庭审，标题须点明出庭或庭期',
                'What it cost you': '不利后果，如逾期、被处分、信任下降。财务收支另列',
                'What your work produced': '办案和工作成果',
                'New on the docket': '其他新增事项，包括警方移送和已执行的日程任务，不一定有开庭排期',
                'Money': '本日收支记录',
            }.get(source)
            if section:
                return '日报分栏短标题。栏内是' + section + '。'
        if key == 'renderer/Main game/game data/message':
            if source.startswith('Planner action:'):
                return '日报执行记录。日程表已执行下列任务，变量是任务名称。Planner 不是人。'
            if source.startswith('Incident referral '):
                return '警方把报案向检方移送，尚未决定是否起诉。{0} 是事件编号，非刑事案号。{1} 为移送机关，{2} 为摘要。'
        if key == 'renderer/Main game/button end-day-button/title':
            return '按钮提示需说明先查看今日日程，确认执行。先打开确认框，执行完才进入下一天。'
        if key == 'renderer/Main game/component end-day-confirm-button/children':
            return 'Begin Day 指确认执行当日安排，结束后推进日期。区分仍要执行和正在执行。'
        if (source in ('Begin Day', 'Begin Day?', 'Begin the Day') or
                'Begin Day' in source and key and key.startswith(('renderer/TutorialManager/', 'renderer/PracticeDashboard/'))):
            return 'Begin Day 是同一按钮名，指执行今天的安排。首次点击打开确认框，再次点击才消耗当日时间，完成后跨日。'
        if key in ('renderer/PracticeDashboard/span/children', 'renderer/PracticeDashboard/span/title'):
            if source in ('Gated · Supervisor confidence', 'Supervisor confidence {0}/{1}'):
                return '晋升条件。主管对玩家的信任度未达要求。短标签说明受限原因，悬停数字依次是当前值与要求值。'
        if key == 'renderer/PracticeDashboard/span/title' and source.startswith('Unpaid when this statement was taken'):
            return '月度报表里未付账单数量的悬停说明。指生成报表时尚未付清，末尾可能附出账日期。'
        if key == 'renderer/PracticeDashboard/span/children':
            if source == '{0} default':
                return '月度报表里的债务状态。数字是当时处于违约状态的债务笔数，不是累计次数。'
            if source == '{0} unpaid':
                return '月度报表里的账单状态。数字是出账时尚未支付的账单数量。'
        if key == 'renderer/PracticeDashboard/span intake-referral-count/aria-label':
            return '检方收案入口读屏文字。保留待处理状态、移送案件数和可选的在押人数。'
        if key == 'renderer/Main game/event message' and source.startswith('Win streak of '):
            return ('{0} 是连续获胜的案件数，{1} 是终结连胜的案号。' +
                    ('{2} 是审理该案的法官，before 表示由其审理。' if 'before {2}' in source else ''))
        if key == 'renderer/Main game/visible sentence/text':
            if re.match(r'^\{0\} of \{1\} witness interviews booked on \{2\}', source):
                return '证人访谈预约进度。{0} 已预约，{1} 是总数，{2} 是案号，{3} 说明还需预约多少。预约不等于已完成访谈。'
            if source.startswith('{0} Each planned action books one more'):
                return '{0} 已说明预约进度。每安排一次这项行动就多预约一场证人访谈，全部约好后任务才会从列表消失。'
        if key == 'renderer/career/report display' and re.match(r'^\{0\} witness interviews? to book on \{1\}', source):
            return '此案待预约的证人访谈。{0} 是待预约次数，{1} 是案号。'
        if key == 'renderer/JudgeTemperamentGauge/game data support_docs/label' and source == 'Program acceptances':
            return '量刑听证材料清单。此栏是项目同意接收当事人的证明材料。'
    if key == 'renderer/PracticeDashboard/span/children':
        urgency = {'High pressure': '最高档', 'Elevated': '中间档',
                   'Custody pressure': '因当事人在押，协商更紧迫'}.get(source)
        if urgency:
            return f'任务紧迫程度（{urgency}）。短标签需直接说明事情有多急。这里没有压力值，译成压力或高压会误导玩家。'
    if key == 'renderer/Main game/game data review-referrals/title' and source == 'Charging Decision Due':
        return '提示玩家须限期决定是否起诉。此时可能还有数天，不能说已经到期或已经决定起诉。'
    if key not in {'renderer/Main game/referral summary', 'renderer/PracticeDashboard/game data/line'}:
        return None
    if not re.match(r'^\{0\} suspects? (?:is|are) held on a referral ', source):
        return None
    parts = ['{0}是待处理移送案件中的在押嫌疑人总数，不代表同一案件，不能添加案件数。',
             '{1}是最早的起诉或放人期限。']
    if 'jail releases' in source:
        parts.append('逾期仍未起诉，看守所会放人。只有检方能作起诉决定。')
    if '{2} more referral' in source:
        parts.append('{2}是另外待处理的案件数。')
    return ''.join(parts)


def clarify_legal_source(entry, target):
    """Expand elliptical game English without adding facts about an unseen outcome."""
    if not isinstance(target, str) or target.lower().split('-')[0] != 'zh':
        return None
    key, text = entry.get('key'), entry.get('source')
    if not isinstance(key, str) or not isinstance(text, str):
        return None
    if (key.startswith('renderer/Main game/game data case_') and key.endswith('/description')
            and entry.get('context_kind') != 'shared' and 'negotiating (or trying) to' in text):
        return text.replace('negotiating (or trying) to', 'negotiating (or attempting to negotiate) to')
    expanded = career_usage.expand(entry)
    if expanded:
        return expanded
    if key == 'renderer/PracticeDashboard/div/children' and text == 'Wellness Capacity':
        return 'Remaining energy reserve, measured in hours'
    if key == 'renderer/VersusApp/game data/options' and re.fullmatch(r'Notice now\s*—\s*preserve instruction', text, re.I):
        return 'Give notice of the defense now — preserve the right to request a jury instruction'
    if entry.get('context_kind') != 'shared':
        result = entry.get('field_role') or ''
        if result.startswith('Visible outcome label for the recorded result: plea '):
            if 'plea accepted.' in result and text == 'Plea struck':
                return 'Plea agreement reached'
            if 'plea rejected.' in result and text == 'Plea rejected':
                return 'Plea negotiation offer rejected'
        meanings = entry.get('slot_meanings') or {}
        for token, meaning in meanings.items():
            if meaning in ('case number', 'case number or case identifier') and re.search(
                    r'\b(?:filed|deposed|entered|ruling)\b', text, re.I) and ' on ' + token in text:
                return text.replace(' on ' + token, ' in case ' + token)
        role = entry.get('field_role') or ''
        if (role.startswith('Evidence item title.') and re.search(r'warrant was (?:served|executed)', role, re.I)
                and re.fullmatch(r'Search warrant (?:photos|photographs)', text, re.I)):
            return 'Photographs of the scene during execution of the search warrant'
        if role.startswith('Courtroom decision prompt.') and 'multiple available actions' in role:
            match = re.search(r'(?:^|(?<=[.!?] ))(Demand|Request|Response|Objection|Motion)\?$', text)
            if match:
                return text[:match.start()] + 'What ' + match[1].lower() + ' would you make?'
        if key.startswith('renderer/TrialView/') and text in ('{0} G', '{0} NG'):
            return '{0} votes for ' + ('not guilty' if text.endswith(' NG') else 'guilty')
    if (key.endswith('/label') and str(entry.get('action_context', '')).startswith('Witness examination action label.')
            and text == 'Suggest alternate actor'):
        return 'Suggest that someone else may have done it'
    if key.startswith(('renderer/Main game/game data', 'renderer/VersusApp/game data')):
        # In evidence descriptions "show-up" is a noun. Never change the verb "show up".
        if re.search(r'\bshow-?up\b', text, re.I):
            return re.sub(r'\b(?:(?:one-person|single-suspect) )?show-?up(?: identification| ID)?\b',
                          'single-suspect identification', text, flags=re.I)
        if 'six-pack' in text and re.search(r'\b(?:picked|identified|photo)\b', text, re.I):
            return text.replace('six-pack', 'six-photo identification array')
    if key == 'renderer/VersusApp/p/children' and text == 'Against opposing counsel — {0}':
        return 'Computer opponent difficulty: {0}'
    if key == 'renderer/CaseWorkspaceView/div/children' and text.startswith('The 30 days to petition ran out'):
        return text.replace('to petition', 'to petition the state supreme court for review')
    if key == 'renderer/Main game/game data release-argument/title' and text.endswith('Presumption of Release'):
        return text.replace('Presumption of Release', 'Presumption in favor of pretrial release')
    if key == 'renderer/career/report display' and text == 'They are in holding until it is heard.':
        return 'The defendant remains in custody until that first appearance.'
    if key == 'renderer/Main game/game data/message' and 'The case goes on on {3}.' in text:
        return text.replace('The case goes on on {3}.', 'The case continues on the remaining charges: {3}.')
    if key == 'renderer/VersusApp/game data/remark' and 'goes back to the jury room' in text:
        return text.replace('goes back to the jury room', 'is sent to the jury room for deliberations')
    if key == 'renderer/Main game/p sitting-moves-left/children':
        return text.replace(' move', ' negotiation action', 1)
    if key.startswith(('renderer/TutorialManager/', 'renderer/PracticeDashboard/')) and 'Begin Day' in text:
        return text.replace('Begin Day', '“Start a new day”')
    if key == 'renderer/CaseWorkspaceView/div/children' and 'plea negotiations' in text.lower():
        return text.replace('restoration or dismissal track', 'process for restoring competency to stand trial or dismissing the case')
    if key == 'renderer/Main game/game data/message' and 'approved supervisor ticket' in text:
        return text.replace('an approved supervisor ticket', 'a record of approval from the supervisor')
    if key == 'renderer/Main game/game data/text array':
        return text.replace('as part of a plea posture', 'as part of its plea negotiation strategy')
    if not key.startswith(_VERSUS):
        return None
    field = key[len(_VERSUS):]
    if re.fullmatch(r'game data [am]\d+/label', field):
        return {
            'Weapon Enhancement': 'Sentence enhancement for a weapon',
            'IID Installed': 'Ignition interlock device installed',
            'Seat Video Alibi': 'Video showing defendant in stadium seat supports alibi',
            'Public Establishment': 'Venue open to the public',
            'Companion Non-Identification': 'Companion witness did not identify the suspect',
            'Speed Above Posted': 'Exceeded the posted speed limit',
            'Mandatory Consecutive Term': 'Sentence that must run consecutively',
        }.get(text)
    if field == 'div/children' and text == '{0} moves':
        return '{0} makes a motion'
    if field == 'component h2h-instructions-rest/children':
        return text.replace('State ', 'Raise ').replace('exception', 'objection')
    if field == 'visible data/display lookup' and re.fullmatch(r'(Female|Deeper|Lighter) \((judge|prosecution|defense)\)', text):
        return text.replace(' (', ' voice (')
    if field == 'juror traits' and text == 'Would lead the room':
        return 'Likely to lead jury deliberations'
    if field == 'game data/explanation' and re.match(r'The challenge is (allowed|denied)\b', text):
        return text.replace('The challenge is', 'The request to excuse this prospective juror is', 1)
    if field == 'game data/payoff' and text.startswith('Granted, '):
        return 'If the court grants the motion, ' + text[len('Granted, '):]
    if field == 'visible sentence/text' and '. Admitted, the jury may' in text:
        return text.replace('. Admitted, the jury may', '. If the exhibit is admitted, the jury may')
    if field == 'game data/options' and re.match(r'^(?:Argue )?OR(?: release)?(?: |$)', text):
        return re.sub(r'^(Argue )?OR(?: release)?\b',
                      lambda match: ('Request ' if match[1] else '') + 'release on personal recognizance',
                      text).replace('no FTAs', 'no prior failures to appear')
    if field == 'game data/options' and text == 'Third-party custody':
        return 'Release into the supervision of a third party'
    if field == 'game data/options' and text == 'Request $300':
        return 'Request bail of $300'
    if field == 'discovery result':
        return text.replace('Produced on this demand:', 'Disclosed in response to this demand:').replace('Already produced:', 'Already disclosed:')
    if field == 'game data/desc' and 'non-ID' in text:
        return text.replace('non-ID', 'failure to identify the suspect')
    if field == 'game data brady/label':
        return text.replace('Brady demand', 'Demand for disclosure under Brady').replace('material withheld', 'material not disclosed')
    if field == 'div/children' and text == 'Properly framed':
        return 'Appropriate opening statement'
    if field == 'visible data/case summary':
        for short, full in (
            ('Arson 2 vs. fire science', 'Second-degree arson charge challenged by fire science'),
            ('The State has motive', 'The prosecution has evidence of a motive'),
            ('Brady-withheld field notes', 'Brady requires disclosure of the field notes, but they were withheld'),
            ('showup ID', 'one-on-one identification'),
            ('hooded six-pack ID', 'witness identifying a hooded suspect from six photos'),
            ('a withheld non-ID', 'a failure to identify the suspect that went undisclosed'),
            ('withheld threats', 'undisclosed evidence of threats'),
            ('wildcard bench', 'unpredictable judge'),
        ):
            text = text.replace(short, full)
        return text
    return None


def _case_record_usage(key, source):
    if not key.startswith('renderer/Main game/game data'):
        return None
    if key.endswith('/content') and ('doc_' in key or 'disc_' in key):
        hints = ["Case document. Preserve headings, line breaks, case numbers, clock times and who did what. Keep factual limits: no implied destinations, motives or legal conclusions."]
        facts = (
            (r'accept a pecuniary', 'The official is alleged to have sought or accepted a benefit, not paid it.'),
            (r'gross misdemeanor', 'Gross misdemeanor is one offense class below felony.'),
            (r'vehicular homicide', 'The offense name alone does not establish negligence.'),
            (r'visiting judge', 'A judge temporarily assigned from another court.'),
            (r'\b(?:brother|sister)\b', 'Relative age of siblings is unspecified unless stated.'),
            (r'in currency and merchandise', 'The amount covers the cash and goods combined.'),
            (r'on completion', 'Do not infer which conditions must be completed.'),
            (r'stop sign', 'Road sign requiring a full stop.'),
            (r'driver impairment', 'Diminished ability to drive, not bodily injury.'),
            (r'cited/released', 'Police issued a citation and released the person. No court hearing is implied.'),
            (r'at the time of transport', 'Transport alone does not indicate where the person was taken.'),
            (r'\bMP \d', 'MP is a highway milepost number.'),
            (r'\bstart of my shift\b', 'The time is the beginning of the shift.'),
        )
        hints.extend(note for pattern, note in facts if re.search(pattern, source, re.I))
        return ' '.join(hints)
    if key.endswith('/definition') and 'returned with a new felony' in source:
        return 'A new felony case does not imply a second conviction.'
    if key.endswith('/text') and 'inoperative rear taillight' in source:
        return 'Officer observation. Do not infer which side of the car unless stated.'
    return None


def describe(entry):
    key = entry.get("key")
    if not isinstance(key, str):
        return None
    source = entry.get("source", "")
    if not isinstance(source, str):
        return None
    if key.startswith('renderer/TrialView/') and source.strip() in {'vs', 'NG', 'G', '{0} NG', '{0} G'}:
        return 'Juror vote estimate before trial. NG means votes for not guilty, G for guilty. The number is a projected vote count, not a verdict.'
    if (re.search(r'\bdeput(?:y|ies)\b', source, re.I)
            and not re.search(r'\b(?:sheriff|marshal|recorder|clerk|public defender)\b', source, re.I)):
        if key == 'renderer/OpeningIntro/game data boss/paragraphs' and 'director' in source:
            return 'Introduction to the public defense office. Deputies are fellow public defenders.'
        if (key == 'renderer/Main game/game data/name' and source == 'The chief deputy'
                or key.startswith('renderer/') and re.search(
                    r'\b(?:chief criminal deputy|supervising deputy|line deputy|reviewing deputy|deputy assigned when the file is charged|discovery the same deputy produced)\b',
                    source, re.I)):
            return 'Prosecutor’s office. Deputy here is a prosecuting attorney. Preserve any distinction in seniority.'
    if (key.startswith(('renderer/JudgeTemperamentGauge/', 'renderer/ArraignmentOverlay/'))
            and source.strip() in {'information', 'complaint'}):
        return 'Name of a criminal charging document. An information is a formal charge filed by the prosecutor. A complaint is the corresponding charging form in limited jurisdiction court.'
    if key.startswith('renderer/') and re.search(
            r'\b(?:by (?:an )?information|amended information|arraign(?:ed)? on the information|information (?:read|acknowledged|charging)|answer the information)\b',
            source, re.I) and re.search(r'\b(?:felon\w*|arraign\w*|plea|filed|prosecut\w*|court|charge\w*|jury|waived)\b', source, re.I):
        return 'Here information means a formal criminal charging document filed by the prosecutor. Preserve the distinction from a grand jury indictment.'
    record = _case_record_usage(key, source)
    if record:
        return record
    if key == 'renderer/Main game/petition ground':
        return "One factor for a state supreme court deciding whether to grant discretionary review of an appeal."
    if key.startswith(('renderer/Main game/', 'renderer/CaseWorkspaceView/')) and (
            'petition posture:' in source or 'Supreme Petition' in source or 'Supreme petition' in source):
        return ("Petition to the state supreme court for discretionary review of the appellate decision. "
                "It is not a request for case records. A percentage here is the predicted chance the petition is granted, "
                "not the probability of winning. Affirmed means the lower court ruling stands.")
    if key == 'renderer/Main game/p sitting-moves-left/children' and 'move' in source:
        return "Number of actions left in today's negotiation. Each play uses one action."
    if key.startswith(('renderer/TutorialManager/', 'renderer/PracticeDashboard/')) and 'Begin Day' in source:
        return "Begin Day names the same Start a new day button in the dashboard and confirmation. Opening the dialog does not advance time; confirming it does."
    if key.startswith(_VERSUS):
        if re.fullmatch(r'game data [am]\d+/label', key[len(_VERSUS):]):
            return ('Short label for a potential sentencing factor. '
                    + ('It supports an increased sentence.' if key.split('/')[-2].startswith('game data a')
                       else 'It supports a reduced sentence.'))
        if key == _VERSUS + 'div/children' and source == '{0} moves':
            return 'Motion hearing. {0} is the prosecution or the defense making the motion.'
        if key == _VERSUS + 'component h2h-instructions-rest/children':
            return 'Submit objections to jury instructions or proceed without any. State is an imperative verb. {0} counts objections; {1}, if present, is only a plural suffix.'
        if key.endswith('/visible data/display lookup') and re.fullmatch(r'(Female|Deeper|Lighter) \((judge|prosecution|defense)\)', source):
            return "Voice selector. The first word describes vocal pitch or voice type, the parenthesis identifies who speaks."
        purpose = _TRIAL_CONTROLS.get((key[len(_VERSUS):], source))
        if purpose:
            return purpose
        if key == _VERSUS + 'component voir-dire-seat/children' and source.startswith('Pass the panel — seat the first {0}'):
            return "Accept the panel and seat the first {0} remaining jurors. The slot is how many people to seat, not a seat number."
        if key == _VERSUS + 'component/subtitle' and source.startswith('Serve what a case like this'):
            return "The defense serves requests for categories of evidence it expects to exist. It does not deliver the exhibits."
        if key == _VERSUS + 'component/children' and source == 'No demands':
            return "Discovery button. Proceed without making any requests for disclosure."
        existing_status = key == _VERSUS + 'visible data/display property' and source in ('Produced', 'Not produced')
        if key != _VERSUS + 'court introduction' and not existing_status:
            detail = versus_usage.describe(entry)
            if detail:
                return detail
    elif key.startswith(('renderer/PracticeDashboard/', 'renderer/Main game/', 'renderer/CaseWorkspaceView/',
                         'renderer/JudgeTemperamentGauge/')):
        detail = career_usage.describe(entry)
        if detail:
            return detail
    label = re.sub(r"^[\s·:]+|[\s·:]+$", "", source).casefold()
    label = re.sub(r"\s*\{0\}\s*$", "", label).rstrip(" :·")
    dashboard = key.startswith("renderer/PracticeDashboard/")
    shared = entry.get("context_kind") == "shared"
    if key.startswith('renderer/Main game/game data review-referrals/'):
        if key.endswith('/title') and source == 'Charging Decision Due':
            return "Task heading. Decide whether to file charges by the stated deadline. The decision is not yet made. No deadline has necessarily passed."
        if key.endswith('/title') and source == 'Referrals Waiting':
            return "Police case referrals awaiting a charging decision; this counts referrals, not detained people."
        if key.endswith('/detail') and 'held on a referral' in source and 'jail releases' in source.casefold():
            note = ("The referral awaits a prosecutor's decision on the Intake tab. The suspects are in custody. "
                    "The prosecutor must charge or release by the deadline, or the jail releases them without charge.")
            suffix = re.search(r'uncharged\.\s*(\{\d+\})$', source)
            if suffix:
                note += " " + suffix[1] + " is a separate suffix about additional waiting referrals, not additional detained suspects."
            return note
        if key.endswith('/detail') and re.search(r'\breferrals?\b', source, re.I) and 'charging decision' in source.casefold():
            return "Pending police case referrals await a charging decision; preserve the referral count without assuming detention."
    if key == "renderer/Main game/referral summary":
        if "jail releases" in source:
            return ("Two concurrent facts, not cause and effect. Police referrals await a charging decision in the Intake tab. "
                    "{0} suspects are in custody, not physically in the intake office. "
                    "The prosecutor must charge or release by {1}. Otherwise the jail releases them without charge."
                    + (" {2} counts other pending referrals." if "{2}" in source else ""))
        if "held on a referral" in source:
            return "A police referral is pending. Suspects are in custody, not physically in the intake office."
        return "Count pending police referrals for a charging decision. Do not infer anyone is detained."
    if key == "renderer/MasterDocumentViewer/h2/children" and source.startswith("Master Docket"):
        return "Heading of the daily court hearing calendar. The date follows the separator."
    if dashboard and source == "Open Intake" and key.endswith("/children"):
        return "Open the intake queue to view referrals; this does not itself accept a case or file charges."
    if key == "renderer/Main game/planner action" and source.strip().casefold() == "review referrals":
        return "Prosecutor reviews police case referrals for a charging decision."
    if key == "renderer/PracticeDashboard/game data/line" and source.startswith("{0} {1} waiting in Intake for a charging decision"):
        return "Pending police referrals. {0} counts cases and {1} is the corresponding singular or plural referral phrase."
    if key == "renderer/CaseWorkspaceView/span/children" and source == "Count sheet":
        return "Heading above the list of individual criminal charges against the defendant."
    if key == "renderer/CaseWorkspaceView/dt/children" and source == "Offer":
        return "Label for the current plea negotiation proposal. Its status appears next to it."
    if (dashboard and key.startswith('renderer/PracticeDashboard/game data/line')
            and re.search(r'\breferrals?\b', source, re.I)
            and re.search(r'\bintake\b', source, re.I)
            and re.search(r'\bcharging decision\b', source, re.I)):
        return "Intake holds pending case referrals for a charging decision, not people detained at the office."
    if dashboard and not shared:
        if (key.endswith('/children') and re.search(r'\brecovery blocks?\b', source, re.I)) or (
                '/button schedule-recovery-' in key and re.fullmatch(r'Schedule [12]h recovery', source)):
            return "Scheduled rest or recovery time for the lawyer's wellbeing, not debt collection. Preserve hours and status."
        if key == 'renderer/PracticeDashboard/div/children' and source == 'Wellness Capacity':
            return "Wellbeing capacity shown in hours; distinct from a stress or burnout score."
        if key == 'renderer/PracticeDashboard/component/label' and source == 'Days Practiced':
            return "Number of days in the legal career, not the number of practice exercises."
        if key == 'renderer/PracticeDashboard/div/children' and 'Practice V2' in source:
            return "Practice V2 is the career and case-management simulation, not a training exercise."
        if key == 'renderer/PracticeDashboard/div/children' and re.fullmatch(r'\s*·\s*Met\s+\{0\}', source):
            return "Contact detail: {0} is the date this person was first met, not a person or location."
        if key == 'renderer/PracticeDashboard/span/children' and source == '{0}d ago':
            return "Support contact: {0} is the number of days since the last contact, not a calendar date."
        if key.startswith('renderer/PracticeDashboard/game data/line') and re.search(r'\breferrals?\b', source, re.I) and re.search(r'\b(?:intake|in custody|held)\b', source, re.I):
            return "The Intake tab lists pending police cases. Suspects are in jail. Present both facts separately without inventing a reason for detention. Keep the deadline and both choices."
        if key == 'renderer/PracticeDashboard/span intake-referral-count/aria-label':
            return "Number of police case referrals awaiting intake; any custody count refers to detained suspects, not their location in the office."
        if ((key == 'renderer/PracticeDashboard/p/children' and source in {'Wins', 'Losses'})
                or (key == 'renderer/PracticeDashboard/span/children' and source == 'Case Record')
                or key == 'renderer/PracticeDashboard/div/aria-label' and source == 'Case record breakdown'):
            return "Career litigation results for cases handled; wins and losses are case outcomes, not personal gains or financial losses."
        if key == 'renderer/PracticeDashboard/span/children' and source == 'Overall standing':
            return "Overall career reputation score on a 0–100 scale, not a rank or physical position."
        if key == 'renderer/PracticeDashboard/span/children' and source in {'High pressure', 'Elevated', 'Custody pressure'}:
            if source == 'Custody pressure':
                return "Task urgency or priority badge. Negotiation is time-sensitive because someone is in custody. No stress cost."
            level = "highest" if source == 'High pressure' else "intermediate"
            return f"Task urgency or priority badge, {level} level. Indicate how urgently to act. A literal pressure reading would be misleading. No stress cost."
    if (key == 'renderer/Main game/visible status' and source in {'No recovery blocks scheduled.', 'Days practiced'}):
        return ("Scheduled rest or recovery time for the lawyer's wellbeing, not debt collection." if source.startswith('No recovery')
                else "Number of days in the legal career, not the number of practice exercises.")
    if key == 'renderer/Main game/game data/subtitle' and source == 'Fresh practice, full tutorial support':
        return "Start a new legal career with tutorial support, not an exercise or mock case."
    if key.startswith("renderer/PracticeDashboard/") and label in {"standing", "rapport"}:
        return "Relationship score with a professional contact, not physical standing or legal standing to sue. Keep the label applicable to shared uses."
    if key.startswith("renderer/VersusApp/") and label in {"standing with the court", "defense standing with the court", "state standing with the court"}:
        return "Court's credibility rating of the lawyer or specified side, shown as a numeric score. Not a physical posture or a position on an issue."
    if (key == "renderer/CaseWorkspaceView/component/children" and source == "Hearing on {0}"
            and entry.get("slot_meanings", {}).get("{0}") == "date"):
        return "Scheduled hearing date. The adjacent control title and this label use the same date value; {0} is a date, not the subject of the hearing."
    # These are exact display fields verified against their adjacent values in the game bundle.
    if key == "renderer/CaseWorkspaceView/span/children" and source.strip() == "Rapport":
        return "Relationship or rapport score with a person, including court staff. Keep the label general across shared uses."
    if key == "renderer/CaseWorkspaceView/input/aria-label" and source == "Top-up amount":
        return "Amount requested from the client to replenish this case's retainer held in the trust account. The request may be accepted or declined."
    if key == "renderer/ExhibitArtView/component/children" and source in {"In custody", "Out of custody"}:
        return "Person's custody status, including whether a defendant is detained or at liberty. Not an exhibit's chain of custody. Keep applicable to shared uses."
    if key == "renderer/CaseWorkspaceView/div/children" and source == "Charged":
        return "Shared label used both for prosecution charging statistics and as a heading for a list of charges. Keep a short wording applicable to both."
    if key == "renderer/PracticeDashboard/span/children" and source == "Accepted":
        return "Shared label: one use counts accepted negotiation offers, not cases taken in by a court. Keep the wording general across other uses."
    if key == "renderer/PracticeDashboard/span/children" and source == "Acceptance %":
        return "Negotiation statistic: percentage of offers accepted. Preserve the percentage unit."
    if key == "renderer/PracticeDashboard/span/children" and source == "Avg Leverage":
        return "Negotiation statistic: average bargaining leverage in plea negotiations."
    if key == "renderer/PracticeDashboard/license status":
        return "Attorney discipline. Status of the lawyer's license to practice law."
    if key == "renderer/MasterDocumentViewer/docket hearing type":
        return ("Type of proceeding on the daily court calendar. Name the event. "
                "Trial readiness here is a hearing to check readiness, not a readiness score.")
    if key == "renderer/MasterDocumentViewer/th/children" and source == "Disposition":
        return "Daily calendar column indicating whether a hearing is scheduled, took place, or was never called."
    if key == "renderer/MasterDocumentViewer/span/children":
        status = {"Held": "The hearing took place.",
                  "Not called": "The scheduled time passed without the court calling the case.",
                  "Set": "The hearing is scheduled."}.get(source)
        if status:
            return "Daily hearing calendar status. " + status
    if key == "renderer/PracticeDashboard/trust account":
        return "Firm finances. Tab for client money held in a lawyer's trust account."
    if key == "renderer/PracticeDashboard/bar probation":
        return "Bar discipline. A license status allowing supervised legal practice. Criminal sentencing terms would be misleading."
    if key == "renderer/CaseWorkspaceView/span/children" and entry.get("source") == "Trust":
        return "Case card metric measuring the client's confidence in their attorney."
    if key == "renderer/career/witness prep role":
        guidance = ("Witness role or job title shown with the person's name. Interpret the job in its institutional context "
                    "and distinguish civil officeholders from military ranks or forms of address.")
        if re.search(r"\bcounty recorder\b", entry.get("source", ""), re.I):
            guidance += (" For a civil office, deputy describes a subordinate officeholder. "
                         "A county recorder registers documents and liens.")
        return guidance
    if entry.get("control_usage"):
        if entry.get("context_kind") == "shared":
            return "One use: " + entry["control_usage"] + " Keep the label general across uses."
        return entry["control_usage"]
    if entry.get("field_role"):
        return entry["field_role"]
    if "/verified " in key:
        field = key.split("/verified ", 1)[1]
        if "education" in field or "lecture" in field:
            return ("Law school course or examination. Preserve the scope, qualifications, negations and logical flaw of each choice. "
                    "Do not answer the question, repair a deliberately wrong option or explain which choice is correct.")
        if "witness" in field or "testimony" in field:
            return ("Witness details or testimony. Preserve who observed what, uncertainty and any contradictions. "
                    "Lay means an ordinary non-expert witness. Counsel is a lawyer, including when addressed directly.")
        if "stage introduction" in field:
            return ("The judge addresses counsel at the start of a trial stage. Convey the procedural instruction in a clear courtroom register. "
                    "The State refers to the prosecution.")
    if key == "renderer/status/display":
        return ("A short status label or an action in the daily plan. Keep a status distinct from an instruction. "
                "An outstanding offer is awaiting a response. Locking interviews means confirming arrangements.")
    if key == "renderer/trial/composite display":
        return ("Trial or legal glossary in a US courtroom simulation. Use the procedural meaning of each term. "
                "Preserve the standard of proof, exceptions and the distinction between an allegation and a finding.")
    if key == "renderer/career/report display":
        context = entry.get("context", "").lower()
        if "first appearance notice" in context:
            if entry.get('source') in {'set for {0}', 'set for {0} at {1}'}:
                return 'This is a date/time format inside a sentence that already supplies the scheduling verb. Output only the date and optional time placeholders, separated by a space as needed. Do not repeat the verb.'
            return ("Parts of one first appearance notice about one named defendant. They refers to that person; "
                    "the holding continues until this hearing, not until trial. Preserve the time, date and whether "
                    "the court proceeds without the lawyer if absent. Translate this fragment so it combines naturally with the other parts.")
        if "first appearance blocked reason" in context:
            return 'Standalone reason why a first appearance action is unavailable until the scheduled date and optional time. Preserve all placeholders.'
        if "document" in context:
            return ("Line in a court document. Retain first-person declarations, numbering, blanks and legal citations. "
                    "Keep each right and the consequences of waiver explicit. Do not answer questions in the form.")
        if "checklist" in context:
            return "An item still to do in case preparation. Use an action, not a statement that the task is complete."
        return ("Calendar or case report. Preserve who must attend, detention status and whether a deadline is prospective or past. "
                "A court day excludes non-sitting days. Preserve all identifiers, dates, currency and placeholders.")
    if key.endswith("/indirect notification"):
        text = entry.get("source", "").casefold()
        if any(word in text for word in ("bail", "custody", "release", "remains held", "recognizance")):
            return ("Court decision on pretrial liberty. Preserve who is held or released and any conditions. "
                    "Setting bail does not mean it was posted. Release on recognizance is a promise to appear.")
        if any(word in text for word in ("brief", "supreme court", "oral argument", "petition", "appellate")):
            return ("Appeal status. Distinguish permission to review from a ruling on the merits. "
                    "Keep the party, filing deadline, court level, rule citation and percentage unchanged.")
        if any(word in text for word in ("bar exam", "rule 9", "graduated", "admission")):
            return ("Career progression. Graduation, passing the bar and admission to practice are distinct milestones. "
                    "Preserve the duration and limits of supervised student practice.")
        return ("Case activity or notification. Keep the actor, completed and pending steps distinct. "
                "Keep names, references, deadlines and placeholders. Do not add advice or make the choice for the player.")
    if key == 'renderer/PracticeDashboard/component/title' and source == 'Pacing':
        return "Progress of active cases against scheduled milestones."
    if key == 'renderer/PracticeDashboard/burnout warning':
        return ("Warning to the lawyer about their own wellbeing and calendar. Capacity is a reserve in "
                "hours, replenished by rest and depleted by overtime. Keep advice distinct from penalties.")
    if key == 'renderer/PracticeDashboard/burnout stage':
        return "Short label on a burnout severity scale from stable through elevated and critical to collapse."
    if key == 'renderer/PracticeDashboard/referral cases charged':
        return "Prosecutor statistics. Number of referrals on which the prosecutor filed charges. Use a short active status label."
    if key == 'renderer/PracticeDashboard/referral cases declined':
        return "Prosecutor statistics. Number of referrals the prosecutor decided not to prosecute. Keep distinct from returning a file for further investigation."
    if key.endswith("/finance expense category"):
        return ("Short category of recurring personal or practice expenses on a budget. "
                "Discretionary means nonessential spending. Professional means work-related expenses.")
    if key.endswith("/finance transaction source"):
        return ("Short transaction type on a bank statement. Client payments are payments from clients. "
                "An installment plan is different from paying a regular bill.")
    if key.endswith("/ledger description"):
        return ("Bank statement line. The placeholder names an expense, creditor or plan. Keep the name intact. "
                "Distinguish a scheduled automatic debit from an installment and a down payment.")
    if key == "renderer/career/sentence display":
        source = entry.get("source", "")
        if source.startswith("$"):
            return "Criminal sentence. Fine = monetary criminal punishment payable to the court. Restitution = compensation payable to the victim. {0} is a dollar amount."
        return "Criminal sentencing order. Distinguish days to serve, suspended time, probation and community custody. Concurrent terms run together."
    if key.endswith("/printed label"):
        return ("Short printed evidence label on a receipt or a breath-testing instrument report. "
                "Keep a final colon when present. A measured value or person may follow. Do not supply an example value.")
    if key.endswith("/timeline event title"):
        return ("Short event heading on a legal case timeline. Distinguish filing, scheduling, approval, refusal and completion. "
                "A motion is a procedural request and a plea is the defendant's response to charges.")
    if key.startswith("renderer/career/visible enum/"):
        if key.endswith('/standardOfReview') and source.lower() == 'de novo':
            return ("Appellate standard. The reviewing court independently examines the issue without "
                    "deferring to the earlier ruling. This does not order a new trial.")
        return _CAREER.get(key.rsplit("/", 1)[-1])
    if key == 'renderer/CaseWorkspaceView/appellate issue category':
        return ("Short heading naming the legal issue raised on appeal. The standard of review follows. "
                "Keep names of cases used as legal terms. Do not imply the appellate court agreed.")
    if key == 'renderer/TrialView/burden display value':
        if source in ('the state', 'the plaintiff'):
            return "Party bearing the burden of proof in court. The state is the prosecution in this context."
        return "Standard of proof in jury instructions. Short term placed after 'meet the standard of'."
    if key == "renderer/Main game/visible sentence/text" and entry.get("source", "").startswith("Interviewed {0} on {1}."):
        return "Witness interview report. {0} is the witness. {1} identifies the case the interview concerned, never a date. Preserve whether the account has changed."
    if key == "renderer/Main game/event message" and entry["source"].startswith("Logged {0} for {1}"):
        return "Court appearance recorded. {0} is the hearing description and {1} is the case number. Any notes are a separate report."
    if key.endswith("/event message") and entry.get("source", "").startswith("Court date "):
        return "Case activity reminder. The final placeholder identifies the client. Distinguish court today, days until court, and days since a missed date. Never infer a new court date."
    if key.endswith("/event message") and entry.get("source", "").startswith("Paid from checking"):
        return "Personal finances in the daily report. Checking is a bank account. Preserve the expense description, dollar sign and amount."
    if key in _SPECIFIC:
        return _SPECIFIC[key]
    if key == "renderer/PracticeDashboard/calendar accessibility":
        if entry["source"].startswith("Day "):
            return "Calendar screen reader. {0} = day of month." + (
                " {1} = number of scheduled events." if "{1}" in entry["source"] else "")
        return "Calendar screen reader. {0} = weekday, {1} = day of month." + (
            " {2} = number of scheduled events." if "{2}" in entry["source"] else "")
    if key.startswith(("renderer/Main game/visible data/", _VERSUS + "visible data/")):
        shared = _SHARED.get(key.rsplit("/", 1)[-1])
        if shared:
            if key.endswith("/juror occupation") and re.search(r"\bcook\b", entry.get("source", ""), re.I):
                return "Prospective juror's day job in a restaurant kitchen. The line consists of cooking stations staffed by cooks."
            return shared
    if not key.startswith(_VERSUS):
        return None
    field = key[len(_VERSUS):]
    source = entry["source"]
    if field == "visible data/display lookup instruction":
        return ("Counsel's prompt during witness examination. Lead means ask leading questions. "
                "Cross, redirect and recross are successive stages of questioning. Preserve their limits.")
    if field == "court speech" and "challenge {0} for cause" in source:
        return "Counsel requesting removal of a prospective juror. {0} is a person's name, {1} is the full argument."
    if field == "court speech" and "jurors are accepted" in source:
        return "Judge announcing the jury. {0} is a list of names."
    if field == "court speech" and source.startswith("{0} "):
        return "Jury selection. {0} is the name of a prospective juror."
    if field == "question intent":
        return "Trial strategy hint. Explain the purpose of counsel's question and its effect on the jury or evidence. Preserve any warning about objections."
    if re.fullmatch(r"game data s[0-9]+/text", field):
        return "Witness statement. Preserve what the speaker saw, inferred or heard from others."
    if field == "visible data/display property" and source in ("Produced", "Not produced"):
        return "Discovery status of an exhibit. Has the material been provided to the other side?"
    if field in ("visible data/display lookup", "span/children") and source.lower() == "the state":
        return "Player role: prosecuting party opposite defense counsel. The game covers federal, state and municipal cases. Use the role common to all three."
    if field.endswith("/children") and source.strip().lower() in {"sustained", "overruled"}:
        return "Judge ruling on an objection. Sustained upholds the objection, overruled rejects it."
    if field == "court introduction" and "{1}" in source:
        return _FIELDS[field] + " {1} is the number of criminal charges."
    slots = entry.get("display_slots")
    if isinstance(slots, (tuple, list)):
        hints = [f"{{{i}}} = {_SLOTS[kind]}" for i, kind in enumerate(slots)
                 if isinstance(kind, str) and kind in _SLOTS and f"{{{i}}}" in source]
        if hints:
            use = "Courtroom speech. " + ", ".join(hints) + "."
            if "title" in slots or "label" in slots:
                use += " Counsel addresses jurors about what evidence proves. Shared across jurisdictions."
            return use
    return _FIELDS.get(field)
