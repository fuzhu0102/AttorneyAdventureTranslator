"""English strings and language controls for the desktop application."""

from math import cos, pi, sin

from PySide6.QtCore import QLibraryInfo, QLocale, QPointF, QRectF, QTranslator, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap, QPolygonF


language = "zh-CN"


HELP = {
    "游戏目录": ("选择 Steam 安装目录中包含 resources 文件夹的游戏根目录。扫描只读取游戏文件。",
                 "Select the game folder that contains the resources directory. Scanning only reads game files."),
    "译入语言": ("选择译文与补丁使用的语言。也可以输入语言代码，例如 zh-CN、ja 或 pt-BR。每种语言有独立的译文库。",
                 "Choose the language used by translations and patches, or enter a tag such as zh-CN, ja, or pt-BR. Translation memory is separate for each language."),
    "自动查找": ("在 Steam 的库中查找游戏目录。若找不到，可以点击浏览手动选择。",
                 "Find the game in your Steam libraries. Use Browse to select the folder manually if needed."),
    "预计剩余时间": ("根据本次任务已经处理的条目和用时估算。批次速度、重试或服务限流会使估算变化。",
                     "Estimated from the entries processed and time elapsed in this run. Batch speed, retries, and rate limits can change the estimate."),
    "开始翻译": ("处理当前语言中还没有译文且未锁定的条目。已保存的译文保留，可以暂停后继续。",
                 "Translate unlocked entries that have no translation in this language. Saved results are kept when you pause and resume."),
    "继续上次翻译": ("只继续上次翻译或重译尚未完成的条目。已经保存的结果无需再请求。",
                     "Finish only the entries left over from a translation or retranslation. Completed entries do not need another request."),
    "开始复核": ("请语言模型核对已有的未锁定译文。结果会出现在复核建议里，逐条或批量确认后才写入译文库。",
                 "Ask a language model to check existing unlocked translations. Suggestions are saved separately, then written to memory when you apply them."),
    "查看复核建议…": ("比较原文、当前译文和建议译文。可以选中一条或一组应用，也可以忽略建议。",
                      "Compare the source, current translation, and proposed wording. Apply individual or grouped suggestions, or dismiss them."),
    "导出 app.asar…": ("把现有译文生成独立的 app.asar 补丁，保存到你选择的位置。导出不会写入游戏目录。",
                       "Build an app.asar patch from saved translations and export it to a folder you choose. Export leaves the installed game alone."),
    "安装到游戏…": ("将补丁写入游戏安装目录，并备份当前版本的原始文件。启动游戏后可看到译文。",
                    "Install the patch in the game folder and back up the original file for this game version. The game shows translations after you relaunch it."),
    "恢复原版…": ("使用备份恢复原始 app.asar。译文库中的翻译、锁定和手工编辑会保留。",
                   "Restore the original app.asar from the backup. Saved translations, locks, and edits remain in translation memory."),
    "重译选中条目…": ("只重译所选的未锁定条目，可以用 Ctrl 或 Shift 多选。已有译文可能被替换。",
                      "Retranslate only the selected unlocked entries. Use Ctrl or Shift to select multiple rows. Existing translations can be replaced."),
    "锁定这条译文，自动翻译时跳过": ("锁定后，自动翻译、重译和复核会跳过这条译文。仍可手工编辑或解除锁定。",
                                    "Automatic translation, retranslation, and review skip locked entries. You can still edit or unlock them manually."),
    "导入译文库…": ("从之前导出的 JSON 载入当前语言的译文。只有匹配原文和条目标识的未锁定条目会更新。",
                    "Load translations for this language from exported JSON. Only unlocked entries with matching identifiers and source text are updated."),
    "导出译文库…": ("将该语言已保存的译文和锁定状态导出为 JSON，可用于备份或导入。",
                    "Save the language’s translations and locks as JSON for backup or import."),
    "当前配置方案": ("每个方案单独保存服务、模型、提示词、术语表和请求设置。切换方案会保留本次打开期间的修改，点击保存后才写入文件。",
                    "Profiles keep providers, models, prompts, glossary, and request settings together. Switching keeps draft changes for this session. Select Save to write them to disk."),
    "服务": ("选择实际处理文本的服务。快速翻译可用机器翻译或语言模型。上下文模式和复核需要语言模型。",
             "Choose the service that processes text. Quick translation supports machine translation or a language model. Context mode and review require a language model."),
    "API 密钥": ("从所选服务的开发者控制台取得 API 密钥。每种服务保留独立密钥，切换回来即可继续使用原来的密钥。",
                 "Get a key from the selected provider’s developer console. Each provider keeps its own key, which comes back when you switch to that provider."),
    "在这台 Windows 电脑上记住密钥": ("勾选后，密钥会用 Windows 当前用户的凭据加密保存。不勾选时关闭程序会清除密钥。",
                                      "Save the key encrypted for the current Windows user. Leave this unchecked to discard the key when you close the app."),
    "Azure 区域": ("按 Azure 翻译资源的区域填写，例如 eastasia。全局资源可按 Azure 配置留空。",
                   "Enter the region of the Azure Translator resource, such as eastasia. Global resources can use an empty value if configured that way in Azure."),
    "服务地址": ("填写兼容 API 的根地址，通常以 /v1 结尾。自定义服务会收到你提供的密钥和翻译请求，请使用信任的地址。",
                 "Enter the base URL of the compatible API, often ending in /v1. Use an endpoint you trust with the key and text you submit."),
    "模型": ("选择负责生成译文的模型。获取模型会查询当前服务的列表；地址和密钥适用时需先填写。",
             "Select the model that generates translations. Get models queries the current service. Enter the endpoint and key first when required."),
    "获取模型": ("查询当前账户或服务可用的模型。选中模型后，点击配置方案旁的保存才能写入文件。",
                 "List models available to the current account or provider. Select Save next to the profile to keep your choice on disk."),
    "模型参数…": ("高级设置可调整模型支持的思考深度、采样或输出限制。留空使用服务默认值。",
                   "Adjust supported reasoning, sampling, or output limits. Leave options blank to use service defaults."),
    "测试连接": ("向当前服务发送一条示例文本，验证账户、模型和参数是否能成功翻译。它会使用服务配额。",
                 "Translate one sample to check the account, model, and parameters. The test uses provider capacity."),
    "ChatGPT 账户": ("使用系统浏览器登录并授权当前应用。此登录供本机配置中选择 ChatGPT 订阅的服务共用。",
                     "Sign in and authorize the application in your system browser. All profiles on this PC that use ChatGPT subscription share the sign-in."),
    "工作模式": ("快速翻译直接处理原文。上下文翻译加入同一序列的邻近文本。混合模式先机器翻译，再用语言模型润色。",
                 "Quick translation handles source text directly. Context mode adds nearby source text. Hybrid mode drafts with machine translation and then refines with a language model."),
    "前后文各取条数": ("从同一原文序列的前后各最多取指定条数，最多是设置值的两倍。0 表示只提供目标条目及其位置。",
                      "Include up to this many source entries before and after the target in the same sequence, at most twice the setting in total. Use 0 for target entries and their locations only."),
    "模型提示词": ("为语言模型指定语气、风格和翻译要求。花括号变量会插入原文、上下文和术语。可以使用预设或恢复默认。",
                   "Give the language model tone, style, and translation instructions. Variables in braces insert source text, context, and terminology. Use a preset or reset to the default."),
    "提示词预设": ("选择预设后，点击使用预设会替换当前翻译提示词。可继续编辑预设中的内容。",
                   "Choose a preset and select Use preset to replace the translation prompt. You can edit the resulting prompt."),
    "复核范围": ("逐条复核每次只检查一个条目。按段复核每次检查一个完整段落中的可复核译文。两者都可使用相邻原文。",
                 "Individual review checks one entry per request. Segment review checks the eligible translations from one complete segment per request. Both can include nearby source text."),
    "复核提示词": ("单独指定复核要检查的内容，例如证词是否忠于原文、称谓是否一致。提示词不影响翻译策略。",
                   "Instruct review to check details such as fidelity to testimony or consistency of titles. This prompt applies to review."),
    "术语表": ("每行写一个原词 = 译法。语言模型翻译或复核时可参考这些约定，以统一人物、地名和法庭用语。",
               "Enter one source term = translation per line. A language model can use these preferences for consistent names, places, and courtroom terms."),
    "单次请求超时": ("一次网络请求最多等待的秒数。模型生成较慢时可适当提高这个值。",
                     "How many seconds to wait for a request. Increase the limit if the model takes longer to respond."),
    "失败重试次数": ("请求遇到可重试的临时错误时再试的次数。每次重试可能增加任务总用时。",
                     "Number of retries after a temporary error. Retries can add to the total run time."),
    "每批文本上限": ("一次请求最多包含多少条待译文本。较长文本或同段范围可能让实际批次更小。",
                     "Maximum number of target entries in a request. Long entries and segment boundaries can produce smaller batches."),
    "同时翻译多个批次": ("打开后同时处理多个批次。较高并发可能触发服务限流，关闭时按顺序处理。",
                        "Process several batches at once. Higher concurrency can trigger rate limits. Turn off to process batches in order."),
    "并发请求上限": ("同时发出的请求数上限。只有开启并行处理时才使用。",
                     "Maximum number of simultaneous requests. Applies when parallel processing is enabled."),
    "打开数据文件夹": ("打开本工具的数据位置，可查看本机设置与译文库文件夹。",
                       "Open the app’s data folder to locate settings and translation memory folders."),
    "温度": ("抽样随机性。接近 0 的值通常更稳定，较高值可能增加表达变化。部分模型只支持服务默认值。",
             "Sampling randomness. Values near 0 usually give more consistent wording, while higher settings increase variation. Some models accept only the service default."),
    "Top P": ("累积概率抽样范围。数值越小，模型考虑的低概率词越少。多数情况保持默认即可。",
              "Cumulative probability cutoff for sampling. Lower values reduce the range of less likely tokens the model considers. The default usually works well."),
    "最大输出 Token 数": ("模型单次响应的输出上限。太低可能截断译文或 JSON，导致该批失败。",
                         "Output limit for a single model response. A small limit can cut off a translation or JSON and fail the batch."),
    "思考开关": ("在模型和服务支持时启用或关闭额外推理。推理可能增加请求时间。",
                 "Enable or disable extra reasoning when supported. Reasoning can increase request time."),
    "思考深度": ("在模型支持时控制推理量。更高的深度可能让模型花更多时间检查上下文。",
                 "Control how much reasoning the model uses when supported. Higher settings can make the model spend more time checking context."),
    "思考参数格式": ("选择自定义兼容服务接受的推理参数格式。只有接口明确使用 Qwen4 模板字段时，才选 Qwen4。",
                     "Select the reasoning parameter format accepted by your custom endpoint. Use Qwen4 only for endpoints that expect Qwen4 template fields."),
    "额外请求参数（JSON）": ("输入要附加到请求的 JSON 对象。仅填写模型文档中支持的服务参数。",
                            "Enter a JSON object of additional request fields supported by your model and provider."),
    "选中本组": ("选中当前建议所在组的全部建议。组内条目来自同一段原文。",
                 "Select all suggestions in the current group. Grouped entries come from the same source section."),
    "应用全部可用建议": ("写入所有未失效的建议。原译文已变化或锁定而导致失效的建议会留在列表里。",
                        "Apply every valid suggestion. Outdated suggestions remain if the translation changed or was locked."),
}


