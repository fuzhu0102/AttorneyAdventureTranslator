"""Disambiguate roles and status at specific gameplay surfaces."""

import re
import slot_patterns


def panel_wording(key, source):
    """Unpack elliptical labels from the panel's actual state or associated control."""
    if not isinstance(key, str) or not key.startswith('renderer/CaseWorkspaceView/'):
        return
    field = key.split('/', 2)[2]
    if field in ('component/title', 'span/children') and source.casefold() == 'area clear':
        return 'No hidden leads left'
    if field == 'button/title' and source == 'Cannot be closed out until {0}.':
        return 'This calendar item cannot be marked complete before {0}.'
    if field == 'button/children' and source in ('Reopen', 'Not yet'):
        return 'Undo completion' if source == 'Reopen' else 'Too early to mark complete'
    if field == 'game data/message' and source.startswith('A hearing or deadline can only be closed out '):
        return source.replace('be closed out', 'be marked complete')
    if field == 'component/children' and source in ('Plea offer {0}d ({1})', 'Plea offer {0}'):
        return ('Plea offer expires in {0} days ({1})' if '{1}' in source else 'Plea offer expires on {0}')
    if field == 'h3/children' and source == 'Defense Roster':
        return 'Expert witnesses retained by the defense'
    if (field == 'p/children' and 'Once you give notice of an expert, the prosecution' in source
            and source.endswith('You defend the testimony before the judge.')):
        # This same explanation is visible to both sides.
        return source.replace('Once you give', 'Once the defense gives').replace(
            'You defend the testimony', 'The defense defends the testimony')


def _case_panel(field, source):
    """Explain the condition that makes a control visible, including disabled states."""
    if field in ('component/title', 'span/children'):
        if source.casefold() == 'area clear' or re.fullmatch(r'\{0\} leads? hidden', source, re.I):
            return '调查卡上的剩余隐藏线索计数。写还有几条未发现或已无遗漏，不能推断已查明案情。'
    if field.startswith('button investigation-run-recommended/'):
        return '按钮启动建议的调查行动，后接调查方式。'
    if field == 'component/children' and source in ('Plea offer {0}d ({1})', 'Plea offer {0}', 'Plea offer expired'):
        return ('概览中的要约有效期。取有截止日的待处理要约，不能据此判断其他方案的答复或是否已达成协议。'
                + ('{0} 是距到期的天数，{1} 是到期日期。' if '{1}' in source else ''))
    if field == 'game data/message' and 'can only be closed out' in source:
        return '日历事项何时可标记完成的规则，不能理解为案件办结。'
    if (field == 'game data ' + source.lower() + '/label'
            and source in ('Foundation', 'Core', 'Strategic', 'Premium')):
        return '调查方式分组，后接表示等级的 tier。用简短修饰语，勿重复等级或暗示软件版本。'
    if field == 'div/children' and source == ' tier':
        return '调查分组标题的共同后缀，接在基础、核心等分组名之后。'
    if ((field == 'span/children' and source == 'Held in court')
            or (field == 'span/title' and source.startswith('A setting in court is closed'))):
        return ('日历中尚未完成的庭期。此处说明该事项要等开庭才算完成，不能手动勾选。'
                '短标签说明办理方式，勿写成已经开过庭。')
    if ((field == 'button/children' and source in ('Mark Completed', 'Not yet', 'Reopen'))
            or (field == 'button/title' and source.startswith('Cannot be closed out until '))):
        return ('日历事项完成标记。到日期才可标完成，之前按钮禁用。Reopen 撤销完成标记。'
                '只改变日程状态，不代表结案或重审。')
    if field == 'h3/children' and source == 'Defense Roster':
        return '专家证人页已聘用人员分组。保留所属方，名册中是专家证人。'
    if 'expert' in source.lower() and ('give notice of an expert' in source or source.startswith('File Notice of Expert')):
        return '控辩双方共用页面。说明中用第三人称写清辩方通知、控方可申请排除。保留地名拼写。'


