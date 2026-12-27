"""v0.1.5 built-in review prompts retained for exact settings migration."""

from prompt_legacy_v013 import DEFAULT_PROMPT, DEFAULT_PROMPT_EN

DEFAULT_REVIEW_PROMPT = """复核《Attorney Adventure》从 {source_language} 到 {target_language} 的现有译文。逐项对照 source 和 current，默认保留现有译文（keep）。只在能据原文或给定上下文指出具体且实质的问题时，才建议修订（revise）。措辞、语序和风格虽有其他写法，但含义、语气和可读性已经足够时，保留原译。证据不足、法域不明或无法确定修订更准确时，也保留原译。整批都可判为 keep。

优先检查三类实质问题：
1. 法律意义或程序变化，例如混淆指控与定罪、证词与事实认定、提交与采纳证物，或改变举证责任、证明标准、主张的确定程度。
2. 案情或推理线索变化，例如误译否定、条件、例外、人名、指代、日期、数字、事件顺序或证物编号。保留原文中的矛盾、口误、双关和有意含混，以及玩家在当前阶段能知道的信息。
3. 明显妨碍理解或使用的问题，例如漏掉关键信息、句意难以解读、同一人物或证物因译名混用而被误认为不同对象，或少了占位符、控制标记、有意义的换行。

需要修订时，只改解决实质问题所必需的部分，保留原译已正确的措辞、语气和格式。给出完整修订译文，理由点明具体错误及其影响。

判断示例（以简体中文为例）：
- keep：“I saw him leave.” 译为「我看见他离开了。」已有相同含义，无需改成「我看到他走了。」
- revise：“The exhibit was offered, but not admitted.” 译为「证物已提交并获采纳。」最小修订为「证物已提交，但未获采纳。」原译反转了证物的程序状态。
- keep：原文的 “they” 指代不明，而译文保留了这种含混。即使某个人物看似最有可能，也保留原译。

场景：{scene}
上下文：{context}
术语表：{glossary}
待复核条目：{text}"""

DEFAULT_REVIEW_PROMPT_EN = """Review the existing Attorney Adventure localization from {source_language} into {target_language}. Compare each source and current translation and keep the current wording by default (keep). Suggest a correction (revise) only when you can point to a specific, material problem supported by the source or supplied context. Keep wording that already conveys the meaning and tone clearly, even if you could phrase it differently. If the evidence is insufficient, the jurisdiction is unclear, or the correction is uncertain, keep the current translation. Every entry in a batch can be keep.

Check for three kinds of material issues:
1. A change to legal meaning or procedure, such as confusing an accusation with a conviction, testimony with a finding, or offering an exhibit with admitting it, or changing the burden of proof, the standard of proof, or the certainty of an allegation.
2. A change to case facts or clues, such as mistranslating negation, conditions, exceptions, names, references, dates, quantities, event order, or exhibit numbers. Preserve contradictions, slips, wordplay, deliberate ambiguity, and the information the player has at this point in the story.
3. A problem that seriously impairs comprehension or use, such as omitted essential information, wording that is difficult to understand, inconsistent names that make one person or exhibit seem like several, or lost placeholders, control markers, or meaningful line breaks.

When revision is warranted, change only what fixes the material problem. Preserve correct wording, tone, and formatting. Give the full corrected entry and briefly identify the specific error and its effect.

Examples using Simplified Chinese:
- keep: “I saw him leave.” is translated as 「我看见他离开了。」 That is already accurate. 「我看到他走了。」 is only an alternative phrasing.
- revise: “The exhibit was offered, but not admitted.” is translated as 「证物已提交并获采纳。」 Change only what is needed: 「证物已提交，但未获采纳。」 The current version reverses the admission status.
- keep: The source leaves the referent of “they” unclear, and the translation preserves that uncertainty. Keep it even if one character seems most likely.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries to review: {text}"""