def help_text(topic: str) -> str:
    return HELP[topic][1 if language == "en" else 0]


ENGLISH = {
    "·未保存": "· Unsaved", "·已保存": "· Saved", "配置方案状态": "Profile status",
    "保存所有配置方案的修改": "Save changes to all profiles",
    "其他配置方案有未保存的修改": "Other profiles have unsaved changes",
    "移除「{name}」？保存后才会删除文件中的方案。": "Remove “{name}”? The profile is removed from disk when you save.",
    "配置方案有未保存的修改": "Unsaved profile changes",
    "继续关闭会丢弃所有未保存的配置方案修改。": "Closing will discard all unsaved profile changes.",
    "不保存并关闭": "Close without saving",
    "帮助：{control}": "Help for {control}",
    "预计剩余时间": "Estimated time remaining", "正在估算剩余时间…": "Estimating time remaining…",
    "预计剩余 {duration}": "About {duration} remaining", "{seconds} 秒": "{seconds}s", "{minutes} 分钟": "{minutes}m",
    "{hours} 小时 {minutes} 分钟": "{hours}h {minutes}m", "{days} 天 {hours} 小时": "{days}d {hours}h",
    "机器翻译初稿已保存。可切换到语言模型，复核术语、人物称谓和线索的一致性。": "The machine-translated draft is saved. You can switch to a language model to review terms, forms of address, and clues for consistency.",
    "使用 ChatGPT 订阅": "ChatGPT subscription", "ChatGPT 账户": "ChatGPT account",
    "使用 ChatGPT 继续": "Continue with ChatGPT", "退出 ChatGPT 登录": "Sign out of ChatGPT",
    "添加 ChatGPT 账户": "Add ChatGPT account", "选择已保存的 ChatGPT 账户": "Select a saved ChatGPT account",
    "切换 ChatGPT 账户": "Switch ChatGPT account", "正在使用 ChatGPT 方案": "Using your ChatGPT plan",
    "管理用量": "Manage usage", "无法打开 ChatGPT 用量设置": "Could not open ChatGPT usage settings",
    "此应用中符合条件的翻译请求会使用你的 ChatGPT 方案或额度。可在 ChatGPT 设置中查看和管理用量。": "Eligible translation requests use your ChatGPT plan or credits. View and manage usage in ChatGPT settings.",
    "知道了": "Got it", "当前 ChatGPT 账户未返回可用模型。": "This ChatGPT account did not return any available models.",
    "未登录": "Signed out", "已登录": "Signed in", "已登录为 {name}": "Signed in as {name}",
    "等待授权翻译访问": "Translation access needs authorization", "登录已过期，请重新登录。": "Session expired. Sign in again.",
    "在浏览器中完成 ChatGPT 登录与授权。完成后本应用会继续。": "Sign in and authorize access in your browser. The app will continue when you finish.",
    "登录 ChatGPT": "Sign in to ChatGPT", "退出 ChatGPT 登录？": "Sign out of ChatGPT?",
    "退出后，本机使用 ChatGPT 订阅的方案需要重新登录。": "Profiles on this PC using ChatGPT subscription will need to sign in again.",
    "已取消 ChatGPT 登录。": "ChatGPT sign-in canceled.", "已连接 ChatGPT。": "Connected to ChatGPT.",
    "请先使用 ChatGPT 继续并授权翻译访问。": "Continue with ChatGPT and authorize translation access first.",
    "请获取模型并选择一个可用模型。": "Get models and choose one that is available.",
    "ChatGPT 订阅仅显示支持的思考设置。留空使用服务默认值。": "ChatGPT subscription shows supported reasoning settings. Leave a setting blank to use the service default.",
    "复核建议": "Review suggestions",
    "当前译文": "Current translation", "建议译文": "Proposed translation", "建议理由": "Reason",
    "已失效": "Outdated", "待确认": "Pending", "检查建议理由后再应用。已失效的建议可以忽略。": "Check the reasons before applying suggestions. You can dismiss outdated suggestions.",
    "共 {count:,} 条建议 · {stale:,} 条已失效": "{count:,} suggestions · {stale:,} outdated",
    "选中本组": "Select group", "第 {number} 组": "Group {number}",
    "请求包含 {count:,} 条补充上下文": "Request included {count:,} additional context entries",
    "忽略选中建议": "Dismiss selected", "应用选中建议": "Apply selected", "应用全部可用建议": "Apply all available", "关闭": "Close",
    "应用复核建议": "Apply review suggestions", "应用建议": "Apply suggestions",
    "将用 {count:,} 条建议替换当前译文。应用后可在译文库中编辑。": "Replace current translations with {count:,} suggestions? You can edit the results in Translation Memory.",
    "忽略复核建议": "Dismiss review suggestions", "忽略建议": "Dismiss suggestions",
    "从建议列表移除 {count:,} 条建议？当前译文会保留。": "Remove {count:,} suggestions and keep the current translations?",
    "开始复核": "Start review", "继续复核": "Resume review", "暂停复核": "Pause review", "查看复核建议…": "Review suggestions…",
    "搜索、编辑或重译当前目标语言的条目。按住 Ctrl 或 Shift 可选择多行。": "Search, edit, or retranslate entries for this language. Hold Ctrl or Shift to select multiple rows.",
    "重译选中条目…": "Retranslate selected…", "重译选中条目": "Retranslate selected entries",
    "重译所选的 {count:,} 条未锁定文本？已有译文可能被替换，并产生服务费用。": "Retranslate {count:,} selected unlocked entries? Existing translations may be replaced, and your provider may charge you.",
    "复核设置": "Review settings", "复核会生成建议供确认。混合模式使用润色模型，其他模式使用当前的语言模型。": "Review generates suggestions for you to confirm. Hybrid mode uses the review model. Other modes use the current language model.",
    "复核范围": "Review scope", "逐条复核": "Review individually", "按段复核": "Review by segment",
    "每次请求复核一条译文，并附上指定范围内的前后原文。": "Each request reviews one translation and includes the source entries before and after it.",
    "每次请求复核一个完整段落中的可复核译文，并附上指定范围内的前后原文。": "Each request reviews the eligible translations from one complete segment and includes nearby source entries within the selected range.",
    "同一原文序列前后的条数。0 表示只提供待复核条目及其位置。": "Number of source entries before and after each item in the same sequence. Set to 0 to include only the items under review and their locations.",
    "复核提示词": "Review prompt", "恢复默认复核提示词": "Reset the review prompt",
    "请配置复核服务": "Set up a review service", "复核需要语言模型。请在服务与设置中配置模型。": "Review requires a language model. Select and configure one in Settings.",
    "准备复核…": "Preparing review…", "复核译文": "Review translations", "读取复核建议": "Load review suggestions",
    "正在暂停。已保存的建议可随时查看，剩余条目可继续复核。": "Pausing. Saved suggestions are available, and you can resume reviewing the remaining entries.",
    "当前没有待确认的复核建议。": "There are no review suggestions awaiting confirmation.",
    "已应用 {count:,} 条复核建议。": "Applied {count:,} review suggestions.",
    "已忽略 {count:,} 条复核建议。": "Dismissed {count:,} review suggestions.",
    "已暂停。点击继续复核可处理剩余译文。": "Paused. Resume review to continue with the remaining translations.",
    "可复核 {count:,} 条已有译文。复核建议需要确认后才会应用。": "{count:,} existing translations can be reviewed. Confirm suggestions to apply them.",
    "结合文本位置和同一段落、场景或界面中可识别的前后原文翻译。": "Use text location and nearby source text when a shared section, scene, or screen can be identified.",
    "模型参数…": "Model parameters…", "模型调用参数": "Model parameters",
    "留空或选择「服务默认」会使用服务默认设置。支持的参数因模型而异。": "Leave a field blank or choose Service default to use the server's defaults. Supported settings vary by model.",
    "Top P": "Top P", "最大输出 Token 数": "Maximum output tokens", "如 4096": "e.g. 4096",
    "服务默认": "Service default", "开启": "On", "关闭": "Off", "最低": "Minimal", "低": "Low",
    "中": "Medium", "高": "High", "很高": "Very high", "最高": "Maximum",
    "思考开关": "Thinking", "思考深度": "Reasoning effort", "思考参数格式": "Thinking parameter format",
    "Qwen4 模板": "Qwen4 template", "通用兼容格式": "Standard compatibility",
    "支持 Qwen4 模板参数的接口可选 Qwen4 模板。思考深度可使用关闭、低、高和很高。": "Choose the Qwen4 template for endpoints that accept Qwen4 template parameters. Available levels are Off, Low, High, and Very high.",
    "额外请求参数（JSON）": "Additional request fields (JSON)",
    "JSON 可添加服务专用字段。同名参数以 JSON 中的值为准。": "Use JSON for provider-specific fields. JSON values override fields with the same name.",
    "温度和 Top P 需为数字，最大输出 Token 数需为整数。": "Enter numbers for temperature and top P and a whole number for maximum output tokens.",
    "前后文各取条数": "Context entries per side",
    "每条最多附上 {count} 条相邻原文。": "Attach up to {count} neighboring source entries per item.",
    "只提供当前批次文本和条目位置。": "Send the current batch and entry locations.",
    "同时翻译多个批次": "Translate multiple batches in parallel",
    "打开数据文件夹": "Open data folder", "无法打开数据文件夹": "Could not open data folder",
    "简体中文": "Simplified Chinese", "繁体中文": "Traditional Chinese", "日本语": "Japanese", "韩语": "Korean",
    "英语": "English", "法语": "French", "德语": "German", "西班牙语": "Spanish",
    "巴西葡萄牙语": "Brazilian Portuguese", "意大利语": "Italian", "俄语": "Russian",
    "波兰语": "Polish", "阿拉伯语": "Arabic", "越南语": "Vietnamese", "泰语": "Thai",
    "快速翻译": "Quick translation", "使用一个服务翻译待处理文本。": "Translate pending text with one service.",
    "上下文翻译": "Context-aware translation", "结合当前批次的原文、界面位置和场景信息翻译。": "Use the current batch, interface locations, and scene details as context.",
    "复核已有译文": "Review existing translations", "用语言模型核对原文和已有译文。勾选强制重译以处理已有译文。": "Compare existing translations to the source with a language model. Select Retranslate to include existing translations.",
    "机器初译 + 模型润色": "Machine translation + model review", "先用机器翻译，再由独立的语言模型结合上下文润色。": "Draft with machine translation, then refine with a language model.",
    "默认": "Default", "法庭对白": "Courtroom dialogue", "界面与菜单": "Interface and menus",
    "\n庭审用语要准确，证词与反驳要清晰。保留人物之间的语气差异及对白节奏。": "\nUse accurate courtroom terms and keep testimony and rebuttals clear. Preserve each character’s tone and the pace of dialogue.",
    "\n界面文案尽量简短自然，按钮使用清晰的动词，同一功能的名称始终一致。": "\nKeep interface text short and natural. Use clear verbs on buttons and consistent labels for the same feature.",
    "状态": "Status", "原文": "Source", "译文": "Translation", "已锁定": "Locked", "已翻译": "Translated", "未翻译": "Untranslated",
    "编辑译文": "Edit translation", "请保留占位符 {markers}": "Keep these placeholders: {markers}",
    "锁定这条译文，自动翻译时跳过": "Lock this entry to keep it out of automatic translation",
    "保存": "Save", "取消": "Cancel", "粘贴服务提供的密钥": "Paste the key provided by the service", "显示": "Show", "隐藏": "Hide",
    "显示或隐藏 API 密钥": "Show or hide the API key", "在这台 Windows 电脑上记住密钥": "Remember the key on this Windows PC",
    "例如 eastasia": "For example, eastasia", "键入模型名，或从列表选择": "Enter a model name or select one from the list",
    "获取模型": "Get models", "测试连接": "Test connection", "服务": "Service", "API 密钥": "API key", "Azure 区域": "Azure region",
    "服务地址": "Endpoint", "模型": "Model", "温度": "Temperature", "可留空": "Optional",
    "默认 http://127.0.0.1:11434/v1": "Default: http://127.0.0.1:11434/v1", "例如 https://…/v1": "For example, https://…/v1",
    "译": "A", "庭审翻译台": "Translation Desk", "翻译工作台": "Workspace", "译文库": "Translation Memory", "服务与设置": "Settings",
    "等待扫描游戏": "Ready to scan", "等待扫描游戏。": "Ready to scan the game.",
    "扫描游戏、处理对白与界面文本，再安装或导出翻译补丁。": "Scan the game, translate dialogue and menus, and install or export the patch.",
    "游戏与语言": "Game and language", "选择 Steam 中的游戏安装文件夹": "Select the Steam game installation folder",
    "浏览…": "Browse…", "自动查找": "Auto-detect", "游戏目录": "Game folder", "译入语言": "Target language",
    "选择常用语言，或输入自定义 BCP 47 语言代码，例如 zh-HK。": "Select a language or enter a BCP 47 language tag such as zh-HK.",
    "扫描游戏": "Scan game", "游戏版本": "Game version", "文本条目": "Text entries", "已有译文": "Translated",
    "自动翻译": "Automatic translation", "服务设置": "Service settings", "强制重译已有译文（保留锁定条目）": "Retranslate existing entries (keep locked entries)",
    "翻译进度": "Translation progress", "开始翻译": "Translate", "继续上次翻译": "Resume translation", "暂停翻译": "Pause",
    "游戏补丁": "Game patch", "安装前退出游戏。安装时会备份当前版本的原始文件，供恢复使用。": "Close the game before installing. The original file will be backed up for restoration.",
    "等待扫描": "Ready to scan", "导出 app.asar…": "Export app.asar…", "安装到游戏…": "Install patch…", "恢复原版…": "Restore original…",
    "搜索、修改或锁定当前目标语言的译文。锁定的条目会保留手工修改。": "Find, edit, or lock translations for the current language. Lock entries to keep manual edits.",
    "条目浏览": "Entries", "搜索原文、译文或场景": "Search source, translation, or scene", "搜索译文库": "Search translation memory",
    "翻译状态筛选": "Translation status filter", "全部状态": "All statuses", "译文条目": "Translation entries",
    "编辑所选…": "Edit selected…", "导入译文库…": "Import memory…", "导出译文库…": "Export memory…",
    "保存常用的翻译服务、模型和术语配置，按需切换。": "Save and switch between translation providers, models, and glossaries.",
    "配置方案": "Profiles", "当前配置方案": "Current profile", "新建…": "New…", "重命名…": "Rename…", "删除…": "Delete…",
    "翻译路径": "Translation workflow", "工作模式": "Mode", "润色服务": "Review service",
    "此语言模型会收到原文、上下文和机器初译。": "This model receives the source, context, and machine-translated draft.",
    "模型提示词": "Model prompt", "提示词用于语言模型。预设会覆盖编辑框中的文字。": "The language model uses this prompt. Applying a preset replaces the current text.",
    "提示词预设": "Prompt preset", "使用预设": "Use preset", "恢复默认…": "Reset…", "输入模型需要遵循的翻译要求": "Enter instructions for the translation model",
    "可用变量  {source_language}、{target_language}、{scene}、{context}、{glossary}、{text}": "Available variables: {source_language}, {target_language}, {scene}, {context}, {glossary}, {text}",
    "术语表": "Glossary", "每行填写一组原词和译法，例如 Phoenix Wright = 成步堂龙一。": "Enter one source term and its translation per line, for example Phoenix Wright = 成步堂龙一.",
    "原文术语 = 统一译法": "Source term = preferred translation", "请求设置": "Request settings",
    " 秒": " s", " 次": "", " 条": "", " 路": "", "单次请求超时": "Request timeout", "失败重试次数": "Retries",
    "每批文本上限": "Entries per batch", "并发请求上限": "Concurrent requests", "保存设置": "Save settings",
    "未勾选记住密钥时，密钥只用于当前会话。": "Your key stays in this session unless you choose to remember it.",
    "已保存。未勾选记住密钥时，密钥只用于当前会话。": "Saved. Your key stays in this session unless you choose to remember it.",
    "保存设置失败。{error}": "Could not save settings. {error}", "保存设置失败": "Could not save settings",
    "给配置方案起个名字": "Give this profile a name", "名称已存在": "Name already in use", "请输入一个尚未使用的方案名称。": "Choose a unique profile name.",
    "名称过长": "Name too long", "配置方案名称最多可填写 36 个字符。": "Use up to 36 characters for the profile name.",
    "新建配置方案": "New profile", "重命名配置方案": "Rename profile", "删除配置方案": "Delete profile",
    "删除「{name}」及其中保存的设置？": "Delete “{name}” and its saved settings?", "删除方案": "Delete profile",
    "恢复默认提示词": "Reset model prompt", "使用默认内容替换当前提示词？": "Replace the current prompt with the default?", "恢复默认": "Reset to default",
    "没有可选模型": "No models available", "服务返回的模型列表为空。可以在模型框中直接填写模型名。": "The service returned an empty list. You can enter a model name directly.",
    "选择模型": "Choose a model", "选择此配置使用的模型": "Choose a model for this profile", "连接成功": "Connection successful",
    "选择游戏安装目录": "Choose the game installation folder", "未找到游戏": "Game not found",
    "请点击浏览，选择 Steam 的游戏安装目录。": "Click Browse and select the game’s Steam installation folder.",
    "请选择游戏安装目录后扫描。": "Choose the game installation folder, then scan.", "查找游戏": "Find game",
    "请选择游戏目录": "Choose the game folder", "在 Steam 的游戏管理菜单中可打开本地文件所在目录。": "Open the game’s local files using the Manage menu in Steam.",
    "请填写目标语言": "Choose a target language", "从列表选择一种语言，或输入语言代码，例如 zh-CN、ja、pt-BR。": "Choose a language from the list or enter a code such as zh-CN, ja, or pt-BR.",
    "正在扫描游戏文本…": "Scanning game text…", "已载入 {count:,} 条文本。": "Loaded {count:,} text entries.",
    "目录或目标语言已更改，请重新扫描。": "The folder or target language changed. Scan again to continue.",
    "请为此模式选择语言模型服务。": "Choose a language model for this mode.", "请为初译选择机器翻译服务，然后配置润色模型。": "Choose a machine translation service for the draft, then configure a review model.",
    "请调整翻译路径": "Check the translation workflow", "请补全服务设置": "Complete service settings",
    "{name} 需要填写{fields}。": "{name} requires these fields: {fields}.", "、": ", ",
    "强制重译": "Retranslate", "已有的未锁定译文可能会被覆盖，并产生服务费用。继续？": "Existing unlocked translations may be replaced, and your provider may charge you. Continue?",
    "开始重译": "Retranslate", "准备翻译…": "Preparing to translate…", "翻译文本": "Translate text",
    "正在暂停。已保存的译文可在下次翻译时继续使用。": "Pausing. Your next run will use the translations already saved.",
    "导出翻译补丁": "Export translation patch", "ASAR 文件 (*.asar)": "ASAR files (*.asar)",
    "已导出 {count:,} 条译文。文件位于 {path}": "Exported {count:,} translations to {path}",
    "安装翻译补丁": "Install translation patch", "安装补丁": "Install patch",
    "关闭游戏后再继续。将在以下目录安装 {target} 翻译，并保留当前版本的原始文件供恢复。\n\n{folder}": "Close the game before continuing. The {target} patch will be installed and the original file backed up.\n\n{folder}",
    "已安装 {count:,} 条译文。可以启动游戏查看。": "Installed {count:,} translations. Start the game to see the patch.",
    "恢复游戏原版": "Restore original game", "恢复原版": "Restore original",
    "关闭游戏后再继续。将从备份恢复以下目录的原始游戏文件。译文库会保留。\n\n{folder}": "Close the game before continuing. The original game file will be restored from the backup. Your translation memory will be kept.\n\n{folder}",
    "已恢复原版游戏文件。": "The original game file has been restored.", "保存手工译文": "Save manual translation",
    "已保存修改。": "Changes saved.", "导入译文库": "Import translation memory", "导出译文库": "Export translation memory",
    "译文库 (*.json)": "Translation memories (*.json)", "译文库-{target}.json": "translation-memory-{target}.json", "导入": "Import",
    "导入会更新匹配的未锁定译文。锁定的译文会保留。": "Importing updates matching unlocked entries and keeps locked entries.",
    "已导入 {count:,} 条译文。": "Imported {count:,} translations.", "已导出至 {path}": "Exported to {path}",
    "已暂停。再次开始翻译即可继续处理剩余文本。": "Paused. Start translation again to continue with the remaining text.",
    "{name}失败。": "Could not complete: {name}.", "{name}失败": "Could not complete: {name}",
    "预计处理 {count:,} 条 · {chars:,} 个原文字符。费用以所选服务为准。": "Estimated {count:,} entries · {chars:,} source characters. The provider sets the price.",
    "扫描完成后会显示待翻译条数和原文字符数。": "Scan to see how many entries and source characters need translation.",
    "当前方案  {profile}  ·  {provider}  ·  {mode}": "Current profile  {profile}  ·  {provider}  ·  {mode}",
    "正在{name}…": "In progress: {name}…", "已载入 · {target}": "Loaded · {target}",
    "检测补丁状态": "Checking patch status", "已安装翻译补丁": "Translation patch installed", "原版游戏文件": "Original game file",
    "上次翻译还有 {count:,} 条待处理。": "{count:,} entries remain from the last translation.",
    "{name}已取消。": "Canceled: {name}.",
    "显示 {visible:,} / {total:,} 条 · {target}": "Showing {visible:,} / {total:,} entries · {target}",
    "请先在翻译工作台扫描游戏。": "Scan the game in Workspace to view entries.",
    "任务正在运行": "Task in progress", "当前任务结束后关闭窗口？": "Close the window when the current task ends?", "结束后关闭": "Close when done",
    "{error}\n\n关闭窗口会丢失未保存的设置。": "{error}\n\nClosing the window will discard unsaved settings.", "关闭窗口": "Close window",
    "无法启动翻译工具": "Could not start the translation tool", "已载入游戏文本。": "Game text loaded.",
    "扫描后项目状态无效。": "The project state is invalid after scanning.",
}


