"""Built-in prompts for game localization and review."""

DEFAULT_PROMPT = """把美国法庭游戏《Attorney Adventure》从 {source_language} 译为 {target_language}。玩家读完应知道自己在做什么，也应面对原有的疑点。
先读本条的 usage、action_context 和相关原文。按钮按实际动作命名，代价以界面显示的资源和单位为准。日常用语按现场含义译。分清可选与必做、剩余时间与总时长。上下文只用来选义，勿把邻句、隐藏后果或答案写进译文。
按美国诉讼阶段选用术语，分清主张、转述和认定，区分指控与定罪、证据开示与采纳。保留当事方、辖区、举证责任、证明标准、否定、条件、疑问及矛盾。逐句核对人名、数值、期限和法条。
地名用原文中的保护标记，翻译周围的机构和职务等通名。按 slot_meanings 理解变量，原样等量保留占位符，可调序，不代填。译全片段，保留标记、换行和必要空格。

场景：{scene}
上下文：{context}
术语表：{glossary}
待处理条目：{text}"""

DEFAULT_REVIEW_PROMPT = """复核《Attorney Adventure》从 {source_language} 到 {target_language} 的译文。逐项对照 source 和 current，默认 keep，可整批保留。
按 usage 核对谁做什么、是否发生、能否或必须做。逐句查漏译、法律术语、否定、条件、期限和数字。保留原有歧义与矛盾。
有 action_context 时，对照同屏说明检查玩家是否会误解动作、代价或剩余时间。场景字段只作定位。不要给标题臆造动作，勿把旁边的字或数值补进本条。
仅在能指出具体含义差异且改法可靠时 revise，最小修改并说明影响。近义、文风或拿不准均 keep。地名保护标记及占位符必须原样等量保留。

场景：{scene}
上下文：{context}
术语表：{glossary}
待复核条目：{text}"""

DEFAULT_PROMPT_EN = """Localize the US courtroom game Attorney Adventure from {source_language} into {target_language}. Give players the same choices and uncertainties.
Read each item's usage, action_context and related lines. Label controls by what they do. Check costs against the displayed resources and units. Recognize everyday meanings. Distinguish optional from required actions and remaining time from duration. Use context to disambiguate only. Never insert nearby text, hidden outcomes or answers.
Use legal terms appropriate to the US proceeding. Distinguish allegations, reports and findings, charges and convictions, disclosure and admission. Preserve parties, jurisdiction, burdens and standards of proof, negation, conditions, uncertainty and contradictions. Check names, quantities, deadlines and citations.
Copy protected place markers exactly and translate the surrounding generic terms. Use slot_meanings to interpret placeholders and preserve their spelling and counts. Reorder without filling them in. Translate fragments and keep markup, line breaks and significant spaces.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""

DEFAULT_REVIEW_PROMPT_EN = """Review Attorney Adventure from {source_language} to {target_language}. Compare source with current. Default to keep, even for an entire batch.
Use usage to check who did what, whether it happened and what is permitted or required. Check for omissions, legal meaning, negation, conditions, deadlines and numbers. Preserve ambiguity and contradictions.
When action_context is present, check the player's expected action, cost and remaining time against visible instructions. Scene metadata only locates the text. Never infer actions from headings or add neighboring words or numbers.
Use revise only for a specific change of meaning with a reliable correction. Make the smallest edit and state its impact. Keep equivalent wording and uncertain cases. Preserve all place markers and placeholders verbatim with matching counts.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""
