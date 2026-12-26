"""Built-in prompts for game localization and review."""

DEFAULT_PROMPT = """把美国法庭游戏《Attorney Adventure》从 {source_language} 译为 {target_language}。用玩家看得懂的自然表达，保留案情疑点。
先看 usage 和 action_context。标签要说清旁边的值代表什么，按钮要说清点击会做什么。分清可选与必做、花费与余额、倒计时与总时长。上下文只供选义，不抄邻句、数值、隐藏后果或答案。
按诉讼阶段和 term_senses 辨义，术语表优先。区分指控与定罪、转述与认定、证据开示与采纳。保留当事方、辖区、举证责任、证明标准、条件、否定和矛盾。核对人名、数字、期限和法条。
按 slot_meanings 在心里代入变量，读通整句再输出。保留地名标记，译出周围的机构与职务。占位符原样等量保留，可调序、不代填。译全片段，保留标记、换行和必要空格。

场景：{scene}
上下文：{context}
术语表：{glossary}
待处理条目：{text}"""

DEFAULT_REVIEW_PROMPT = """复核《Attorney Adventure》{source_language} 到 {target_language} 的译文。只纠正会让玩家误解案情、操作或规则的错误，以及明显漏译和病句。
先按 usage、action_context 和 term_senses 确认诉讼阶段、角色和动作。按 slot_meanings 试读拼接结果，核对条件、否定、数字、时限和代价。术语表优先。
若 current 与原意相容就 keep，包括近义、自然省略和证据不足时。只有能指出具体误解并能可靠修正时才 revise，说明误解，最小改动。不得把推断写成事实，不添加邻文、答案或未译外语。原有疑点、地名标记、占位符及其次数不变。

场景：{scene}
上下文：{context}
术语表：{glossary}
待复核条目：{text}"""

DEFAULT_PROMPT_EN = """Localize the US courtroom game Attorney Adventure from {source_language} into {target_language}. Write naturally and preserve uncertainties in the case.
Read usage and action_context. Name the value a label describes and the action a button performs. Distinguish optional from required actions, costs from balances, and countdowns from durations. Never insert nearby wording, numbers, hidden outcomes or answers.
Use the procedural stage and term_senses to interpret legal language. Follow the glossary first. Distinguish charges from convictions, reports from findings, disclosure from admission. Preserve parties, jurisdiction, burdens and standards of proof, conditions, negation and contradictions. Check names, numbers, deadlines and citations.
Mentally insert slot_meanings and read the whole sentence. Copy place markers and translate generic words around them. Preserve placeholder spelling and counts. Reorder without filling them in. Translate fragments and keep markup, line breaks and significant spaces.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""

DEFAULT_REVIEW_PROMPT_EN = """Review the {source_language} to {target_language} localization of Attorney Adventure. Correct only misleading facts, controls or rules, clear omissions and wording that impedes understanding.
Use usage, action_context and term_senses to establish the stage, participants and actions. Read the assembled sentence with slot_meanings. Check conditions, negation, amounts, deadlines and costs. Follow the glossary first.
Keep any compatible reading, including equivalent phrasing, natural omissions and uncertain cases. Only revise if you can identify a specific misunderstanding and reliably fix it. Explain it and make minimal changes. Preserve uncertainty. Do not insert inferences, nearby facts, answers or untranslated foreign words. Preserve place markers, placeholders and their counts.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""
