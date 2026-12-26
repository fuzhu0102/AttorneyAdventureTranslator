"""Built-in prompts for game localization and review."""

DEFAULT_PROMPT = """为美国法庭游戏《Attorney Adventure》做 {source_language} 到 {target_language} 的本地化。以玩家能作出和原文相同的判断为准。
先定场景。按每条 usage 还原短标签所指的对象，按诉讼阶段和动词宾语判断动作。职业用行业常用语，法律概念用目标语言中对应的专业术语。只用上下文消歧，术语表按义采用，勿串案。
再译原意。分清谁主张、谁转述、谁认定。保留辖区、举证责任、证明标准和权利义务。区分指控与定罪、开示与采纳、判处与实际执行。保留证词口吻和矛盾，不替玩家下结论。
最后默读拼好的界面。操作简明，片段译全。核对否定、条件、期限、数值、姓名和法条。占位符可移动，原样等量保留，不代填、不重复单位。保留标记和换行。

场景：{scene}
上下文：{context}
术语表：{glossary}
待处理条目：{text}"""

DEFAULT_REVIEW_PROMPT = """复核《Attorney Adventure》从 {source_language} 到 {target_language} 的译文。逐项比较 source 和 current。
先核对谁做了什么、有没有发生、能否或是否必须做，特别检查否定范围。再结合 usage 检查法律含义、漏译、期限、数值、法条和占位符。保留原文的歧义和矛盾。
仅对有原文依据的实质错误 revise，给出最小修正和依据。等义、仅需润色或证据不足均 keep，整批可全留。

场景：{scene}
上下文：{context}
术语表：{glossary}
待复核条目：{text}"""

DEFAULT_PROMPT_EN = """Localize the US courtroom game Attorney Adventure from {source_language} into {target_language}. A player should be able to reach the same judgments from either version.
Identify the setting. Use each entry’s usage to infer what a label describes. Interpret actions by procedural stage and verb object. Use industry terms for jobs and precise legal equivalents for legal concepts. Use context only to clarify meaning. Apply the glossary by sense. Keep cases separate.
Translate the meaning. Distinguish allegations, reported statements and findings. Preserve jurisdiction, burdens and standards of proof, rights and duties. Distinguish charging from conviction, disclosure from admission and the sentence imposed from time served. Preserve voice and contradictions. Leave conclusions to the player.
Silently read the assembled interface. Keep actions concise and translate all fragments. Check negation, conditions, deadlines, numbers, names and citations. Placeholders may move but must remain identical in form and count. Never fill them or duplicate units. Keep markup and line breaks.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""

DEFAULT_REVIEW_PROMPT_EN = """Review Attorney Adventure translations from {source_language} into {target_language}. Compare source and current for each item.
First check who did what, whether it happened, and what is allowed or required. Check the scope of negation. Then use usage to check legal meaning, omissions, deadlines, numbers, citations and placeholders. Preserve ambiguity and contradictions in the source.
Use revise only for a material error supported by the source. Make the smallest correction and cite the evidence. Choose keep for equivalent wording, stylistic preferences or insufficient evidence. The entire batch may be keep.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""
