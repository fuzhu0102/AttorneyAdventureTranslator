import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import engine


def entry(key="line-1", source="The witness saw Exhibit {0}.", **metadata):
    return {"id": key, "source": source, "context": "Court testimony", "key": "testimony.line", **metadata}


def completion(rows, finish="stop"):
    content = json.dumps({"translations": [{"id": key, "translation": text} for key, text in rows]})
    return {"choices": [{"finish_reason": finish, "message": {"content": f"```json\n{content}\n```"}}]}


def review_completion(rows, finish="stop"):
    content = json.dumps({"reviews": rows})
    return {"choices": [{"finish_reason": finish, "message": {"content": content}}]}


class ReviewTests(unittest.TestCase):
    config = {"provider": "Ollama", "model": "local", "llm_params": {"max_output_tokens": 900}}

    def test_reviews_current_source_pair_and_only_returns_actionable_changes(self):
        data = [entry(source="  The exhibit {0} was not admitted.\n", translation="证物 {0} 已被采纳。"),
                entry("line-2", "Read the transcript.", translation="请阅读庭审记录。")]
        rows = [{"id": "line-1", "status": "revise", "translation": "证物 {0} 未获采纳。", "reason": "Restored the negation."},
                {"id": "line-2", "status": "keep", "translation": "", "reason": ""}]
        config = dict(self.config, prompt="TRANSLATION PROMPT ONLY", ui_language="en")
        with patch.object(engine, "_request_json", return_value=review_completion(rows)) as request:
            result = engine.review(data, "zh-CN", config, Event())
        self.assertEqual(result, {
            "line-1": {"translation": "  证物 {0} 未获采纳。\n", "reason": "Restored the negation."},
            "line-2": {"translation": "", "reason": ""},
        })
        payload = request.call_args.args[-1]
        self.assertEqual(payload["max_tokens"], 900)
        self.assertIn('"reviews"', payload["messages"][0]["content"])
        self.assertIn("English", payload["messages"][0]["content"])
        prompt = payload["messages"][1]["content"]
        self.assertIn("Review", prompt)
        self.assertNotIn("TRANSLATION PROMPT ONLY", prompt)
        for item in data:
            self.assertIn(json.dumps(item['source'], ensure_ascii=False), prompt)
            self.assertIn(json.dumps(item['translation'], ensure_ascii=False), prompt)
        self.assertIn('"{0}"', prompt)

    def test_review_custom_prompt_still_carries_neighbor_references(self):
        data = [entry(source="Objection.", translation="反对。")]
        config = dict(self.config, review_prompt="My separate review instructions. {text}", batch_context=[{
            "id": "line-1",
            "before": [{"source": "First witness", "context": "Court"}, {"source": "Second witness", "context": "Court"}],
            "after": [{"source": "Read the exhibit", "context": "Court"}],
        }])
        rows = [{"id": "line-1", "status": "keep", "translation": "", "reason": ""}]
        with patch.object(engine, "_request_json", return_value=review_completion(rows)) as request:
            engine.review(data, "zh-CN", config, Event())
        user_prompt = request.call_args.args[-1]["messages"][1]["content"]
        self.assertIn("references 只供理解，不是复核目标", user_prompt)
        context, instructions = user_prompt.split("\n\nMy separate review instructions. ")
        refs = json.loads(context.split("\n", 1)[1])
        self.assertEqual(refs["entries"][0]["before"], [1, 2])
        self.assertEqual(refs["entries"][0]["after"], [3])
        self.assertEqual([row["source"] for row in refs["references"]], ["First witness", "Second witness", "Read the exhibit"])
        self.assertEqual(len(json.loads(instructions)), 1)

    def test_review_rejects_invalid_coverage_schema_placeholders_and_truncation(self):
        data = [entry(translation="证人看到证物 {0}。"), entry("line-2", "Read.", translation="阅读。")]
        one = {"id": "line-1", "status": "revise", "translation": "证人看见证物 {0}。", "reason": "更贴近原文。"}
        two = {"id": "line-2", "status": "keep", "translation": "", "reason": ""}
        responses = [
            review_completion([one]), review_completion([two, one]), review_completion([one, one]),
            review_completion([one, dict(two, reason="Should be empty")]),
            review_completion([dict(one, translation="缺变量"), two]),
            review_completion([dict(one, translation=data[0]["translation"]), two]),
            review_completion([one, two], "length"),
        ]
        for response in responses:
            with (self.subTest(response=response), patch.object(engine, "_request_json", return_value=response),
                  self.assertRaises(engine.TranslationError)):
                engine.review(data, "zh-CN", self.config, Event())

    def test_reviews_only_nonempty_current_translations_and_honors_cancellation(self):
        cancel = Event()
        with patch.object(engine, "_request_json") as request:
            with self.assertRaisesRegex(engine.TranslationError, "现有译文"):
                engine.review([entry()], "zh-CN", self.config, cancel)
            cancel.set()
            with self.assertRaises(engine.CancelledError):
                engine.review([entry(translation="证物 {0}")], "zh-CN", self.config, cancel)
            request.assert_not_called()

    def test_legacy_review_default_uses_keep_policy_without_overriding_custom_prompt(self):
        legacy = engine.LEGACY_DEFAULT_REVIEW_PROMPT
        data = [entry(translation="证人看到证物 {0}。")]
        prompt = engine._llm_text(data, dict(self.config, review_prompt=legacy), "zh-CN", "suggestions")
        self.assertIn("keep", prompt.lower())
        english = engine._llm_text(data, dict(self.config, review_prompt=legacy, ui_language="en"), "zh-CN", "suggestions")
        self.assertIn("keep", english.lower())
        custom = legacy + "\n自定义复核要求"
        prompt = engine._llm_text(data, dict(self.config, review_prompt=custom), "zh-CN", "suggestions")
        self.assertIn("自定义复核要求", prompt)
        self.assertNotIn(engine.DEFAULT_REVIEW_PROMPT.splitlines()[0], prompt)

    def test_all_legacy_review_prompts_upgrade_before_compact_computation(self):
        import messages
        import prompt_legacy_v015
        import prompt_legacy_v017
        import prompt_legacy_v018b1
        import prompt_legacy_v018b3
        import prompt_legacy_v018b7
        import prompt_legacy_v018b20
        data = [entry(source="The witness saw Exhibit {0}.", translation="证人看到证物 {0}。")]
        legacy_pairs = [
            (engine.LEGACY_DEFAULT_REVIEW_PROMPT, "zh-CN"),
            (messages.LEGACY_DEFAULT_REVIEW_PROMPT_EN, "en"),
            (engine.V016_REVIEW_PROMPT, "zh-CN"),
            (messages.V016_REVIEW_PROMPT_EN, "en"),
            (prompt_legacy_v017.DEFAULT_REVIEW_PROMPT, "zh-CN"),
            (prompt_legacy_v017.DEFAULT_REVIEW_PROMPT_EN, "en"),
            (prompt_legacy_v018b1.DEFAULT_REVIEW_PROMPT, "zh-CN"),
            (prompt_legacy_v018b1.DEFAULT_REVIEW_PROMPT_EN, "en"),
            (prompt_legacy_v018b3.DEFAULT_REVIEW_PROMPT, "zh-CN"),
            (prompt_legacy_v018b3.DEFAULT_REVIEW_PROMPT_EN, "en"),
            (prompt_legacy_v018b7.DEFAULT_REVIEW_PROMPT, "zh-CN"),
            (prompt_legacy_v018b7.DEFAULT_REVIEW_PROMPT_EN, "en"),
            (prompt_legacy_v018b20.DEFAULT_REVIEW_PROMPT, "zh-CN"),
            (prompt_legacy_v018b20.DEFAULT_REVIEW_PROMPT_EN, "en"),
            (prompt_legacy_v015.DEFAULT_REVIEW_PROMPT, "zh-CN"),
            (prompt_legacy_v015.DEFAULT_REVIEW_PROMPT_EN, "en"),
        ]
        for legacy, language in legacy_pairs:
            with self.subTest(language=language, legacy=legacy[:30]):
                expected = engine._llm_text(data, dict(self.config, ui_language=language), "zh-CN", "suggestions")
                actual = engine._llm_text(data, dict(self.config, review_prompt=legacy, ui_language=language),
                                          "zh-CN", "suggestions")
                self.assertEqual(actual, expected)


