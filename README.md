# Attorney Adventure 汉化器 v0.1.5

这是专门给 Steam 版 **Attorney Adventure** 做的 Windows 汉化器。游戏安装目录也可能叫 **Alien Attorney Adventure**。它可以翻译菜单、剧情和庭审文本，保存你改过的译文，在游戏更新后接着翻译新内容。

## 第一次使用

1. 把 `AttorneyAdventureTranslator.exe` 放进你可以写入的普通文件夹，双击打开。左下角可以切换简体中文和英语界面。
2. 在「工作台」选择游戏安装目录，把译入语言设为「简体中文」，点击「扫描游戏」。找不到游戏目录时，可以在 Steam 库里右键游戏，选择「管理 → 浏览本地文件」。
3. 到「服务与设置」选择翻译服务，按界面提示登录或填写该服务提供的密钥。使用「ChatGPT 订阅」时，在浏览器中完成授权，再回到汉化器选择模型。翻译会使用账号可用的订阅用量，可点「管理用量」查看。点击「测试连接」可以先试译一句。最后点配置方案旁的「保存」，方案下方会显示绿色「·已保存」。鼠标停在带圈的问号上可以查看详细说明。
4. 回到工作台，点击「开始翻译」。进度栏会在有足够数据后显示预计完成时间。需要离开时，点击「暂停」，等程序确认后关闭。已完成的译文会保留，下次可以接着翻译。
5. 翻译完成后退出游戏，在汉化器里点击「安装到游戏」，再从 Steam 启动游戏。想恢复英文时，先退出游戏，再点击「恢复原版」。

## 复核和游戏更新

- 「开始复核」可以让语言模型检查已有译文。默认只针对有具体影响的问题提出修改，意思准确的译文会保留。打开「查看复核建议」，可以对照原文、现译和建议译文，挑选要应用的修改。
- 在「译文库」里双击条目可手动修改。锁定满意的译文可以保护它。想重做几个条目时，选中它们，再点「重译选中条目」。
- Steam 更新游戏后，重新扫描并点击「开始翻译」。能匹配的旧译文会保留。翻译完后重新安装汉化即可。

## 设置和译文存在哪里

设置文件 `config.json` 和 `translation-memory` 文件夹就在 EXE 旁边。后者包含译文、复核建议和用于恢复游戏的原版备份。「服务与设置」里的「打开数据文件夹」可以直接打开这个位置。

切换服务或方案时可以回来继续编辑。左上方配置方案下的红色「·未保存」表示该方案的改动只保留在本次会话。点顶排的「保存」会保存所有方案的修改。需要跨会话使用密钥时，请勾选「在这台 Windows 电脑上记住密钥」。

升级时把新版 EXE 放在原处即可。首次打开便携版时，如果同目录还没有数据，程序会尝试接续上一版保存在 Windows 用户目录里的设置和译文。在另一台电脑上使用时，可以一并复制设置文件和译文库文件夹，并在需要时重新登录或填写密钥。

## 许可证

汉化器以 [GNU 通用公共许可证第 3 版](LICENSE) 开源。游戏和游戏素材归其权利人所有。

## English quick start

This Windows app localizes the Steam game **Attorney Adventure**. Run the EXE from a folder you can write to, select the game's installation folder and target language, and scan the game. Choose and test a translation service in Settings. Click Save next to the profile selector to keep your changes, then start translating in Workspace. Hover over a circled question mark for help.

Use Review to collect suggestions and choose which changes to apply. Close the game before installing the patch or restoring the original. Your `config.json` and `translation-memory` folder are next to the EXE. Keep both when moving your copy. The app is licensed under [GNU GPL version 3](LICENSE).
