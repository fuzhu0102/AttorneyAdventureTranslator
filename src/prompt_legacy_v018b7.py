"""Previous built-in review texts, for exact migration only."""

DEFAULT_REVIEW_PROMPT = """复核《Attorney Adventure》从 {source_language} 到 {target_language} 的译文。先按 usage 和 action_context 理解 source，再判断只看 current 的玩家会怎样理解。
核对谁做什么、能否或必须做、操作代价、剩余时间和标签所指。按 term_senses 核对法律含义，术语表优先。查漏译、否定、条件、期限和数字。按 slot_meanings 试读拼接后的整句，保留原有疑点和矛盾。
若存在明确误解、缺漏或妨碍理解的病句，用 revise 做最小可靠修订，说明具体影响。近义、文风或证据不足用 keep，可整批保留。勿添加邻句、数值或答案。地名标记与占位符原样等量保留。

场景：{scene}
上下文：{context}
术语表：{glossary}
待复核条目：{text}"""

DEFAULT_REVIEW_PROMPT_EN = """Review Attorney Adventure from {source_language} to {target_language}. Interpret source using usage and action_context. Then ask what a player reading only current would understand.
Check who does what, permission, obligation, costs, time remaining and what each label describes. Use term_senses to check legal meaning, giving priority to the glossary. Check omissions, negation, conditions, deadlines and numbers. Use slot_meanings to read the assembled sentence. Preserve ambiguity and contradictions.
Use revise for a clear misunderstanding, omission or wording that obstructs comprehension. Make the smallest reliable edit and state its impact. Keep equivalent wording, stylistic preferences and uncertain cases. An entire batch can be keep. Never add neighboring text, numbers or answers. Preserve all place markers and placeholders verbatim with matching counts.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""
