# Attorney Adventure 汉化器 v0.1.7

这是专门给 Steam 版 **Attorney Adventure** 做的 Windows 汉化器。游戏安装目录也可能叫 **Alien Attorney Adventure**。它可以翻译菜单、剧情和庭审文本，保存你改过的译文，在游戏更新后接着翻译新内容。

v0.1.7 扩展了生涯模式和本地 AI 对抗模式的翻译覆盖，包括案件与庭审、量刑、日程、证物、财务日结和报告等界面，并改进提示词及动态内容的显示。不同环节仍可能出现尚未识别的英文。

从旧版升级时，请使用原来的程序文件夹和配置，扫描游戏并补译新增条目；退出游戏后重新安装汉化。已有译文和自定义提示词会保留。

## 第一次使用

1. 把 `AttorneyAdventureTranslator.exe` 放进你可以写入的普通文件夹，双击打开。左下角可以切换简体中文和英语界面。
2. 在「工作台」选择游戏安装目录，把译入语言设为「简体中文」，点击「扫描游戏」。找不到游戏目录时，可以在 Steam 库里右键游戏，选择「管理 → 浏览本地文件」。
3. 到「服务与设置」选择翻译服务，按界面提示登录或填写该服务提供的密钥。使用「ChatGPT 订阅」时，在浏览器中完成授权，再回到汉化器选择模型。翻译会使用账号可用的订阅用量，可点「管理用量」查看。点击「测试连接」可以先试译一句。模型配置方案和提示词方案各有自己的「保存」按钮，需要分别保存；保存后相应状态显示绿色「·已保存」。鼠标停在带圈的问号上可以查看详细说明。
4. 回到工作台，点击「开始翻译」。进度栏会在有足够数据后显示预计完成时间。需要离开时，点击「暂停」，等程序确认后关闭。已完成的译文会保留，下次可以接着翻译。
5. 翻译完成后退出游戏，在汉化器里点击「安装到游戏」，再从 Steam 启动游戏。想恢复英文时，先退出游戏，再点击「恢复原版」。

## 游戏内输入与搜索（测试版）

起诉罪名输入提供可搜索的罪名目录；警方建议保持原样，供你参考。输入时可使用中英文名称，系统会提示可能的拼写错误或歧义，提交前请核对所选罪名。认罪协商中的罪名输入也提供对应辅助；请以游戏显示的实际结果为准。

证据、联系人、法律术语和法律依据搜索支持匹配已有显示译文与英文原文。搜索依赖已保存的译文和受支持的游戏界面版本，未翻译文本仍需使用原文搜索。庭审修辞输入支持部分简体和繁体中文关键词识别，并保留游戏原有字数规则；IRAC 每栏仍需至少 40 个字符。自由输入、案件编号、姓名、快捷键和游戏数据不会被自动改写。

## 本地 AI 对抗模式

本版补充了本地 AI 对抗模式中的界面和庭审文本。请在升级后重新扫描并补译新增条目；不同环节仍可能出现尚未识别的英文，可通过漏译收集检查。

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

自定义翻译或复核提示词时，在需要插入术语表的位置保留 `{glossary}`；提示词不含这个占位符时，术语表不会自动附加到该请求。

升级后，旧版本模型方案中的自定义翻译提示词、复核提示词和术语表会自动载入提示词方案，供检查和继续编辑；需要跨会话保留时，请点击提示词方案旁的「保存」。 未修改过的内置提示词方案会自动更新为新版精简默认提示词；自定义内容保留。

上下文翻译和复核会参考同一原文序列的前后条目；没有相邻条目时，也可能提供已确认关联的参考内容。前后各取条数可分别设置，范围为 0 至 30；参考内容仅用于帮助理解，不作为待翻译或复核条目。

升级时把新版 EXE 放在原处即可。首次打开便携版时，如果同目录还没有数据，程序会尝试接续上一版保存在 Windows 用户目录里的设置和译文。在另一台电脑上使用时，可以一并复制设置文件和译文库文件夹，并在需要时重新登录或填写密钥。

本版补充扫描了动态状态和教程提示。升级后重新扫描游戏，点击「开始翻译」补译新增条目；完成后退出游戏，再点击「安装到游戏」。已有可匹配的译文会继续使用。

## 许可证

汉化器以 [GNU 通用公共许可证第 3 版](LICENSE) 开源。游戏和游戏素材归其权利人所有。

## English quick start

This Windows app localizes the Steam game **Attorney Adventure**. Run the EXE from a folder you can write to, select the game's installation folder and target language, and scan the game. Choose and test a translation service in Settings. Model profiles and prompt profiles have separate Save buttons. Prompt profiles group the translation prompt, review prompt, and glossary; include `{glossary}` in a custom prompt to send the glossary. Then start translating in Workspace. Hover over a circled question mark for help.

Use Review to collect suggestions and choose which changes to apply. Close the game before installing the patch or restoring the original. Your `config.json` and `translation-memory` folder are next to the EXE. Keep both when moving your copy. The app is licensed under [GNU GPL version 3](LICENSE).

In Workspace, **Retranslate all unlocked** processes all unlocked entries after a count and cost confirmation. OpenAI API and compatible Custom services that support Batch can process untranslated entries asynchronously in quick or context-aware mode. Pricing depends on the provider, and processing may take 24 hours. Pausing does not cancel the provider job; reopen the app, scan the game, and select **Check Batch job** to continue checking it.

Missed-text collection is off by default. Records stay under `%APPDATA%\attorney-adventure\AttorneyAdventureTranslator` and may contain names and story details; review them before sending to a provider. The log stops recording at 8 MiB without deleting or overwriting records. Close the game, read and confirm the records, then move the log yourself to archive it and resume collection. Reinstall or export the patch after changing the setting.

## In-game input and search (beta)

The charge entry offers a searchable charge catalog; police recommendations remain unchanged for reference. You can enter English or translated names and review possible spelling corrections or ambiguous matches before submission. Charge entry in plea negotiations provides similar assistance; check the result displayed by the game.

Evidence, contacts, legal terms and legal authorities can be searched using original text or available displayed translations. This depends on saved translations and supported game interface versions; use the original wording where no translation is available. Courtroom rhetoric recognizes some simplified and traditional Chinese keywords while retaining the game’s original word-count rules; IRAC still requires at least 40 characters per section. Free text, case numbers, names, shortcuts and game data are not automatically rewritten. Reading missed-text records reanalyzes retained observations using the current rules.

内嵌文本中的固定界面标签在可确定且无歧义时会作为上下文提供给翻译服务；动态值和个人信息不会作为槽位内容提供。

For inline text, unambiguous fixed interface labels may be provided as translation context. Dynamic values and personal data are not included as slot content.

Use **Run log** in Workspace to view, refresh or copy safe diagnostics, or open the `logs` folder next to the app. Logs do not record API keys, game source text or translations.
