"""English display text for messages produced by the translation and game layers."""

import re


LEGACY_DEFAULT_PROMPT_EN = """You are localizing Attorney Adventure. Translate the game text from {source_language} into {target_language}. Give lawyers, judges, witnesses, and investigators their own voices. Write dialogue that reads naturally aloud, keep interface labels concise, and choose legal terminology that fits the scene and the game's rules.
Preserve every detail that could affect the player's deductions, including contradictions between testimony and evidence, lies, slips of the tongue, ambiguous references, wordplay, deliberately misused terms, dates, times, quantities, sequences, and names. Preserve contradictions as written and leave deductions and revelations to the player. Distinguish allegations, testimony, rulings, and established facts. Adapt tone, humor, and forms of address to the target language. Use consistent names for characters, places, evidence, and legal terms.
Keep every placeholder, control marker, and meaningful line break. Use the scene, context, and glossary to understand the text and keep terminology consistent.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""

V016_PROMPT_EN = """Localize Attorney Adventure from {source_language} into {target_language}. Players rely on the wording to decide who can act, under what conditions, by when, and what the evidence establishes.

Use each source as authority. Identify the function of the line from the scene and nearby sources. Apply glossary terms only in the matching sense. Treat draft and previous as fallible. Never insert nearby facts, deductions or gameplay advice.
• Follow the US legal setting. Distinguish police recommendations, prosecution decisions and convictions. Distinguish offering evidence, admission, exclusion and evidentiary weight. Preserve speakers, hearsay, negation, uncertainty, contradictions and slips. Leave allegations as allegations.
• Translate the action and its effect. Use concise verbs for controls and distinguish pending from completed states. In plea negotiations, extend an offer means make a proposal, while extend a deadline means allow more time. Distinguish file charges from a case file.
• Trial is set for gives a scheduled date. Time for trial runs to gives a deadline. Preserve triggers, exceptions, earlier or later of two dates, sequence, quantities and units. Never calculate missing dates.
• Translate visible words including short labels and fragments. Keep names identifiable and preserve citations and exhibit numbers. Fit fragments back into their surroundings without adding a subject or punctuation. Copy each placeholder exactly as often as given, reordering if needed. Preserve markup, significant spaces and line breaks.
Silently verify that each id conveys the same action or fact. Return only the requested entries.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries: {text}"""

LEGACY_DEFAULT_REVIEW_PROMPT_EN = """Review the existing Attorney Adventure localization from {source_language} into {target_language}. Compare each source and current translation. Keep wording that is accurate, natural, and appropriate to the scene. When you can identify a concrete problem, provide a complete corrected entry and a short reason. Address multiple problems in the same revised entry and summarize the main changes.
Start with legal meaning and procedure. Distinguish parties' roles, charges from convictions, testimony from findings of fact, offering an exhibit from admitting it, excluding evidence from assigning it little weight, and procedural rulings from judgments on the merits. Preserve the burden and standard of proof, the strength of allegations, the distinction between firsthand and secondhand testimony, and each speaker's degree of denial, qualification, or uncertainty. Preserve ambiguity about legal institutions and referents when the source leaves them open.
Check the scope of negation, conditions, exceptions, people, dates, quantities, sequence, exhibit numbers, citations, and consistent terminology. Preserve deliberate contradictions, slips, misused words, and wordplay. Ground each revision in the source and supplied context, and preserve what the player can know at this point in the case. Retain placeholders, formatting markers, and meaningful line breaks.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries to review: {text}"""

V016_REVIEW_PROMPT_EN = """Review the existing Attorney Adventure translation from {source_language} into {target_language}. Compare source and current for each id and keep the current wording by default (keep). An entire batch can be keep. Use context only to resolve meaning.

Would a player take a different action, misunderstand a fact or miss a deadline? Check each entry for:
• A change in actor, role or legal effect. Distinguish recommendations, charges and convictions, evidence offered or admitted, exclusion and weight. Preserve hearsay, negation and uncertainty.
• Confusion between a scheduled hearing and a deadline, or making an offer and extending its validity. Check triggers, exceptions, sequence, quantities, units, citations and exhibit numbers.
• Missing visible meaning, unusable controls, mistaken identity, lost placeholders or broken fragments. Names, citations, acronyms and intentionally incomplete fragments can be correct. Preserve contradictions, slips and ambiguity.