class AdapterTests(unittest.TestCase):
    def test_partial_translation_matches_ids_and_rejects_bad_placeholders(self):
        data = [entry("first"), entry("second", "The witness saw it.")]
        config = {"provider": "Ollama", "model": "test", "accept_partial_results": True}
        response = completion([("second", "证人看见了。"), ("first", "证人看到了证物。")])
        with patch.object(engine, "_llm_request", return_value=response):
            result = engine.translate(data, "zh-CN", config, Event())
        self.assertEqual(result.accepted, {"second": "证人看见了。"})
        self.assertIn('"{0}": 1', result.rejected["first"])
        retry = engine._llm_text(data[:1], config | {"retry_feedback": result.rejected}, "zh-CN", "quick")
        self.assertIn('"retry_feedback"', retry)
        self.assertNotIn(data[1]["source"], retry)

    def test_partial_place_placeholder_feedback_lists_place_markers(self):
        data = [entry(placeholders=["{0}"], source="State of Blorshington v. {0}.")]
        config = {"provider": "Ollama", "model": "test", "accept_partial_results": True}
        response = completion([("line-1", "[LOCX99]州诉{0}。")])
        with patch.object(engine, "_llm_request", return_value=response):
            result = engine.translate(data, "zh-CN", config, Event())
        reason = result.rejected["line-1"]
        self.assertIn("地名占位符", reason)
        self.assertNotIn("占位符及出现次数应为 {}", reason)
        self.assertIn("LOC1", reason)

    def test_retry_feedback_instruction_follows_ui_language(self):
        data = [entry()]
        config = {"prompt": "{text}", "retry_feedback": {"line-1": "错误"}}
        chinese = engine._llm_text(data, config, "zh-CN", "quick")
        english = engine._llm_text(data, dict(config, ui_language="en"), "zh-CN", "quick")
        self.assertIn("本次仅处理待处理列表中的条目。", chinese)
        self.assertIn("Process only the entries in the pending list.", english)
        self.assertNotIn("本次仅处理待处理列表中的条目。", english)

    def test_partial_cutoff_salvages_complete_rows_and_rejects_duplicate_ids(self):
        data = [entry(key, "Order.") for key in ("a", "b", "c")]
        config = {"provider": "Ollama", "model": "test", "accept_partial_results": True}
        content = '{"translations":[{"id":"a","translation":"裁定"},{"id":"a","translation":"命令"},' \
                  '{"id":"b","translation":"命令"},{"id":"c","translation":"命'
        response = {"choices": [{"finish_reason": "length", "message": {"content": content}}]}
        with patch.object(engine, "_llm_request", return_value=response):
            result = engine.translate(data, "zh-CN", config, Event())
        self.assertEqual(result.accepted, {"b": "命令"})
        self.assertIn("重复", result.rejected["a"])
        self.assertIn("未返回", result.rejected["c"])

    def test_partial_hybrid_keeps_the_original_draft_for_retry(self):
        data = [entry()]
        config = {"provider": "DeepL Pro", "api_key": "fake", "mode": "hybrid",
                  "secondary": {"provider": "Ollama", "model": "test"}, "accept_partial_results": True}
        first = completion([("line-1", "证人。")])
        second = completion([("line-1", "证人看见了证物 {0}。")])
        with (patch.object(engine, "_traditional_translate", return_value={"line-1": "初稿 {0}"}) as traditional,
              patch.object(engine, "_llm_request", side_effect=[first, second]) as request):
            partial = engine.translate(data, "zh-CN", config, Event())
            result = engine.translate(data, "zh-CN", config | {
                "retry_drafts": partial.drafts, "retry_feedback": partial.rejected,
            }, Event())
        traditional.assert_called_once()
        self.assertIn('初稿 {0}', request.call_args.args[-1])
        self.assertIn('"retry_feedback"', request.call_args.args[-1])
        self.assertEqual(result.accepted, {"line-1": "证人看见了证物 {0}。"})

    def test_hybrid_secondary_receives_ui_language(self):
        seen = {}

        def polish(provider, entries, target, config, cancel, mode):
            seen.update(config)
            return {"line-1": "证人看见了证物 {0}。"}

        config = {"provider": "DeepL Pro", "api_key": "fake", "mode": "hybrid",
                  "ui_language": "en",
                  "secondary": {"provider": "Ollama", "model": "test"}}
        with patch.object(engine, "_traditional_translate", return_value={"line-1": "初稿 {0}"}), \
                patch.object(engine, "_llm_translate", side_effect=polish):
            result = engine.translate([entry()], "zh-CN", config, Event())
        self.assertEqual(seen.get("ui_language"), "en")
        self.assertEqual(result, {"line-1": "证人看见了证物 {0}。"})

    def test_deepl_masks_and_restores_xml_with_whitespace(self):
        data = [entry(source="  A < B, {0} and {0}.\n"), entry("line-2", "\t")]
        for provider, hostname in (("DeepL Free", "api-free.deepl.com"), ("DeepL Pro", "api.deepl.com")):
            with self.subTest(provider=provider), patch.object(engine, "_request_json") as request:
                request.return_value = {"translations": [{"text": '<x id="1" /> 和 <x id="0"/>，A &lt; B。'}]}
                result = engine.translate(data, "zh-TW", {"provider": provider, "api_key": "fake"}, Event())
                self.assertEqual(result, {"line-1": "  {0} 和 {0}，A < B。\n", "line-2": "\t"})
                _, url, headers, _, _, payload = request.call_args.args
                self.assertEqual(url, f"https://{hostname}/v2/translate")
                self.assertEqual(headers, {"Authorization": "DeepL-Auth-Key fake"})
                self.assertEqual(payload["target_lang"], "ZH-HANT")
                self.assertEqual(payload["tag_handling"], "xml")
                self.assertIn('A &lt; B, <x id="0"/> and <x id="1"/>', payload["text"][0])

    def test_microsoft_uses_region_and_protected_html(self):
        with patch.object(engine, "_request_json") as request:
            request.return_value = [{"translations": [{"text": '<span class="notranslate">ATPH0</span> 证据'}]}]
            config = {"provider": "Microsoft", "api_key": "fake", "region": "eastasia", "source_language": "auto"}
            result = engine.translate([entry(source="Exhibit {0}")], "zh-CN", config, Event())
            self.assertEqual(result, {"line-1": "{0} 证据"})
            _, url, headers, _, _, payload = request.call_args.args
            self.assertEqual(parse_qs(urlsplit(url).query), {"api-version": ["3.0"], "to": ["zh-Hans"], "textType": ["html"]})
            self.assertEqual(headers["Ocp-Apim-Subscription-Region"], "eastasia")
            self.assertEqual(headers["Ocp-Apim-Subscription-Key"], "fake")
            self.assertIn('<span class="notranslate"', payload[0]["Text"])

    def test_google_uses_key_header_and_batches_by_provider_limit(self):
        def response(provider, url, headers, config, cancel, payload):
            self.assertEqual(provider, "Google")
            self.assertNotIn("fake", url)
            self.assertEqual(headers, {"X-Goog-Api-Key": "fake"})
            self.assertEqual(payload["format"], "text")
            self.assertEqual(payload["target"], "zh-CN")
            return {"data": {"translations": [{"translatedText": "证人"} for _ in payload["q"]]}}

        data = [entry(str(i), "Witness") for i in range(131)]
        with patch.object(engine, "_request_json", side_effect=response) as request:
            result = engine.translate(data, "zh-Hans", {"provider": "Google", "api_key": "fake"}, Event())
        self.assertEqual(list(result), [item["id"] for item in data])
        self.assertEqual([len(call.args[-1]["q"]) for call in request.call_args_list], [128, 3])

    def test_all_llm_adapters_and_modes(self):
        expectations = [
            ("OpenAI", "https://api.openai.com/v1", "gpt-5-mini", ""),
            ("DeepSeek", "https://api.deepseek.com", "deepseek-flash", ""),
            ("Ollama", "http://127.0.0.1:11434/v1", "local-model", ""),
            ("Custom", "https://example.test/api/openai/v1", "custom-model", "https://example.test/api/openai/v1/"),
        ]
        for provider, root, model, custom in expectations:
            with self.subTest(provider=provider), patch.object(engine, "_request_json") as request:
                request.return_value = completion([("line-1", "证人看到证物 {0}。")])
                config = {"provider": provider, "model": model, "api_key": "fake", "base_url": custom,
                          "mode": "context", "glossary": "Exhibit=证物", "temperature": 0.3}
                self.assertEqual(engine.translate([entry()], "zh-CN", config, Event()), {"line-1": "证人看到证物 {0}。"})
                _, url, headers, _, _, payload = request.call_args.args
                self.assertEqual(url, root + "/chat/completions")
                self.assertEqual(headers, {"Authorization": "Bearer fake"})
                self.assertEqual(payload["model"], model)
                content = payload["messages"][1]["content"]
                self.assertIn("Court testimony", content)
                self.assertIn("Exhibit=证物", content)
                if provider == "OpenAI":
                    self.assertNotIn("temperature", payload)
                else:
                    self.assertEqual(payload["temperature"], 0.3)

    def test_review_prefers_saved_translation_and_hybrid_uses_fresh_draft(self):
        data = [entry(source="A witness.", previous="历史译文", translation="保存的译文")]
        llm = {"provider": "Ollama", "model": "local", "mode": "review", "prompt": "将 {text} 从 {source_language} 译成 {target_language}"}
        final = completion([("line-1", "一名证人。")])
        with patch.object(engine, "_request_json", return_value=final) as request:
            self.assertEqual(engine.translate(data, "zh-CN", llm, Event()), {"line-1": "一名证人。"})
            self.assertIn("保存的译文", request.call_args.args[-1]["messages"][1]["content"])
        config = {"provider": "DeepL Pro", "api_key": "fake", "mode": "hybrid", "secondary": llm}
        with patch.object(engine, "_request_json", side_effect=[{"translations": [{"text": "新初译"}]}, final]) as request:
            self.assertEqual(engine.translate(data, "zh-CN", config, Event()), {"line-1": "一名证人。"})
            self.assertIn("新初译", request.call_args.args[-1]["messages"][1]["content"])
            self.assertNotIn("保存的译文", request.call_args.args[-1]["messages"][1]["content"])

    def test_hybrid_passes_fresh_draft_and_original_previous_to_polisher(self):
        previous = "原文微调前的旧译文"
        data = [entry(source="A witness.", previous=previous)]
        secondary = {"provider": "Ollama", "model": "local", "mode": "hybrid",
                     "prompt": "润色初译稿 {text}"}
        config = {"provider": "DeepL Pro", "api_key": "fake", "mode": "hybrid", "secondary": secondary}
        final = completion([("line-1", "一名证人。")])
        with patch.object(engine, "_request_json", side_effect=[{"translations": [{"text": "机器新初译"}]}, final]) as request:
            self.assertEqual(engine.translate(data, "zh-CN", config, Event()), {"line-1": "一名证人。"})
        prompt = request.call_args.args[-1]["messages"][1]["content"]
        rows = json.loads(prompt.split("\n\n润色初译稿 ", 1)[1])
        self.assertEqual(rows[0]["draft"], "机器新初译")
        self.assertEqual(rows[0]["previous"], previous)
        self.assertIn("draft", prompt)

    def test_model_parameter_mapping_for_all_language_model_services(self):
        params = {"temperature": 0.25, "top_p": 0.9, "max_output_tokens": 500}
        cases = [
            ("OpenAI", "gpt-5.4", params | {"thinking": "off"},
             {"temperature": 0.25, "top_p": 0.9, "max_completion_tokens": 500, "reasoning_effort": "none"}),
            ("DeepSeek", "deepseek-v4-pro", {"thinking": "on", "reasoning_effort": "max", "max_output_tokens": 800},
             {"thinking": {"type": "enabled"}, "reasoning_effort": "max", "max_tokens": 800}),
            ("Ollama", "local", params | {"reasoning_effort": "low"},
             {"temperature": 0.25, "top_p": 0.9, "max_tokens": 500, "reasoning_effort": "low"}),
            ("Custom", "qwen4", {"reasoning_format": "qwen4", "reasoning_effort": "xhigh"},
             {"chat_template_kwargs": {"reasoning_effort": "xhigh"}}),
        ]
        for provider, model, settings, expected in cases:
            config = {"provider": provider, "model": model, "api_key": "fake",
                      "base_url": "http://127.0.0.1:8080/v1" if provider == "Custom" else "",
                      "llm_params": settings}
            with self.subTest(provider=provider), patch.object(engine, "_request_json") as request:
                request.return_value = completion([("line-1", "证物 {0}。")])
                engine.translate([entry()], "zh-CN", config, Event())
                payload = request.call_args.args[-1]
                self.assertEqual(dict((name, value) for name, value in payload.items()
                                      if name not in {"model", "stream", "messages"}), expected)

    def test_extra_parameters_and_service_defaults(self):
        default = engine.model_request_options("DeepSeek", "deepseek-flash", {"llm_params": {}})
        self.assertEqual(default, {})
        fields = engine.parse_request_fields('{"temperature":0.7,"chat_template_kwargs":{"preserve_thinking":false}}')
        options = engine.model_request_options("Custom", "qwen4", {
            "llm_params": {"temperature": 0.3, "reasoning_format": "qwen4", "thinking": "off"},
            "llm_extra": fields,
        })
        self.assertEqual(options, {"temperature": 0.7, "chat_template_kwargs": {
            "reasoning_effort": "off", "preserve_thinking": False,
        }})
        for invalid in ('[]', '{"stream":true}', '{"n":2}', '{"x":1,"x":2}', '{"x":NaN}'):
            with self.subTest(invalid=invalid), self.assertRaises(engine.TranslationError):
                engine.parse_request_fields(invalid)

    def test_context_windows_are_rendered_once_and_only_as_reference(self):
        neighbor = {"source": "Review the exhibits before court.", "context": "Court"}
        data = [entry(), entry("line-2", "Look at this.")]
        windows = [{"id": "line-1", "before": [], "after": [neighbor]},
                   {"id": "line-2", "before": [neighbor], "after": []}]
        config = {"batch_context": windows, "prompt": "TRANSLATE: {text}"}
        prompt = engine._llm_text(data, config, "zh-CN", "context")
        self.assertEqual(prompt.count(neighbor["source"]), 1)
        self.assertIn('"after":[1]', prompt)
        self.assertIn('"before":[1]', prompt)
        self.assertNotIn(neighbor["source"], prompt.split("TRANSLATE:", 1)[1])
        self.assertNotIn(neighbor["source"], engine._llm_text(data, config, "zh-CN", "quick"))

    def test_rejects_incomplete_reordered_duplicate_and_added_fields(self):
        data = [entry(), entry("line-2", "Read it again.")]
        responses = [
            completion([("line-1", "证人 {0}。")]),
            completion([("line-2", "再读一遍。"), ("line-1", "证人 {0}。")]),
            completion([("line-1", "证人 {0}。"), ("line-1", "再读一遍。")]),
            completion([("line-1", "证人。"), ("line-2", "再读一遍。")]),
            completion([("line-1", "证人 {0} {2}。"), ("line-2", "再读一遍。")]),
            completion([("line-1", "证人 {0}。"), ("line-2", "再读一遍。")], "length"),
        ]
        for response in responses:
            with patch.object(engine, "_request_json", return_value=response), self.assertRaises(engine.TranslationError):
                engine.translate(data, "zh-CN", {"provider": "Ollama", "model": "local"}, Event())

    def test_connection_and_model_list(self):
        responses = [completion([("connection-test", "证人已准备就绪。")]),
                     {"data": [{"id": "model:tag"}, {"id": "model:tag"}, {"id": "second"}]}]
        config = {"provider": "Ollama", "base_url": "http://localhost:11434", "model": "model:tag"}
        with patch.object(engine, "_request_json", side_effect=responses) as request:
            self.assertIn("证人已准备就绪。", engine.test_connection(config))
            self.assertEqual(engine.list_models(config), ["model:tag", "second"])
            self.assertEqual(request.call_args.args[1], "http://localhost:11434/v1/models")

    def test_connection_and_model_list_forward_cancel(self):
        config = {"provider": "Ollama", "base_url": "http://localhost:11434", "model": "model:tag", "accept_partial_results": True}
        cancel = Event()
        responses = [completion([("connection-test", "证人已准备就绪。")]),
                     {"data": [{"id": "model:tag"}]}]
        with patch.object(engine, "_request_json", side_effect=responses) as request:
            self.assertIn("证人已准备就绪。", engine.test_connection(config, cancel))
            self.assertEqual(engine.list_models(config, cancel), ["model:tag"])
            self.assertTrue(all(call.args[4] is cancel for call in request.call_args_list))
        cancelled = Event()
        cancelled.set()
        with patch.object(engine, "_request_json", side_effect=AssertionError("must not request")) as request:
            with self.assertRaises(engine.CancelledError):
                engine.test_connection(config, cancelled)
            with self.assertRaises(engine.CancelledError):
                engine.list_models(config, cancelled)
            request.assert_not_called()
        with patch.object(engine, "subscription_models", return_value=[]) as subscription:
            self.assertEqual(engine.list_models({"provider": engine.chatgpt_plan.PROVIDER}, cancel), [])
            subscription.assert_called_once_with({"provider": engine.chatgpt_plan.PROVIDER}, cancel)

    def test_context_translation_passes_previous_reference(self):
        previous = "旧译文：证人看到证物 {0}。"
        data = [entry(previous=previous)]
        config = {"provider": "Ollama", "model": "local", "mode": "context", "prompt": "TRANSLATE {text}"}
        final = completion([("line-1", "证人看到证物 {0}。")])
        with patch.object(engine, "_request_json", return_value=final) as request:
            result = engine.translate(data, "zh-CN", config, Event())
        self.assertEqual(result, {"line-1": "证人看到证物 {0}。"})
        payload = request.call_args.args[-1]
        self.assertIn("previous", payload["messages"][0]["content"])
        prompt = payload["messages"][1]["content"]
        self.assertIn(previous, prompt)
        rows = json.loads(prompt.split("\n\nTRANSLATE ", 1)[1])
        self.assertEqual(rows[0]["previous"], previous)
        self.assertIn("previous", engine._llm_text(
            [entry(previous=previous, translation="保存的译文")], {"prompt": "{text}"}, "zh-CN", "context"))
        self.assertIn("previous", engine._llm_text(data, {"prompt": "{text}"}, "zh-CN", "hybrid"))
        self.assertNotIn("previous", engine._llm_text(data, {"prompt": "{text}"}, "zh-CN", "quick"))