def reading(key, source):
    if not key.startswith('renderer/'):
        return
    workspace = key.startswith('renderer/CaseWorkspaceView/')
    if workspace:
        panel = _case_panel(key.split('/', 2)[2], source)
        if panel:
            return panel
    if key == 'renderer/career/report display' and (appointment := slot_patterns.booking(source)):
        person, day, time = appointment.groups()
        return (f'预约记录。{person} 是参与人，{day} 是日期，{time} 是当天时刻。已约定时间不代表活动已完成。')
    if key == 'renderer/career/case controls' and source in ('Appellant', 'Plaintiff', 'Client', 'Defendant'):
        return '案件列表中紧随姓名的诉讼身份，写名词。'
    if key == 'renderer/career/case controls' and source in ('in {0}d', '{0}d overdue'):
        return '办公桌的庭期倒计时。{0} 是相差的天数，分清尚余和逾期。'
    if key == 'renderer/CaseWorkspaceView/hearing and clerk labels':
        if source.endswith('Calendar Call'):
            return '法院按排期点名处理动议。in limine 限定为审前请求限制证据使用，须与一般审前动议区分。'
        if source.endswith('Hearing'):
            return '案件日历庭期标题。说明将审理哪项动议，未作裁定。'
        return '书记员事务清单的事项名称。仅说明办理内容，勿写成已完成或已获准。'
    if key == 'renderer/CaseWorkspaceView/relationship display':
        if source.strip() == 'Strength:':
            return '人物关系页。后接 0 至 100 的关系分数，反映人物间的联系或融洽程度，与证据强弱无关。'
        if source in ('Practice system', 'By: '):
            return '利益冲突检查记录。说明由谁核查，系统是游戏中的执业管理系统。'
        return '案件关系图与列表。说明人物身份、与办案人员的关系或该信息的来源。on record 表示在案。'
    if key == 'renderer/MasterDocumentViewer/portal status':
        return '法院检索结果中的案件进度标签。区分案件阶段和判决结果，不能推断认罪协议已获法院批准。'
    if key == 'renderer/MasterDocumentViewer/portal document type':
        return '法院卷宗目录中的文书类别。用名词指文书本身。charging 是起诉文书，order 是法院命令。'
    if key == 'renderer/MasterDocumentViewer/referring agency':
        return '正式文书中的机关名称。地名保留英文，译出机关、管辖级别和所属部门。'
    if key == 'renderer/MasterDocumentViewer/portal display':
        if source.startswith('{0} charges '):
            return '起诉书首行。{0} 是提起指控的州，{1} 是被告姓名，{2} 是事件编号，{3} 是移送机关。下接指控清单。'
        if source.startswith('Count '):
            return '一项指控，未定罪。{0} 是项次，{1} 是完整罪名，若有 {2} 则为所涉法条全文。'
        if 'peace and dignity' in source:
            return '起诉书结语。{0} 为带有州字的完整州名，保留原文是否明引法条的区别。'
        return '警方移送文书提交人，职称后接姓氏。保留姓名占位符，译出职称。'
    if key.endswith('/case need open action'):
        return '案件任务按钮。点击打开相关页面查看详情，标签用操作动词。不会直接接受方案。'
    if key.endswith('/intake decline action'):
        return '受理队列的律师操作。拒绝接受该客户的委托。'
    if key.endswith('/call decline action'):
        return '来电按钮。拒接来电，转到语音信箱。'
    if key.endswith('/juror openness trait'):
        return '候选陪审员的性格特征。指思想开放、愿意接纳新观点。'
    if key == 'renderer/CaseWorkspaceView/button/children' and source == 'dismiss':
        return '调查结果通知的关闭按钮。只收起这条消息，不改变案件或调查结果。'
    if key.endswith('/visible data/courtroom'):
        return '法官分配记录中的法庭名称或编号。Dept. 是法院的审判庭，保留编号。'
    if (workspace or key.startswith('renderer/JudgeTemperamentGauge/')) and re.search(r'\bco-counsel\b', source, re.I):
        return '本案出庭律师的分工。co-counsel 与玩家共同代理，区别于仅提供咨询或旁听。'
    if key == 'renderer/Main game/game data/message' and source == '{0} not offered on {1}: {2}':
        return '控方核验资格未通过，尚未提出方案。{0} 是延期或分流方案名，{1} 是案号，{2} 是原因。'
    if key.startswith('renderer/ArraignmentOverlay/') and 'calling the case' in source.lower():
        return '开庭时法院报出正在审理的案件。case 是案件，未传唤任何人。'
    if key.startswith('renderer/Main game/') and re.search(r'\b(?:opened the door on cross-examination|door-opening risk)\b', source, re.I):
        return '证人询问中的风险。己方主动提及某话题，会给对方机会追问或提出反证。区分事先评估风险和已经引出话题。'
    if workspace:
        if source == 'What needs you':
            return '案件页栏目标题。既列需操作的事项，也列日程提醒，日期仍显示不代表义务未履行。教程会引用标题。'
        if 'Normal discovery, no special duty' in source:
            return 'Brady 证据分类提示。这里的特别义务特指 Brady 披露义务，常规开示仍适用。'
    if key.startswith('renderer/JudgeTemperamentGauge/game data '):
        if ' purpose/' in key and 'special setting' in source:
            return '出庭准备事项。setting 指法庭专门排期的庭次，需说明为何安排此次开庭。'
        if ' conditions_supported/' in key:
            return '保释听证的提示。record 指已有案卷和庭上事实，carry 指现有依据足以支持的释放条件。'
    if key.startswith('renderer/TrialView/'):
        if source in ('Your Strikes', 'Defense Strikes', 'State Strikes'):
            return '陪审员遴选计数栏。显示本方、辩方或控方剩余的无因回避次数。State 指控方，须写明是哪一方。'
        if 'peremptory-strike' in key:
            return '陪审员遴选按钮。行使无因回避权，排除一名候选陪审员。'
    if key.startswith('renderer/TutorialManager/'):
        if ' supervision_request_sent/' in key and 'when the day advances' in source:
            return '实习律师等待审批。玩家推进到下一天时，主管才决定是否批准申请。主管不控制游戏日期。'
        if ' practice_management_complete/' in key:
            return '办公室界面导览的收尾，表示各个面板已介绍完。'
        if ' start_bail_review/' in key and 'Prepare Release Motion' in source:
            return '操作提示。引号中的名称指案件页申请释放或降低保释金的按钮，沿用按钮名称。'
    if 'suppression' in source.lower():
        if source.startswith('"The suppression by the prosecution'):
            return '引文中被告要求的是披露证据。分清是谁请求、谁未提供、证据对谁有利，保留构成条件。'
        if (workspace or key == 'renderer/inline display') and (
                'must reach defense counsel' in source or source == 'Suppression flag set.'):
            return '控方披露义务。suppression 指扣住应交给辩方的材料，区别于法院排除证据。警示标记不表示已裁定违规。'
        if 'preservation/' in key or re.search(r'\bsuppression (?:motion|hearing|record)\b', source, re.I):
            return '法院审理证据排除问题。preserve record 指为后续审查保留庭审记录。'
    if key.startswith('renderer/Main game/') and 'exculpatory/impeachment item' in source:
        return '控方移交日志。{0} 是件数，{1} 是案号。两类材料分别有利于被告、可质疑证人可信度，避免用“己方”。'
    if key.endswith('/timeline event title'):
        if source.startswith('Plea Offer '):
            return '控方认罪协商流程。pending 是方案待内部审批，approved 为已获授权，extended 才表示向辩方提出，均不表示被告已同意。'
        if source == 'Compliance Violation':
            return '被告违反双方约定的延期令。标题应说明违反了哪类命令。'
        if source == 'Motion Limine Ruling':
            return '法院裁定审前限制哪些证据可在陪审团面前呈现。不是针对个人的限制令。'
        if source.startswith('Deposition '):
            return '庭前宣誓录取证言的事件标题。区分申请被驳回、法院命令录取、已录取。'
        if source.startswith('Speedy Trial Dismissal'):
            return '速审期限引发的案件撤销事件。勿写成驳回快速审判请求。'
        return '案件时间线短标题。参照同一事件的正文理解含义，区分申请、获批和完成，勿抄入个案细节。'
    if not workspace:
        if 'PreTrialView/' in key and source == 'Open Until:':
            return '认罪方案的有效期截止日期，后接具体日期。'
        return
    if source in ('Inculpatory', 'Exculpatory (Brady)', 'Impeachment (Giglio)'):
        return '证据分类短标签。区分支持指控、有利于被告、可质疑证人可信度的材料，勿误作判决或政治程序。'
    if 'brady_violation recorded' in source:
        return '披露过迟的游戏通知。brady_violation 是记入执业记录的违规类别，向玩家解释其含义。'
    if 'categorized at least one item' in source or source.startswith('Disclosure REQUIRED'):
        return '控方已分类但尚未交给辩方。描述当前风险，不能说违规已被裁定。'
    if key.endswith('/offer sentence part') or source == 'no custody recommended':
        return '认罪方案的建议刑罚。custody 指服监禁刑，区别于审前羁押。supervision 的 m 是月。'
    if source.startswith('Plead to ') or source.startswith('Offer sentence:'):
        return '认罪协商方案，尚未判刑。Plead to 表示对所列罪名认罪。刑期槽自带单位或不监禁的完整表述。'
    if 'extended plea' in source:
        return '检方已向辩方提出方案，正在等待答复。extended 描述提出要约的动作。'
    if 'open plea offered' in source:
        return '检方案件积压，希望尽快结案。open plea 指认罪时没有事先约定具体量刑。'
    if source.strip() == 'Made' or source.strip().startswith(('open to {', '· open to {', 'Open until')):
        return '方案卡片的日期。Made 后接提出日期，open to 或 until 后接有效期截止日期。'
    if key.endswith('/deadline label') or source == '{0} in {1}d':
        return '案件日程倒计时。标签指待办类型，数字是距该日期剩余的天数，保留到期含义。'
