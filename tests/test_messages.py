import ast
from pathlib import Path
import re
import sys
import unittest


SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
import engine
import messages


class MessagesTests(unittest.TestCase):
    def test_app_errors_translate_in_english_and_stay_chinese_by_default(self):
        for name in ("backend", "engine", "game", "chatgpt_plan",
                     "batch_api", "batch_jobs", "prompt_profiles", "translation_checks"):
            tree = ast.parse((SRC / f"{name}.py").read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Raise) or not isinstance(node.exc, ast.Call) or not node.exc.args:
                    continue
                argument = node.exc.args[0]
                if not isinstance(argument, ast.Constant) or not isinstance(argument.value, str):
                    continue
                original = argument.value
                if not re.search(r"[\u4e00-\u9fff]", original):
                    continue
                with self.subTest(module=name, line=node.lineno):
                    self.assertNotEqual(messages.localize(original, "en"), original)
                    self.assertEqual(messages.localize(original), original)

    def test_nested_backend_and_provider_messages(self):
        reason = "DeepL Free 请求失败。HTTP 429。请求频率过高或用量超出额度。"
        english = "DeepL Free request failed. HTTP 429. The request rate or usage quota was exceeded."
        self.assertEqual(messages.localize("已保存 2 条，失败 1 条。" + reason, "en"),
                         "Saved: 2 · Failed: 1. " + english)
        self.assertEqual(messages.localize("部分未完成，已保存 2/3 条。" + reason, "en"),
                         "Translation incomplete. Saved 2/3 entries. " + english)
        self.assertEqual(messages.localize("翻译完成，已保存 3/3 条。", "en"),
                         "Translation complete. Saved 3/3 entries.")
        self.assertEqual(messages.localize("已暂停，已保存 0/3 条。", "en"),
                         "Translation paused. Saved 0/3 entries.")

    def test_dynamic_messages_keep_data_verbatim(self):
        for original, english in (
            ("连接成功。示例译文：证人已就绪。", "Connection successful. Sample translation: 证人已就绪。"),
            ("第 4 项缺少有效的条目 ID。", "Entry 4 does not have a valid ID."),
            ("超时秒数必须在 0.1 至 600 之间。", "Timeout in seconds must be between 0.1 and 600."),
            ("译文格式无效（温度）。", "The translation is incorrectly formatted (温度)."),
            ("无法扫描游戏包（app.asar）：无法可靠解析游戏脚本（路径/main.js）。",
             "Could not scan the game package (app.asar). The game script could not be parsed reliably (路径/main.js)."),
            ("无法生成翻译游戏包：Permission denied", "Could not build the translated game package. Permission denied"),
            ("服务返回 HTTP 307 重定向。请填写目标服务的实际 API 地址。",
             "The service returned an HTTP 307 redirect. Enter the final API address."),
            ("游戏包缺少运行时采集所需的文件：electron-main.js、preload.js。",
             "The game package is missing files required for runtime capture: electron-main.js、preload.js."),
        ):
            with self.subTest(original=original):
                self.assertEqual(messages.localize(original, "en-US"), english)
                self.assertEqual(messages.localize(original, "zh-CN"), original)

    def test_default_prompts_use_same_documented_tokens(self):
        tokens = r"\{[a-z_]+\}"
        self.assertEqual(re.findall(tokens, messages.DEFAULT_PROMPT_EN), re.findall(tokens, engine.DEFAULT_PROMPT))
        self.assertEqual(re.findall(tokens, messages.DEFAULT_REVIEW_PROMPT_EN), re.findall(tokens, engine.DEFAULT_REVIEW_PROMPT))
        self.assertEqual(re.findall(tokens, messages.DEFAULT_REVIEW_PROMPT_EN), re.findall(tokens, engine.DEFAULT_PROMPT))

    def test_review_progress_and_error_localization(self):
        self.assertEqual(messages.localize("复核部分未完成，已复核 4/6 条。Ollama 未完成本批次复核。", "en"),
                         "Review incomplete. Reviewed 4/6 entries. Ollama did not finish reviewing the batch.")
        self.assertEqual(messages.localize("已暂停，已复核 2/5 条。Ollama 未完成本批次复核。", "en"),
                         "Review paused. Reviewed 2/5 entries. Ollama did not finish reviewing the batch.")
        self.assertEqual(messages.localize("已复核 4 条，失败 2 条。第 2 项的复核 ID 与原文不一致。", "en"),
                         "Reviewed: 4 · Failed: 2. The review ID for entry 2 does not match the source.")

    def test_top_p_and_extra_english_messages(self):
        self.assertEqual(messages.localize("Top P必须为数字。", "en"), "Top P must be a number.")
        self.assertEqual(messages.localize("Top P必须在 0 至 1 之间。", "en"),
                         "Top P must be between 0 and 1.")
        self.assertEqual(messages.localize("无法打开译文库：database is locked", "en"),
                         "Could not open the translation memory: database is locked")

    def test_ui_english_translations_are_duplicate_free_and_cover_ui_keys(self):
        tree = ast.parse((SRC / "ui_language.py").read_text(encoding="utf-8"))
        english_keys = []
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "ENGLISH" for target in node.targets
            ):
                self.assertIsInstance(node.value, ast.Dict)
                for key in node.value.keys:
                    self.assertIsInstance(key, ast.Constant)
                    self.assertIsInstance(key.value, str)
                    english_keys.append(key.value)
                break
        else:
            self.fail("ENGLISH dictionary was not found")
        self.assertEqual(len(english_keys), len(set(english_keys)), "ENGLISH contains duplicate keys")
        english = set(english_keys)
        ui_tree = ast.parse((SRC / "ui.py").read_text(encoding="utf-8"))
        literal_keys = {
            node.args[0].value
            for node in ast.walk(ui_tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
            and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)
        }
        self.assertTrue(literal_keys)
        self.assertEqual(literal_keys - english, set())
        import ui_language
        self.assertEqual(ui_language.ENGLISH["关闭"], "Close")
        self.assertEqual(ui_language.ENGLISH["已忽略"], "Ignored")
        self.assertIn("保存设置", english)

    def test_new_batch_engine_check_and_profile_messages_translate(self):
        cases = {
            "设置必须是字典。": "Settings must be a dictionary.",
            "批处理仅支持 OpenAI 或兼容的自定义服务。": "Batch processing supports only OpenAI or compatible custom services.",
            "批处理文件或服务响应过大。": "The Batch file or service response is too large.",
            "批处理请求失败：HTTP 502。": "Batch request failed: HTTP 502.",
            "批处理请求连接失败或超时。": "The Batch request could not connect or timed out.",
            "批处理请求失败，请检查服务设置。": "The Batch request failed. Check the service settings.",
            "批处理请求超时；创建任务的结果可能未知，请先查询服务。": "The Batch request timed out; the job creation result may be unknown, so check the service first.",
            "批处理服务返回的 JSON 格式无效。": "The Batch service returned an invalid JSON response.",
            "批处理文件或任务 ID 无效。": "The Batch file or job ID is invalid.",
            "批处理输入文件无效或超过 200 MB。": "The Batch input file is invalid or exceeds 200 MB.",
            "批处理文件上传响应无效。": "The Batch file upload response is invalid.",
            "批处理创建响应无效，任务可能已创建，请先查询服务。": "The Batch creation response is invalid. The job may have been created, so check the service first.",
            '第 1 项的译文地名及次数与原文不一致；缺少 ["Calder"]，多出 []。':
                'Entry 1: the place names and their counts in the translation do not match the source; missing ["Calder"], extra [].',
            '第 1 项的现有译文地名及次数与原文不一致；缺少 []，多出 ["Calder"]；请返回完整修订译文。':
                'Entry 1: the place names and their counts in the current translation do not match the source; missing [], extra ["Calder"]. Return the complete corrected translation.',
            '第 1 项的现有译文地名及次数与原文不一致；缺少 []，多出 ["Calder"]。':
                'Entry 1: the place names and their counts in the current translation do not match the source; missing [], extra ["Calder"].',
            '第 1 项的译文缺少街道门牌号 ["4116"]；请保留完整门牌数字。':
                'Entry 1: the translation is missing street number(s) ["4116"]; keep the full house numbers.',
            '第 1 项的现有译文缺少街道门牌号 ["4116"]；请保留完整门牌数字。':
                'Entry 1: the current translation is missing street number(s) ["4116"]; keep the full house numbers.',
            "第 1 项包含无效的地名占位符。": "Entry 1 contains an invalid place-name placeholder.",
            '地名占位符应原样保留且次数一致：["LOC1"]。':
                'Keep the place-name placeholders unchanged and at the same count: ["LOC1"].',
            '第 1 项包含无效的地名占位符。 地名占位符应原样保留且次数一致：["LOC1"]。':
                'Entry 1 contains an invalid place-name placeholder. Keep the place-name placeholders unchanged and at the same count: ["LOC1"].',
            "第 1 项：仅保留地名，仍须翻译法院等机构通名，禁止整条退回英文。":
                "Entry 1: Only the place name was preserved; translate institutional generic terms such as Court, and do not revert the whole entry to English.",
            "第 2 项：原文驳回异议，译文却表明异议成立。":
                "Entry 2: The source overruled the objection, but the translation says it was sustained.",
            "原文支持异议，译文却表明异议被驳回。":
                "The source sustained the objection, but the translation says it was overruled.",
            "译文中同一条较长条件被连续重复，原文没有重复行。":
                "The translation repeats the same long condition consecutively, but the source has no repeated line.",
            "{0} 已包含时间介词；请去掉紧邻占位符前的“在”，避免时间表达重复。":
                "{0} already includes a time preposition; remove the “在” immediately before the placeholder to avoid a duplicate time expression.",
            "第 1 项：{0} 是案件或罪名引用，不是日期；请调整译文。":
                "Entry 1: {0} is a case or charge reference, not a date. Adjust the translation.",
            "{0} 是名称或等级，不是数目。把它当作文本代入，去掉不成立的数量单位。":
                "{0} is a name or level, not a count. Treat it as text and remove the invalid quantity unit.",
            "第 1 项：{0} 是可为空的完整句子，不能放在需要具体日期的位置。":
                "Entry 1: {0} is an optional complete sentence and cannot be placed where a specific date is required.",
            "{0} 是证明须达到的标准。请修正它与各项要件之间的修饰关系。":
                "{0} is the standard of proof that must be met. Fix how it modifies each element.",
        }
        for original, english in cases.items():
            with self.subTest(original=original):
                self.assertEqual(messages.localize(original, "en"), english)
                self.assertEqual(messages.localize(original), original)


if __name__ == "__main__":
    unittest.main()