class HttpTests(unittest.TestCase):
    def setUp(self):
        import backend
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(backend, 'DATA', Path(temp.name)))
        self.requests = []
        self.release = Event()
        self.started = Event()
        self.responses = []

        test = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_POST(self):
                data = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                test.requests.append((self.path, self.headers.get("Authorization"), json.loads(data)))
                test.started.set()
                response = test.responses.pop(0)
                if response is None:
                    test.release.wait(2)
                    return
                status, headers, body = response
                body = json.dumps(body).encode()
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.thread.start()
        self.config = {"provider": "Custom", "model": "local", "api_key": "fake-secret-456",
                       "base_url": f"http://127.0.0.1:{self.server.server_port}/v1", "retries": 0, "timeout": 2}

    def tearDown(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_retries_real_local_request(self):
        self.responses = [(429, {"Retry-After": "0"}, {"error": "limit"}),
                          (200, {}, completion([("line-1", "证人看到证物 {0}。")]))]
        result = engine.translate([entry()], "zh-CN", dict(self.config, retries=1), Event())
        self.assertEqual(result, {"line-1": "证人看到证物 {0}。"})
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.requests[0][1], "Bearer fake-secret-456")

    def test_rejects_redirect_without_leaking_key_or_body(self):
        self.responses = [(307, {"Location": self.config["base_url"] + "/capture?key=fake-secret-456"},
                           {"error": "fake-secret-456"})]
        with self.assertRaisesRegex(engine.TranslationError, "307") as raised:
            engine.translate([entry()], "zh-CN", self.config, Event())
        self.assertNotIn("fake-secret-456", str(raised.exception))
        self.assertEqual([path for path, _, _ in self.requests], ["/v1/chat/completions"])

    def test_error_response_body_is_never_displayed(self):
        self.responses = [(401, {}, {"error": "Returned fake-secret-456 in a raw error"})]
        with self.assertRaisesRegex(engine.TranslationError, "401") as raised:
            engine.translate([entry()], "zh-CN", self.config, Event())
        self.assertNotIn("fake-secret-456", str(raised.exception))

    def test_cancel_waiting_for_in_flight_http_response(self):
        self.responses = [None]
        cancel = Event()

        def set_cancel():
            self.started.wait(1)
            cancel.set()

        Thread(target=set_cancel, daemon=True).start()
        start = time.monotonic()
        with self.assertRaises(engine.CancelledError):
            engine.translate([entry()], "zh-CN", self.config, cancel)
        self.assertTrue(self.started.is_set())
        self.assertLess(time.monotonic() - start, 1.0)

    def test_timeout_when_server_stalls(self):
        self.responses = [None]
        with self.assertRaisesRegex(engine.TranslationError, "超时"):
            engine.translate([entry()], "zh-CN", dict(self.config, timeout=0.15), Event())


if __name__ == "__main__":
    unittest.main()
