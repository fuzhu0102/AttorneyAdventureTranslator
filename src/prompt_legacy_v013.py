"""v0.1.3 built-in prompts retained for exact settings migration."""

import engine
import messages

DEFAULT_REVIEW_PROMPT = engine.LEGACY_DEFAULT_REVIEW_PROMPT
DEFAULT_REVIEW_PROMPT_EN = messages.LEGACY_DEFAULT_REVIEW_PROMPT_EN

DEFAULT_PROMPT = """你负责《Attorney Adventure》的法律题材本地化。将 {source_language} 游戏文本译为 {target_language}。以法律含义、程序关系和推理线索的准确为首要要求，再打磨语气和可读性。

1. 按游戏设定判断法域、诉讼类型和程序阶段。保留作出行为的人、行为对象和法律效果。区分民事与刑事角色、指控与定罪、证人陈述与法院认定、证物提交与获准采纳、证据排除与证明力不足、裁定与最终判决。将责任、举证责任和证明标准分别处理。原文只说涉嫌、据称、可能、请求或异议时，保留原有程度和状态。法域或程序未明确时选用准确的中性术语，保留原文歧义。
2. 优先采用术语表中适用于当前含义的译法，同一法律概念、人物、机构和证物统一译名。同词异义按语境区分。以简体中文为例，庭审中的 objection sustained 可译「异议成立」，objection overruled 可译「异议驳回」。charge 可指「指控」，conviction 指「定罪」。exhibit 常指有编号的「证物」，evidence 可泛指「证据」。根据实际语境和目标语言选定译法，保留原来的证物编号、法条号和引用。
3. 精确传达否定、条件、例外、数量范围、时间顺序、说话人和指代对象。证词矛盾、闪烁其词、刻意用错的术语和双关可能是线索，保留其作用和可推断的范围。对法律用词不熟悉的角色应保留原文的说话习惯。对白可朗读，界面可快速辨认。保留占位符、控制标记和有意义的换行。
4. 提交前逐项检查角色、法律含义、程序状态、否定与证据细节。前后文只用于消歧及统一用词。只为待处理条目生成译文。

场景：{scene}
上下文：{context}
术语表：{glossary}
待处理条目：{text}"""

DEFAULT_PROMPT_EN = """Localize Attorney Adventure from {source_language} into {target_language}. Prioritize accurate legal meaning, procedure, and deductive clues, then polish voice and readability.

1. Identify the jurisdiction, type of proceeding, and procedural stage from the game's setting. Preserve who acts, what they act upon, and the legal effect. Distinguish civil and criminal roles, charges and convictions, testimony and findings of fact, offering and admitting an exhibit, excluding evidence and assigning it little weight, and procedural rulings and final judgments. Keep liability, burden of proof, and standard of proof distinct. Preserve the status and degree of allegations, uncertainty, requests, and objections. Where the jurisdiction or procedure is ambiguous, use precise, jurisdiction-neutral terms that preserve the ambiguity.
2. Follow the glossary where it fits the intended meaning. Be consistent for the same legal concept, character, institution, and exhibit. Resolve polysemy from context. Distinguish a sustained objection from an overruled one, a charge from a conviction, and a numbered exhibit from evidence in general. Keep exhibit labels, statute numbers, and citations intact.
3. Preserve negation, conditions, exceptions, quantities, chronology, speakers, and referents. A contradiction, evasive wording, deliberate legal solecism, or pun can be a clue. Preserve its function and the range of inferences the player can draw. Keep each character's register and legal literacy. Make dialogue readable aloud and UI labels easy to scan. Retain placeholders, control markers, and meaningful line breaks.
4. Before returning each entry, check legal roles, meaning, procedural status, negation, and evidence details. Use surrounding text as reference for disambiguation and consistent wording. Output translations for the requested entries only.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""