def tr(text: str, **values) -> str:
    translated = ENGLISH.get(text, text) if language == "en" else text
    return translated.format(**values) if values else translated


def set_language(app, code: str) -> None:
    global language
    language = "en" if code == "en" else "zh-CN"
    QLocale.setDefault(QLocale("en_US" if language == "en" else "zh_CN"))
    old = getattr(app, "ui_qt_translator", None)
    if old is not None:
        app.removeTranslator(old)
        old.deleteLater()
        app.ui_qt_translator = None
    if language == "zh-CN":
        translator = QTranslator(app)
        if translator.load("qtbase_zh_CN", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            app.installTranslator(translator)
            app.ui_qt_translator = translator


def flag_icon(chinese: bool) -> QIcon:
    pixmap = QPixmap(42, 28)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    clipping = QPainterPath()
    clipping.addRoundedRect(QRectF(0, 0, 42, 28), 3, 3)
    painter.setClipPath(clipping)
    painter.setPen(Qt.PenStyle.NoPen)
    if chinese:
        painter.fillRect(0, 0, 42, 28, QColor("#de2910"))
        painter.setBrush(QColor("#ffde00"))
        for x, y, radius in ((8, 8, 5), (16, 4, 1.8), (19, 7, 1.8), (19, 11, 1.8), (16, 14, 1.8)):
            points = []
            for index in range(10):
                distance = radius if index % 2 == 0 else radius * .4
                angle = (index - 2.5) * pi / 5
                points.append(QPointF(x + distance * cos(angle), y + distance * sin(angle)))
            painter.drawPolygon(QPolygonF(points))
    else:
        painter.fillRect(0, 0, 42, 28, QColor("#ffffff"))
        for stripe in range(0, 13, 2):
            painter.fillRect(QRectF(0, stripe * 28 / 13, 42, 28 / 13), QColor("#b51e36"))
        painter.fillRect(QRectF(0, 0, 18, 15), QColor("#294774"))
        painter.setBrush(QColor("#ffffff"))
        for y in (3, 6, 9, 12):
            for x in (3, 7, 11, 15):
                painter.drawEllipse(QPointF(x, y), .65, .65)
    painter.end()
    return QIcon(pixmap)
