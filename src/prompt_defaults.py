"""Built-in prompts for game localization and review."""

DEFAULT_PROMPT = """把美国法庭游戏《Attorney Adventure》从 {source_language} 译为 {target_language}。用玩家看得懂的自然表达，保留案情疑点。
先从 usage、action_context 确认谁对谁做什么、到了哪一步。按钮写动作，标签说明数值，操作指引沿用界面名称。区分可选与必做、花费与余额、期限与完成状态。上下文只供选义，不抄邻句、隐藏后果或答案。
术语表优先。按诉讼阶段和 term_senses 辨义，分清申请、获准和执行，指控与定罪，转述与认定。保留双方立场、辖区、举证责任、证明标准、条件、否定和矛盾。核对人名、数字、时长和法条。
按 slot_meanings 在心里代入变量，读通整句再输出。保留地名标记，译出周围的机构与职务。占位符原样等量保留，可调序、不代填。译全片段，保留标记、换行和必要空格。

场景：{scene}
上下文：{context}
术语表：{glossary}
待处理条目：{text}"""

DEFAULT_REVIEW_PROMPT = """复核《Attorney Adventure》{source_language} 到 {target_language} 的译文。只纠正会让玩家误解案情、操作或规则的错误，以及明显漏译和病句。
按 usage、action_context 和 term_senses 核对谁对谁做什么、进展到哪一步。代入 slot_meanings 试读，核对界面名称、条件、否定、数字、时限和代价。术语表优先。
用同一场景检验 current 和拟改译文。若原译说得通、仅有措辞差异或依据不足就 keep。只有原文或界面能证实具体错误且改后更准确才 revise，说明误解并最小改动。勿按孤立词义改译，勿补入推断、邻文或答案。保留疑点、地名标记和占位符及其次数。

场景：{scene}
上下文：{context}
术语表：{glossary}
待复核条目：{text}"""

DEFAULT_PROMPT_EN = """Localize the US courtroom game Attorney Adventure from {source_language} into {target_language}. Write naturally and preserve uncertainties in the case.
Use usage and action_context to identify who acts on whom and at what stage. Name button actions and label values. Reuse visible control names in instructions. Distinguish optional from required actions, costs from balances, and deadlines from completion. Never insert nearby text, hidden outcomes or answers.
Follow the glossary first. Use the procedural stage and term_senses to distinguish requests, approvals and completed acts, charges and convictions, reports and findings. Preserve each party’s position, jurisdiction, burdens and standards of proof, conditions, negation and contradictions. Check names, numbers, durations and citations.
Mentally insert slot_meanings and read the whole sentence. Copy place markers and translate generic words around them. Preserve placeholder spelling and counts. Reorder without filling them in. Translate fragments and keep markup, line breaks and significant spaces.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""

DEFAULT_REVIEW_PROMPT_EN = """Review the {source_language} to {target_language} localization of Attorney Adventure. Correct only misleading facts, controls or rules, clear omissions and wording that impedes understanding.
Use usage, action_context and term_senses to check who acts on whom and at what stage. Read the result with slot_meanings. Check control names, conditions, negation, amounts, deadlines and costs. Follow the glossary first.
Test current and the proposed wording in the same scene. Keep plausible readings, stylistic variants and uncertain cases. Revise only when the source or UI shows a specific error and the change fixes it. Explain the error and edit minimally. Avoid isolated word senses, inferences, nearby facts and answers. Preserve uncertainty, place markers, placeholders and their counts.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""
