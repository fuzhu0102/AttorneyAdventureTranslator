# Attorney Adventure 汉化器 v0.1.8.1

这是专门给 Steam 版 **Attorney Adventure** 做的 Windows 汉化器。游戏安装目录也可能叫 **Alien Attorney Adventure**。它可以翻译菜单、剧情和庭审文本，保存你改过的译文，在游戏更新后接着翻译新内容。

[下载 Windows 版](https://github.com/fuzhu0102/AttorneyAdventureTranslator/releases/latest) · [导入简中译文包](#导入简中译文包) · [自己翻译](#自己翻译) · [当前局限](#当前局限) · [English](#english-quick-start)

**想直接玩中文版，可以先导入现成译文。** v0.1.8.1 起支持共享译文包。导入和安装都在本机完成，无需登录翻译服务或填写密钥。

## 导入简中译文包

1. 在[发布页](https://github.com/fuzhu0102/AttorneyAdventureTranslator/releases/tag/v0.1.8.1)的 **Assets** 下下载 [汉化器 EXE](https://github.com/fuzhu0102/AttorneyAdventureTranslator/releases/download/v0.1.8.1/AttorneyAdventureTranslator-v0.1.8.1.exe) 和 [简中译文包 zh-CN.json](https://github.com/fuzhu0102/AttorneyAdventureTranslator/releases/download/v0.1.8.1/zh-CN.json)。从旧版升级时，把新版 EXE 放在原来的文件夹，保留 `config.json` 和 `translation-memory`。
2. 打开新版汉化器，在「工作台」选择游戏安装目录，译入语言选「简体中文」，点击「扫描游戏」。
3. 打开「译文库」→「导入译文库…」，选择下载的 `zh-CN.json` 并确认。请勿选「导入术语表」。
4. 退出游戏，点击「安装到游戏」，再从 Steam 启动。可以直接使用已导入的译文，剩余英文可以日后再补。

共享包收录 **14,718 条**简中译文，未经逐条人工校对。游戏版本不同，实际匹配数可能不同。共享包只填空缺，已有译文和锁定条目都会保留。重复导入时显示 0 条也可能是因为能匹配的条目都已有译文。自己用「导出译文库」生成的个人备份仍会在导入时更新匹配的未锁定译文。

## 当前局限

- **显示“翻译完成”后，游戏里仍可能出现英文。** 进度只统计扫描到的条目。游戏会在游玩时把人名、数字和不同句子片段拼在一起，同一页可能有的行已翻译，有的行仍是英文。下方的「漏译收集」能帮助找回一部分，无法保证全部捕获。
- **数字和单位正确，整句话也可能译错。** 例如，生涯统计中“为客户争取减少的刑期”曾被译成“几个月未接客户”。看到量刑、期限或操作耗时与实际情况不符时，请在「译文库」对照英文原文和上下文。人名、地名和案件编号有时会有意保留原文。
- **自动复核会漏掉错误，也可能只改措辞。** 升级并重新扫描不会自动修正已有译文。发现问题时，可在「译文库」选中相关条目重译，或双击修改后锁定。使用复核时，请先对照原文，再决定是否应用建议。
- **中文输入和搜索只在部分界面生效。** 遇到无法识别的罪名或搜索词，可改用目录中的英文原名。警方建议来自游戏本身，汉化器不会替你判断哪项指控成立。

## 自己翻译

想补译空缺或自行翻译时，再设置翻译服务。使用在线服务会把待译文本和相关上下文发送给服务商，可能产生费用或消耗订阅额度。

1. 把下载的 EXE 放进你可以写入的普通文件夹，双击打开。左下角可以切换简体中文和英语界面。
2. 在「工作台」选择游戏安装目录，把译入语言设为「简体中文」，点击「扫描游戏」。找不到游戏目录时，可以在 Steam 库里右键游戏，选择「管理 → 浏览本地文件」。
3. 到「服务与设置」选择翻译服务，按界面提示登录或填写该服务提供的密钥。使用「ChatGPT 订阅」时，在浏览器中完成授权，再回到汉化器选择模型。翻译会使用账号可用的订阅用量，可点「管理用量」查看。点击「测试连接」可以先试译一句。模型配置方案和提示词方案各有自己的「保存」按钮，需要分别保存；保存后相应状态显示绿色「·已保存」。鼠标停在带圈的问号上可以查看详细说明。
4. 回到工作台，点击「开始翻译」。进度栏会在有足够数据后显示预计完成时间。需要离开时，点击「暂停」，等程序确认后关闭。已完成的译文会保留，下次可以接着翻译。
5. 翻译完成后退出游戏，在汉化器里点击「安装到游戏」，再从 Steam 启动游戏。想恢复英文时，先退出游戏，再点击「恢复原版」。

## 游戏内输入与搜索（测试版）

起诉罪名输入提供可搜索的罪名目录；警方建议保持原样，供你参考。输入时可使用中英文名称，系统会提示可能的拼写错误或歧义，提交前请核对所选罪名。认罪协商中的罪名输入也提供对应辅助；请以游戏显示的实际结果为准。

证据、联系人、法律术语和法律依据搜索支持匹配已有显示译文与英文原文。搜索依赖已保存的译文和受支持的游戏界面版本，未翻译文本仍需使用原文搜索。庭审修辞输入支持部分简体和繁体中文关键词识别，并保留游戏原有字数规则；IRAC 每栏仍需至少 40 个字符。自由输入、案件编号、姓名、快捷键和游戏数据不会被自动改写。

## 本地 AI 对抗模式

汉化范围包括本地 AI 对抗模式中的界面和庭审文本。不同环节仍可能出现尚未识别的英文，可通过漏译收集检查。

## 复核和游戏更新

- 「开始复核」可以让语言模型检查已有译文。默认只针对有具体影响的问题提出修改，意思准确的译文会保留。打开「查看复核建议」，可以对照原文、现译和建议译文，挑选要应用的修改。
- 在「译文库」里双击条目可手动修改。锁定满意的译文可以保护它。想重做几个条目时，选中它们，再点「重译选中条目」。
- 工作台的「重译全部未锁定条目」会重新处理未锁定的已有译文和未翻译条目，提交前会显示数量和费用提示。
- 选择 OpenAI API 或支持 Batch 的 Custom 兼容服务，使用快速或上下文翻译时，可点「Batch 异步翻译」提交未翻译条目。费用取决于服务商，处理可能需要 24 小时；暂停不会取消服务端任务。重新打开应用并扫描游戏后，可点「查收 Batch 任务」继续查询和收取结果。「Batch 重译全部」会处理全部未锁定条目。存在任务时，即时翻译和重译会暂时停用，以免重复收费。任务无法查收时可选择「忘记本地任务」；这不会取消云端任务，且会丢失查收关联，重新提交可能重复付费。
- Steam 更新游戏后，重新扫描并点击「开始翻译」。能匹配的旧译文会保留。翻译完后重新安装汉化即可。

运行日志可在工作台点击「运行日志」查看、刷新和复制，也可打开程序目录下的 `logs` 文件夹。日志用于诊断，不记录密钥、游戏原文或译文。

## 漏译收集（测试版）

「漏译收集」默认关闭。开启后保存设置并重新安装或导出补丁，游戏运行时会在本机记录未匹配文本；关闭后也需重新安装或导出补丁才生效。跨控件句子可记录为带占位符的原文模板，不记录槽位中的实际内容。其他记录仍可能包含人名和剧情，发送到翻译服务前请检查。记录存于 `%APPDATA%\attorney-adventure\AttorneyAdventureTranslator`。日志上限为 8 MiB，达到上限后停止写入，不会自动删除或覆盖；关闭游戏、读取并确认记录后，可自行将日志移出归档，再继续收集。点击「读取并分析记录」会用当前规则重新分析已保留的记录，可按分类搜索、查看出现次数与样本、忽略或恢复记录。疑似模板需人工检查后才能加入；加入后还需另行确认才能翻译。已有译文和锁定条目不会被自动覆盖。

## 设置和译文存在哪里

设置文件 `config.json` 和 `translation-memory` 文件夹就在 EXE 旁边。后者包含译文、复核建议和用于恢复游戏的原版备份。「服务与设置」里的「打开数据文件夹」可以直接打开这个位置。

模型配置方案与提示词方案相互独立：模型方案保存服务、模型及调用设置；提示词方案把翻译提示词、复核提示词和术语表作为一组。可以分别新建和切换，在同一次会话中切换回来继续编辑草稿。红色「·未保存」表示对应改动还没有写入文件；分别点击模型方案和提示词方案旁的「保存」，才能跨会话保留各自的修改。运行翻译或复核时使用当前选中的模型和当前提示词内容。需要跨会话使用密钥时，请勾选「在这台 Windows 电脑上记住密钥」。

在「术语表」旁点「导入术语表」，选择 UTF-8 编码的 CSV、TSV 或 TXT 文件。表格第一列填原文，第二列填译法。文本文件每行写一组，如 `Checking account = 支票账户`。如果新旧译法冲突，原表会保持不变。导入后请检查内容，再点提示词方案旁的「保存」。

使用内置提示词时，格式规范的术语表只会发送本批原文匹配的词条。自定义提示词如需使用术语表，请保留 `{glossary}`，该位置会插入完整术语表。

升级后，旧版本模型方案中的自定义翻译提示词、复核提示词和术语表会自动载入提示词方案，供检查和继续编辑；需要跨会话保留时，请点击提示词方案旁的「保存」。 未修改过的内置提示词方案会自动更新为新版精简默认提示词；自定义内容保留。

上下文翻译和复核会参考相邻条目，也可能参考同一界面的固定标签、已确认的罪名译法和数字含义。前后各取条数可分别设置，范围为 0 至 30。参考内容仅用于帮助理解，不会作为本轮待翻译或复核的条目。

升级时把新版 EXE 放在原处即可。首次打开便携版时，如果同目录还没有数据，程序会尝试接续上一版保存在 Windows 用户目录里的设置和译文。在另一台电脑上使用时，可以一并复制设置文件和译文库文件夹，并在需要时重新登录或填写密钥。

## 许可证

汉化器以 [GNU 通用公共许可证第 3 版](LICENSE) 开源。游戏和游戏素材归其权利人所有。

## English quick start

[Download for Windows](https://github.com/fuzhu0102/AttorneyAdventureTranslator/releases/latest). To play in Simplified Chinese, download the EXE and [zh-CN.json](https://github.com/fuzhu0102/AttorneyAdventureTranslator/releases/download/v0.1.8.1/zh-CN.json). In v0.1.8.1 or later, choose Simplified Chinese, scan the game, open **Translation memory → Import memory…** and select the JSON file. Close the game and install the patch. No translation account is required for these steps.

The shared pack contains 14,718 machine-translated entries. It fills matching empty entries only. Personal backups can still replace matching unlocked translations. Game versions may differ and the pack has not been fully proofread. To translate missing entries, choose a service. Online services receive the text and its context and may charge you or use your subscription quota.

### Current limitations

- Completion covers scanned entries only. The game assembles some lines during play, so English fragments can remain beside translated text. Missed-text collection can recover some of them. Names and case numbers may intentionally stay in English.
- A translation can get the unit right and the meaning wrong. For example, a career statistic about months taken off clients’ sentences was once read as months without clients. Check the original wording for sentencing, deadlines and time costs.
- Automated review can miss errors or suggest cosmetic edits. Rescanning keeps matching translations. Check suggestions before applying them, or retranslate selected entries and lock any manual corrections.
- Translated input and search work only in supported fields. Try the original English name if a match fails. Police recommendations come from the game and do not guarantee that a charge is supported.

### Setup and upgrades

To upgrade, put the new EXE next to your existing settings and translation library, scan again, translate new entries, then close the game and reinstall the patch.

This Windows app localizes the Steam game **Attorney Adventure**. Run the EXE from a folder you can write to, select the game's installation folder and target language, and scan the game. Choose and test a translation service in Settings. Model profiles and prompt profiles have separate Save buttons. Prompt profiles group the translation prompt, review prompt, and glossary; include `{glossary}` in a custom prompt to send the glossary. Then start translating in Workspace. Hover over a circled question mark for help.

Use Review to collect suggestions and choose which changes to apply. Close the game before installing the patch or restoring the original. Your `config.json` and `translation-memory` folder are next to the EXE. Keep both when moving your copy. The app is licensed under [GNU GPL version 3](LICENSE).

In Workspace, **Retranslate all unlocked** processes all unlocked entries after a count and cost confirmation. OpenAI API and compatible Custom services that support Batch can process untranslated entries asynchronously in quick or context-aware mode. Pricing depends on the provider, and processing may take 24 hours. Pausing does not cancel the provider job; reopen the app, scan the game, and select **Check Batch job** to continue checking it.

Missed-text collection is off by default. Records stay under `%APPDATA%\attorney-adventure\AttorneyAdventureTranslator` and may contain names and story details; review them before sending to a provider. The log stops recording at 8 MiB without deleting or overwriting records. Close the game, read and confirm the records, then move the log yourself to archive it and resume collection. Reinstall or export the patch after changing the setting.

## In-game input and search (beta)

The charge entry offers a searchable charge catalog; police recommendations remain unchanged for reference. You can enter English or translated names and review possible spelling corrections or ambiguous matches before submission. Charge entry in plea negotiations provides similar assistance; check the result displayed by the game.

Evidence, contacts, legal terms and legal authorities can be searched using original text or available displayed translations. This depends on saved translations and supported game interface versions; use the original wording where no translation is available. Courtroom rhetoric recognizes some simplified and traditional Chinese keywords while retaining the game’s original word-count rules; IRAC still requires at least 40 characters per section. Free text, case numbers, names, shortcuts and game data are not automatically rewritten. Reading missed-text records reanalyzes retained observations using the current rules.

For inline text, unambiguous fixed interface labels may be provided as translation context. Dynamic values and personal data are not included as slot content.

Use **Run log** in Workspace to view, refresh or copy safe diagnostics, or open the `logs` folder next to the app. Logs do not record API keys, game source text or translations.