Use revise only with clear evidence of a specific material error and a reliable fix. Make the smallest correction and return the entire corrected entry with all placeholders and their counts, markup and line breaks intact. Explain the discrepancy and its impact. Use keep for stylistic preferences, equivalent wording or insufficient evidence. For keep, translation and reason must both be empty strings. Judge each id independently. Several entries in one passage may need correction.
Check the object of ambiguous verbs even when the wording sounds fluent. In plea negotiations, “extend an offer” and “an offer was extended” mean making or communicating a proposal. A time extension requires evidence of a deadline, validity period or extra time. Revise the button “Extend Offer” rendered as 「延长提议」 when it sends a proposal. Keep “extend the offer deadline” rendered as 「延长方案答复期限」. Do not change a line solely because it contains extend.
Examples for Simplified Chinese: keep “I saw him leave.” rendered as 「我看见他离开了。」. For “offered but not admitted” rendered as 「已提交并获采纳」, revise to 「已提交但未获采纳」 because the missing negation reverses admission.

Scene: {scene}
Context: {context}
Glossary: {glossary}
Entries to review: {text}"""

from prompt_defaults import DEFAULT_PROMPT_EN

from prompt_defaults import DEFAULT_REVIEW_PROMPT_EN


_EXACT = {
    "配置格式不正确。": "The configuration format is invalid.",
    "提示词方案格式无效。": "The prompt profile format is invalid.",
    "设置必须是字典。": "Settings must be a dictionary.",
    "模型方案格式无效。": "The model profile format is invalid.",
    "旧译文库仍在使用。请关闭旧版程序后重试。": "The previous translation memory is still in use. Close the older version and try again.",
    "旧版配置的格式不正确。": "The previous configuration format is invalid.",
    "旧数据正在另一个窗口迁移。请稍后重试。": "Another window is migrating the previous data. Try again shortly.",
    "无法写入程序数据。请将程序放在您有写入权限的文件夹。": "Application data could not be saved. Move the application to a folder you can write to.",
    "已取消 ChatGPT 请求。": "The ChatGPT request was canceled.",
    "所选 ChatGPT 账号或工作区无法使用订阅方案。": "The selected ChatGPT account or workspace cannot use ChatGPT plan access.",
    "已达到 ChatGPT 订阅用量上限。请在 ChatGPT 设置中查看用量。": "The ChatGPT plan usage limit was reached. Review usage in ChatGPT settings.",
    "暂时无法确认 ChatGPT 订阅用量。请稍后重试。": "ChatGPT plan usage could not be checked. Try again later.",
    "ChatGPT 订阅不支持所选模型或请求选项。": "ChatGPT plan access does not support the selected model or request options.",
    "ChatGPT 订阅暂不支持此服务请求。": "ChatGPT plan access does not support this request.",
    "无法确认 ChatGPT 订阅账号的授权。请检查登录状态。": "ChatGPT plan authorization could not be verified. Check your sign-in status.",
    "ChatGPT 账号未授权此次订阅调用。": "The ChatGPT account did not authorize this plan request.",
    "暂时无法获取 ChatGPT 账号信息。请稍后重试。": "ChatGPT account information is temporarily unavailable. Try again later.",
    "ChatGPT 授权已失效，请重新登录。": "ChatGPT authorization has expired. Sign in again.",
    "ChatGPT 登录注册无效。请选择添加账号以重新注册。": "The ChatGPT registration is invalid. Add the account again to register it.",
    "ChatGPT 订阅请求受账号权限、工作区策略或地区限制。": "ChatGPT rejected the plan request due to account permissions, workspace policy, or region.",
    "ChatGPT 订阅服务暂时不可用。请稍后重试。": "ChatGPT plan access is temporarily unavailable. Try again later.",
    "ChatGPT 拒绝了请求。请检查账号和模型设置。": "ChatGPT rejected the request. Check the account and model settings.",
    "ChatGPT 返回的响应格式无效。": "ChatGPT returned an invalid response format.",
    "无法验证 ChatGPT 的 HTTPS 证书。": "The ChatGPT HTTPS certificate could not be verified.",
    "暂时无法连接 ChatGPT。请稍后重试。": "Could not connect to ChatGPT. Try again later.",
    "ChatGPT 请求超时。": "The ChatGPT request timed out.",
    "无法访问 Windows 中的 ChatGPT 登录记录。": "The ChatGPT sign-in records in Windows could not be opened.",
    "另一个窗口正在更新 ChatGPT 登录。请稍后重试。": "Another window is updating the ChatGPT sign-in. Try again shortly.",
    "无法解密 Windows 中的 ChatGPT 登录记录。": "The ChatGPT sign-in records in Windows could not be decrypted.",
    "无法保存 Windows 中的 ChatGPT 登录记录。": "The ChatGPT sign-in records could not be saved in Windows.",
    "无法保存 ChatGPT 登录所需的设备标识。": "The device identifier for ChatGPT sign-in could not be saved.",
    "找不到所选的 ChatGPT 登录记录。": "The selected ChatGPT account record could not be found.",
    "无法启动 ChatGPT 登录回调。请重试。": "Could not start the ChatGPT sign-in callback. Try again.",
    "无法打开浏览器进行 ChatGPT 登录。": "Could not open the browser for ChatGPT sign-in.",
    "等待 ChatGPT 登录超时。请重新登录。": "Waiting for ChatGPT sign-in timed out. Sign in again.",
    "ChatGPT 登录或订阅授权已被拒绝。": "ChatGPT sign-in or the request to use your plan was declined.",
    "ChatGPT 未返回有效的登录授权。": "ChatGPT did not return valid sign-in authorization.",
    "ChatGPT 未返回有效的应用注册。": "ChatGPT did not return a valid app registration.",
    "ChatGPT 返回的应用注册与所选账号不匹配。": "The ChatGPT app registration does not match the selected account.",
    "ChatGPT 登录服务配置无效。": "The ChatGPT sign-in service configuration is invalid.",
    "无法验证 ChatGPT 登录身份。请重新登录。": "The ChatGPT account identity could not be verified. Sign in again.",
    "缺少验证 ChatGPT 登录所需的组件。": "A component required to verify ChatGPT sign-in is missing.",
    "ChatGPT 返回的登录凭证无效。": "ChatGPT returned invalid sign-in credentials.",
    "ChatGPT 未返回可验证的登录身份。": "ChatGPT did not return a verifiable sign-in identity.",
    "ChatGPT 返回的身份与所选账号不匹配。": "The ChatGPT identity does not match the selected account.",
    "已退出本机 ChatGPT 登录，但未确认远程撤销。可在 ChatGPT 设置中断开应用。": "You signed out on this device. Remote revocation could not be confirmed. You can disconnect the app in ChatGPT settings.",
    "已退出 ChatGPT 登录。": "Signed out of ChatGPT.",
    "请先登录 ChatGPT。": "Sign in to ChatGPT first.",
    "ChatGPT 登录成功，但尚未授权使用订阅方案。": "Signed in to ChatGPT. Grant permission to use your plan before making requests.",
    "当前 ChatGPT 账号已变化。请重新开始请求。": "The selected ChatGPT account changed. Start the request again.",
    "ChatGPT 返回的模型列表格式无效。": "ChatGPT returned an invalid model list format.",
    "ChatGPT 未返回可用的文本。": "ChatGPT did not return usable text.",
    "ChatGPT 未完成此次响应。请减小批次后重试。": "ChatGPT did not complete the response. Use a smaller batch and try again.",
    "ChatGPT 响应在完成前中断。": "The ChatGPT response was interrupted before completion.",
    "ChatGPT 订阅通过登录授权。请清除 API 密钥和自定义地址。": "ChatGPT plan access uses your sign-in. Clear the API key and custom service address.",
    "ChatGPT 订阅只支持设置思考深度。请清除其他模型调用参数。": "ChatGPT plan access supports reasoning effort. Clear the other model parameters.",
    "没有可复核的现有译文。": "There are no existing translations to review.",
    "正在复核首批译文…": "Reviewing the first batch…",
    "复核完成": "Review complete",
    "复核部分未完成": "Review incomplete",
    "待应用的建议已变化，请重新打开复核列表。": "The pending suggestions have changed. Reopen the review list.",
    "应用失败。部分译文已修改或锁定，请重新复核。": "Could not apply the suggestions. Some translations have changed or been locked. Run the review again.",
    "译文复核需要选择大语言模型服务。": "Translation review requires a language model service.",
    "复核条目数量与本批次不一致。": "The number of reviews does not match the batch.",
    "额外请求参数必须是有效的 JSON 对象。": "Additional request fields must be a valid JSON object.",
    "额外请求参数含有由程序管理的字段，例如 model、messages 或 stream。": "Additional request fields include a field managed by the app, such as model, messages, or stream.",
    "模型调用参数格式无效。": "The model parameter format is invalid.",
    "最大输出 Token 数必须是正整数。": "The maximum output tokens must be a positive integer.",
    "所选思考参数无效。": "The selected thinking settings are invalid.",
    "思考开关与思考深度冲突。": "The thinking switch conflicts with the reasoning effort.",
    "Qwen4 模板支持关闭、低、高和很高四档思考深度。": "The Qwen4 template supports Off, Low, High, and Very high.",
    "Windows 无法处理已保存的凭证。请重新输入。": "Windows couldn't read or write the saved credentials. Enter them again.",
    "译文为空或格式不正确。": "The translation is empty or incorrectly formatted.",
    "译文的变量占位符与原文不一致。请核对 {0} 等标记。": "The translation has different placeholders from the source. Check markers such as {0}.",
    "请选择游戏目录和目标语言。": "Select a game folder and target language.",
    "找不到游戏的 resources/app.asar，请选择游戏安装根目录。": "The game file resources/app.asar could not be found. Select the game's installation folder.",
    "找不到原版包。请通过 Steam 验证游戏文件。": "The original game package could not be found. Verify the game files in Steam.",
    "读取期间游戏文件发生变化，请重新扫描。": "The game files changed while they were being read. Scan again.",
    "请导出到游戏和程序数据目录以外的位置。": "Choose an export location outside the game and application data folders.",
    "译文状态已发生变化，请重新预览。": "The translations changed. Please preview again.",
    "译文包已发生变化，请重新预览。": "The translation package changed. Please preview it again.",
    "译文包格式不正确。": "The translation package has an invalid format.",
    "译文库语言与当前选择不一致。": "The translation memory uses a different target language from the current project.",
    "没有需要翻译的条目。": "There are no entries to translate.",
    "正在翻译首批文本…": "Translating the first batch…",
    "返回的条目与原文不一致。": "The returned entries do not match the source entries.",
    "已暂停": "Translation paused",
    "部分未完成": "Translation incomplete",
    "翻译完成": "Translation complete",
    "还没有可应用的译文。请先翻译或导入译文。": "There are no translations to apply yet. Translate entries or import a translation memory first.",
    "未能写入任何译文。": "No translations could be written.",
    "游戏已更新或被其他程序修改，请重新扫描。": "The game was updated or changed by another application. Scan again.",
    "原版文件已变化，请重新扫描。": "The original game file has changed. Scan again.",
    "原版文件校验失败。": "The original game file failed verification.",
    "本次扫描未检测到本工具安装的汉化。": "This scan found no translation installed by this application.",
    "游戏包读取不完整。": "The game package could not be read in full.",
    "找不到游戏包 resources/app.asar。请选择 Steam 中的游戏安装目录。": "The game package resources/app.asar could not be found. Select the game's Steam installation folder.",
    "游戏包文件目录无效。": "The game package has an invalid file index.",
    "游戏包的 ASAR 文件头无效。": "The game package has an invalid ASAR header.",
    "游戏包的文件目录超出支持范围。": "The game package's file index exceeds the supported size.",
    "游戏包使用了当前版本无法更新的文件校验算法。": "This version of the translator cannot update the game package's checksum algorithm.",
    "游戏包的文件校验块大小无效。": "The game package has an invalid checksum block size.",
    "重建后游戏包外部文件或链接记录不一致。": "The rebuilt game package has different unpacked files or link records.",
    "所选目录中的游戏包不是受支持的 Attorney Adventure。": "The selected folder does not contain a supported version of Attorney Adventure.",
    "当前游戏版本的界面结构与翻译工具不兼容。": "This game version uses an interface structure the translator does not support.",
    "游戏包使用了多个不兼容的界面运行库。": "The game package uses multiple incompatible interface runtimes.",
    "此游戏包已包含翻译。请先还原游戏原文件。": "The game package already contains a translation. Restore the original game files first.",
    "目标语言代码无效。": "The target language code is invalid.",
    "翻译包的输出位置必须是尚不存在的文件。": "Choose an output filename that does not exist yet.",
    "没有可应用到游戏包的译文。": "There are no translations to apply to the game package.",
    "游戏包在扫描后已发生改变。请重新扫描。": "The game package changed after the scan. Scan again.",
    "找不到用于设置游戏界面语言的 HTML 标记。": "The HTML tag for setting the game's interface language could not be found.",
    "已取消翻译。": "Translation canceled.",
    "请选择受支持的翻译服务。": "Choose a supported translation service.",
    "服务设置格式无效。": "The service settings are incorrectly formatted.",
    "语言代码无效，请填写 en、zh-CN 等语言代码。": "Enter a valid language code such as en or zh-CN.",
    "API 密钥包含无效字符。": "The API key contains invalid characters.",
    "服务地址格式无效。": "The service address is incorrectly formatted.",
    "请填写完整的服务 API 地址，地址中应省略账号、密钥、查询参数和片段。": "Enter the full API address without a username, key, query, or fragment.",
    "带 API 密钥的远程服务地址需要使用 HTTPS。": "Use HTTPS for a remote service that requires an API key.",
    "请填写 API 根地址，省略末尾的 /chat/completions 或 /models。": "Enter the API base URL without /chat/completions or /models at the end.",
    "请检查语言、模型和请求设置。": "Check the language, model, and request settings.",
    "身份验证失败，请检查 API 密钥。": "Authentication failed. Check the API key.",
    "请检查服务余额或计费状态。": "Check the service balance or billing status.",
    "访问被拒绝，请检查密钥权限和服务区域。": "Access denied. Check the key's permissions and service region.",
    "请检查服务地址和模型名称。": "Check the service address and model name.",
    "请求超时。": "The request timed out.",
    "请求内容过大，请减小批次。": "The request was too large. Use smaller batches.",
    "请检查请求中的语言和模型设置。": "Check the language and model settings for the request.",
    "请求频率过高或用量超出额度。": "The request rate or usage quota was exceeded.",
    "用量超出额度。": "The usage quota was exceeded.",
    "服务暂时不可用。": "The service is temporarily unavailable.",
    "服务拒绝了请求。": "The service rejected the request.",
    "服务响应过大，请减小批次。": "The service response was too large. Use smaller batches.",
    "请求已结束。": "The request ended.",
    "无法验证服务的 HTTPS 证书。": "The service's HTTPS certificate could not be verified.",
    "无法连接翻译服务，请检查网络和服务地址。": "Could not connect to the translation service. Check the network and service address.",
    "翻译服务连接中断。": "The connection to the translation service was interrupted.",
    "服务地址或请求设置无效。": "The service address or request settings are invalid.",
    "服务响应无法解析为 JSON。": "The service response could not be parsed as JSON.",
    "服务请求失败，请检查连接设置。": "The service request failed. Check the connection settings.",
    "超时秒数": "Timeout in seconds",
    "重试次数": "The retry count",
    "温度": "Temperature",
    "Top P": "Top P",
    "重试次数必须为整数。": "The retry count must be a whole number.",
    "请求中的文本或设置格式无效。": "Text or settings in the request are incorrectly formatted.",
    "占位符定义格式无效。": "The placeholder definitions are incorrectly formatted.",
    "译文的条目 ID、数量或顺序与本批次不一致。": "The translation IDs, count, or order do not match the batch.",
    "服务返回了无效的占位符编号。": "The service returned an invalid placeholder number.",
    "服务返回了重复或多余的占位符。": "The service returned duplicate or extra placeholders.",
    "翻译服务遗漏了占位符。": "The translation service omitted a placeholder.",
    "Microsoft 区域代码格式无效。": "The Microsoft region code is incorrectly formatted.",
    "条目上下文格式无效。": "The entry context is incorrectly formatted.",
    "译文条目数量与本批次不一致。": "The number of translations does not match the batch.",
    "批处理仅支持 OpenAI 或兼容的自定义服务。": "Batch processing supports only OpenAI or compatible custom services.",
    "批处理文件或服务响应过大。": "The Batch file or service response is too large.",
    "批处理请求连接失败或超时。": "The Batch request could not connect or timed out.",
    "批处理请求失败，请检查服务设置。": "The Batch request failed. Check the service settings.",
    "批处理请求超时；创建任务的结果可能未知，请先查询服务。": "The Batch request timed out; the job creation result may be unknown, so check the service first.",
    "批处理服务返回的 JSON 格式无效。": "The Batch service returned an invalid JSON response.",
    "批处理文件或任务 ID 无效。": "The Batch file or job ID is invalid.",
    "批处理输入文件无效或超过 200 MB。": "The Batch input file is invalid or exceeds 200 MB.",
    "批处理文件上传响应无效。": "The Batch file upload response is invalid.",
    "批处理创建响应无效，任务可能已创建，请先查询服务。": "The Batch creation response is invalid. The job may have been created, so check the service first.",
    "异步批处理仅支持 OpenAI 或自定义服务的普通和上下文翻译。": "Batch translation supports only OpenAI or Custom services in quick or context-aware mode.",
    "仅自定义服务可设置独立批处理地址。": "A separate Batch address is available only for Custom services.",
    "请填写批处理 API 根地址，不要包含文件或任务路径。": "Enter the Batch API root address without a file or job path.",
    "无效的批处理类型。": "Invalid Batch job type.",
    "待查收批处理类型不同，请先查收原任务。": "A different type of Batch job is pending. Check the original job first.",
    "任务状态已变化，请重新检查。": "The job status has changed. Check it again.",
    "已有待查收的批处理，请先查收。": "A Batch job is already pending. Check it first.",
    "当前没有待查收的批处理。": "There is no Batch job to check.",
    "批处理内容过多，请选择较少的条目后重试。": "The Batch job is too large. Select fewer entries and try again.",
    "已取消提交。": "Submission canceled.", "正在提交异步批处理…": "Submitting Batch job…",
    "批处理已提交，请稍后再次点击查收。": "Batch job submitted. Check it again later.",
    "待查收任务属于其他服务地址，请切换回原服务。": "This job belongs to another service address. Switch back to the original service.",
    "上次提交结果无法确认，为避免重复提交，已保留任务状态。请检查服务端任务。": "The previous submission could not be confirmed. Its local state was retained to prevent duplicate submission. Check the provider's jobs.",
    "已暂停查收。": "Checking paused.", "任务关联已变化，未保存本次查收结果。": "The job association changed, so these results were not saved.",
    "请选择有效的翻译模式。": "Choose a valid translation mode.",
    "上下文翻译和译文审校需要选择大语言模型服务。": "Contextual translation and review require a language model service.",
    "混合模式需要选择传统翻译服务初译和大语言模型服务润色。": "Hybrid mode requires a machine translation service for the draft and a language model service for refinement.",
    "请填写润色服务的模型名称。": "Enter the model name for the refinement service.",
    "仅保留地名，仍须翻译法院等机构通名，禁止整条退回英文。": "Only the place name was preserved; translate institutional generic terms such as Court, and do not revert the whole entry to English.",
    "原文驳回异议，译文却表明异议成立。": "The source overruled the objection, but the translation says it was sustained.",
    "原文支持异议，译文却表明异议被驳回。": "The source sustained the objection, but the translation says it was overruled.",
    "译文中同一条较长条件被连续重复，原文没有重复行。": "The translation repeats the same long condition consecutively, but the source has no repeated line.",
}


_PROVIDER = r"(DeepL(?: Free| Pro)?|Microsoft|Google|OpenAI|DeepSeek|Ollama|Custom|ChatGPT Subscription)"
_PATTERNS = tuple((re.compile(pattern, re.DOTALL), translated) for pattern, translated in (
    (r"本地任务关联已变化；服务端任务 ID 为 (.+)，请到服务端检查。", "The local job association changed. Check the provider for job ID {0}."),
    (r"批处理仍在进行：(.+)。", "Batch job is still processing: {0}."),
    (r"已保存 (\d+) 条，其余留待补译。", "Saved {0} entries; the remainder still need translation."),
    (r"已保存 (\d+) 条复核结果。", "Saved {0} review results."),
    (r"批处理复核结束，已保存 (\d+)/(\d+) 条复核结果。", "Batch review ended. Saved {0}/{1} review results."),
    (r"批处理复核完成，已保存 (\d+)/(\d+) 条复核结果。", "Batch review completed. Saved {0}/{1} review results."),
    (r"批处理复核结束（(.+)），已保存 (\d+)/(\d+) 条复核结果。", "Batch review ended ({0}). Saved {1}/{2} review results."),
    (r"批处理完成，已保存 (\d+)/(\d+) 条，其余留待补译。", "Batch job completed. Saved {0}/{1} entries; the remainder still need translation."),
    (r"批处理结束（(.+)），已保存 (\d+)/(\d+) 条，其余留待补译。", "Batch job ended ({0}). Saved {1}/{2} entries; the remainder still need translation."),
    (r"正在使用 ChatGPT 订阅：(.+)", "Using ChatGPT plan: {0}"),
    (r"(?P<label>超时秒数|重试次数|温度|Top P)必须为数字。", "{0} must be a number."),
    (r"(?P<label>超时秒数|重试次数|温度|Top P)必须在 (\S+) 至 (\S+) 之间。", "{0} must be between {1} and {2}."),
    (rf"请填写 {_PROVIDER} 的 API 密钥。", "Enter the API key for {0}."),
    (rf"一项原文超出 {_PROVIDER} 的请求大小上限。", "A source entry exceeds the request size limit for {0}."),
    (rf"{_PROVIDER} 响应中缺少译文。", "The {0} response did not contain a translation."),
    (rf"{_PROVIDER} 返回的译文数量或格式与本批次不一致。", "The number or format of translations returned by {0} does not match the batch."),
    (rf"{_PROVIDER} 输出达到长度上限，请减小批次或提高输出 Token 上限。", "{0} reached its output length limit. Use smaller batches or raise the output token limit."),
    (rf"{_PROVIDER} 未完成本批次译文。", "{0} did not finish translating the batch."),
    (rf"{_PROVIDER} 返回了无效的译文内容。", "{0} returned invalid translation content."),
    (rf"{_PROVIDER} 返回的译文 JSON 格式无效。", "{0} returned an invalid translation JSON structure."),
    (rf"请填写 {_PROVIDER} 的模型名称。", "Enter the model name for {0}."),
    (rf"{_PROVIDER} 返回的模型列表格式无效。", "{0} returned an invalid model list."),
    (rf"{_PROVIDER} 返回了无效的模型名称。", "{0} returned an invalid model name."),
    (rf"{_PROVIDER} 响应中缺少复核结果。", "The {0} response did not contain review results."),
    (rf"{_PROVIDER} 未完成本批次复核。", "{0} did not finish reviewing the batch."),
    (rf"{_PROVIDER} 返回了无效的复核结果内容。", "{0} returned invalid review results."),
    (rf"{_PROVIDER} 返回的复核结果 JSON 格式无效。", "{0} returned an invalid review JSON structure."),
    (r"第 (\d+) 项缺少有效的条目 ID。", "Entry {0} does not have a valid ID."),
    (r"第 (\d+) 项的条目 ID 重复。", "Entry {0} has a duplicate ID."),
    (r"第 (\d+) 项缺少有效的原文。", "Entry {0} has no valid source text."),
    (r"第 (\d+) 项的译文为空或格式无效。", "The translation for entry {0} is empty or incorrectly formatted."),
    (r"第 (\d+) 项的译文占位符与原文不一致。", "The translation for entry {0} has different placeholders from the source."),
    (r"第 (\d+) 项的译文 ID 与原文不一致。", "The translation ID for entry {0} does not match the source."),
    (r"第 (\d+) 项缺少可复核的现有译文。", "Entry {0} has no existing translation to review."),
    (r"第 (\d+) 项的复核 ID 与原文不一致。", "The review ID for entry {0} does not match the source."),
    (r"第 (\d+) 项的复核状态或内容无效。", "The review status or content for entry {0} is invalid."),
    (r"第 (\d+) 项的修订译文与现有译文相同。", "The suggested revision for entry {0} matches the current translation."),
    (r"服务返回 HTTP (\d+) 重定向。请填写目标服务的实际 API 地址。", "The service returned an HTTP {0} redirect. Enter the final API address."),
    (r"游戏包中的文件位置无效（(.+)）。", "Invalid file location in the game package ({0})."),
    (r"游戏包中文件位置重叠（(.+)）。", "Overlapping file locations in the game package ({0})."),
    (r"无法读取 ASAR 包外条目（(.+)）。", "Could not read the unpacked ASAR entry ({0})."),
    (r"重建后文件校验失败（(.+)）。", "A file failed verification after rebuilding ({0})."),
    (r"无法可靠解析游戏脚本（(.+)）。", "The game script could not be parsed reliably ({0})."),
    (r"译文格式无效（(.+)）。", "The translation is incorrectly formatted ({0})."),
    (r"译文中的占位符与原文不一致（(.+)）。", "The translation has different placeholders from the source ({0})."),
    (r"游戏包压缩文件校验失败（(.+)）。", "A compressed file failed game package verification ({0})."),
    (r"游戏包缺少运行时采集所需的文件：(.+)。", "The game package is missing files required for runtime capture: {0}."),
    (r"批处理请求失败：HTTP (\d+)。", "Batch request failed: HTTP {0}."),
    (r"第 (\d+) 项的译文地名及次数与原文不一致；缺少 (.+?)，多出 (.+?)。",
     "Entry {0}: the place names and their counts in the translation do not match the source; missing {1}, extra {2}."),
    (r"第 (\d+) 项的现有译文地名及次数与原文不一致；缺少 (.+?)，多出 (.+?)；请返回完整修订译文。",
     "Entry {0}: the place names and their counts in the current translation do not match the source; missing {1}, extra {2}. Return the complete corrected translation."),
    (r"第 (\d+) 项的现有译文地名及次数与原文不一致；缺少 (.+?)，多出 (.+?)。",
     "Entry {0}: the place names and their counts in the current translation do not match the source; missing {1}, extra {2}."),
    (r"第 (\d+) 项的译文缺少街道门牌号 (.+?)；请保留完整门牌数字。",
     "Entry {0}: the translation is missing street number(s) {1}; keep the full house numbers."),
    (r"第 (\d+) 项的现有译文缺少街道门牌号 (.+?)；请保留完整门牌数字。",
     "Entry {0}: the current translation is missing street number(s) {1}; keep the full house numbers."),
    (r"第 (\d+) 项包含无效的地名占位符。 地名占位符应原样保留且次数一致：(.+?)。",
     "Entry {0} contains an invalid place-name placeholder. Keep the place-name placeholders unchanged and at the same count: {1}."),
    (r"地名占位符应原样保留且次数一致：(.+?)。",
     "Keep the place-name placeholders unchanged and at the same count: {0}."),
    (r"第 (\d+) 项包含无效的地名占位符。", "Entry {0} contains an invalid place-name placeholder."),
    (r"(.+?) 已包含时间介词；请去掉紧邻占位符前的“在”，避免时间表达重复。",
     "{0} already includes a time preposition; remove the “在” immediately before the placeholder to avoid a duplicate time expression."),
    (r"(.+?) 是案件或罪名引用，不是日期；请调整译文。",
     "{0} is a case or charge reference, not a date. Adjust the translation."),
    (r"(.+?) 是名称或等级，不是数目。把它当作文本代入，去掉不成立的数量单位。",
     "{0} is a name or level, not a count. Treat it as text and remove the invalid quantity unit."),
    (r"(.+?) 是可为空的完整句子，不能放在需要具体日期的位置。",
     "{0} is an optional complete sentence and cannot be placed where a specific date is required."),
    (r"(.+?) 是证明须达到的标准。请修正它与各项要件之间的修饰关系。",
     "{0} is the standard of proof that must be met. Fix how it modifies each element."),
))


# Each entry includes the positions of nested app messages. Raw paths and sample
# translations pass through as data, even when they contain Chinese characters.
_COMPOSITE = tuple((re.compile(pattern, re.DOTALL), template, nested) for pattern, template, nested in (
    (r"第 (\d+) 项：(.+)", "Entry {0}:{1}", (1,)),
    (r"(.+。)请求编号：(req_[A-Fa-f0-9-]{8,64})", "{0} Request ID: {1}", (0,)),
    (r"无法迁移旧版程序数据：(.+)", "Could not migrate data from the previous version.{0}", (0,)),
    (r"无法读取程序配置：(.+)", "Could not read the application configuration.{0}", (0,)),
    (r"无法打开译文库：(.+)", "Could not open the translation memory:{0}", (0,)),
    (r"已保存 (\d+) 条，失败 (\d+) 条。(.*)", "Saved: {0} · Failed: {1}.{2}", (2,)),
    (r"(已暂停|部分未完成|翻译完成)，已保存 (\d+)/(\d+) 条。(.*)", "{0}. Saved {1}/{2} entries.{3}", (0, 3)),
    (r"已复核 (\d+) 条，失败 (\d+) 条。(.*)", "Reviewed: {0} · Failed: {1}.{2}", (2,)),
    (r"已暂停，已复核 (\d+)/(\d+) 条。(.*)", "Review paused. Reviewed {0}/{1} entries.{2}", (2,)),
    (r"(复核部分未完成|复核完成)，已复核 (\d+)/(\d+) 条。(.*)", "{0}. Reviewed {1}/{2} entries.{3}", (0, 3)),
    (rf"{_PROVIDER} 请求失败。(.*)", "{0} request failed.{1}", (1,)),
    (r"HTTP (\d+)。(.*)", "HTTP {0}.{1}", (1,)),
    (r"无法扫描游戏包（(.+?)）：(.*)", "Could not scan the game package ({0}).{1}", (1,)),
    (r"无法生成翻译游戏包：(.*)", "Could not build the translated game package.{0}", (0,)),
))


def localize(text: str, language: str = "zh-CN") -> str:
    """Translate app-owned status or error text for display in the chosen UI language."""
    if language.lower().replace("_", "-").split("-")[0] != "en":
        return text
    if text in _EXACT:
        return _EXACT[text]
    sample = "连接成功。示例译文："
    if text.startswith(sample):
        return "Connection successful. Sample translation: " + text[len(sample):]
    for pattern, template, nested in _COMPOSITE:
        match = pattern.fullmatch(text)
        if match:
            values = list(match.groups())
            for index in nested:
                if values[index]:
                    separator = " " if index == len(values) - 1 else ""
                    values[index] = separator + localize(values[index], language)
            return template.format(*values)
    for pattern, template in _PATTERNS:
        match = pattern.fullmatch(text)
        if match:
            values = list(match.groups())
            if "label" in pattern.groupindex:
                values[0] = _EXACT.get(values[0], values[0])
            return template.format(*values)
    return text
