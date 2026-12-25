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
        for name in ("backend", "engine", "game", "chatgpt_plan"):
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


if __name__ == "__main__":
    unittest.main()
