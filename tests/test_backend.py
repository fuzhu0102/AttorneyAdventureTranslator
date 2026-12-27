from contextlib import closing, contextmanager
from concurrent.futures import ThreadPoolExecutor
import errno
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Lock, Thread
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch


SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
spec = importlib.util.spec_from_file_location("integration_backend_under_test", SRC / "backend.py")
backend = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"game": ModuleType("game")}):
    spec.loader.exec_module(backend)


@contextmanager
def http_provider(respond, *, marker="待处理条目：", result_field="translations"):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            prompt = data["messages"][-1]["content"]
            rows = json.loads(prompt.split(marker, 1)[1])
            status, translations = respond(rows, self.headers.get("Authorization"))
            content = json.dumps({result_field: translations}, ensure_ascii=False)
            body = json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": content}}]}).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        yield {"provider": "Custom", "model": "test-model", "api_key": "integration-test-key",
               "base_url": f"http://127.0.0.1:{server.server_port}/v1", "retries": 0,
               "timeout": 2, "batch_size": 1, "concurrency": 1}
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


class BackendTests(unittest.TestCase):
    original = b"dummy original Electron bundle"

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)
        self.folder = self.workspace / "game"
        self.archive = self.folder / "resources" / "app.asar"
        self.archive.parent.mkdir(parents=True)
        self.archive.write_bytes(self.original)
        self.entries = [
            {"id": "a", "key": "ui.a", "source": "Evidence {0}", "context": "Court", "placeholders": ["{0}"]},
            {"id": "b", "key": "ui.b", "source": "Object", "context": "Court", "placeholders": []},
            {"id": "c", "key": "ui.c", "source": "Witness", "context": "Court", "placeholders": []},
        ]

        def scan(folder):
            path = Path(folder)
            if path.is_dir():
                path = path / "resources" / "app.asar"
            self.assertEqual(path.read_bytes(), self.original)
            return SimpleNamespace(path=path, fingerprint=backend._sha(path), version="test", entries=self.entries)

        def build(scan_result, translations, target, output, *, collect_runtime=False, locked_ids=()):
            self.built_locked = set(locked_ids)
            self.assertEqual(scan_result.path.read_bytes(), self.original)
            Path(output).write_text(json.dumps({"target": target, **translations}, ensure_ascii=False), encoding="utf-8")
            return len(translations)

        self.data = self.workspace / "private"
        self.enterContext(patch.object(backend, "DATA", self.data))
        self.enterContext(patch.object(backend, "game", SimpleNamespace(
            scan=scan, build=build, review_groups=lambda scan, entries: [entries] if entries else [],
        )))

    def project(self):
        return backend.Project(str(self.folder), "zh-CN")

    def test_build_install_reopen_reinstall_and_restore(self):
        project = self.project()
        project.edit("a", "证物 {0}", True)
        export = self.workspace / "localized.asar"
        self.assertEqual(project.build(export), 1)
        self.assertEqual(self.built_locked, {'a'})
        self.assertEqual(self.archive.read_bytes(), self.original)
        self.assertEqual(project.install(), 1)
        self.assertEqual(self.archive.read_bytes(), export.read_bytes())
        self.assertTrue(project.installed)
        self.assertEqual(project.scan.path.read_bytes(), self.original)

        reopened = self.project()
        self.assertTrue(reopened.by_id["a"]["locked"])
        self.assertTrue(reopened.installed)
        reopened.edit("b", "反对", False)
        self.assertEqual(reopened.install(), 2)
        self.assertIn("反对", self.archive.read_text(encoding="utf-8"))
        reopened.restore()
        self.assertEqual(self.archive.read_bytes(), self.original)
        self.assertFalse(self.project().installed)

    def test_interrupted_force_run_only_revisits_unfinished_entries(self):
        project = self.project()
        project.edit("a", "初译 {0}", False)
        project.edit("b", "反对", False)
        project.edit("c", "证人", True)
        cancel = Event()
        calls = []

        def translate(batch, target, config, stop):
            calls.extend(x["id"] for x in batch)
            return {x["id"]: "更新" + x["source"] for x in batch}

        config = {"batch_size": 1, "concurrency": 1}
        with patch.object(backend.engine, "translate", translate):
            project.translate(config, True, cancel, lambda done, *_: cancel.set() if done else None)
            resumed = self.project()
            self.assertEqual(resumed.unfinished_ids, {"b"})
            cancel.clear()
            resumed.translate(dict(config, only_ids=resumed.unfinished_ids), True, cancel, lambda *_: None)
        self.assertEqual(calls, ["a", "b"])
        self.assertFalse(self.project().unfinished_ids)

    def test_locked_translation_export_import_and_validation(self):
        project = self.project()
        project.edit("a", "手工证物 {0}", True)
        project.edit("b", "反对", False)
        path = self.workspace / "memory.json"
        project.export_memory(path)
        exported = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(exported["language"], "zh-CN")
        self.assertTrue(exported["entries"][0]["locked"])
        exported["entries"][0]["translation"] = "不应覆盖 {0}"
        exported["entries"][1].update(translation="异议", locked=True)
        path.write_text(json.dumps(exported, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(project.import_memory(path), 1)
        reopened = self.project()
        self.assertEqual(reopened.by_id["a"]["translation"], "手工证物 {0}")
        self.assertEqual(reopened.by_id["b"]["translation"], "异议")
        self.assertTrue(reopened.by_id["b"]["locked"])
        with self.assertRaisesRegex(ValueError, "占位符"):
            reopened.edit("a", "缺少变量", True)

    def test_duplicated_placeholders_use_source_occurrence_counts(self):
        self.entries[0]["source"] = "Evidence {0} contradicts statement {0}"
        project = self.project()
        project.edit("a", "证物 {0} 与证词 {0} 矛盾", False)
        with self.assertRaisesRegex(ValueError, "占位符"):
            project.edit("a", "证物 {0} 与证词矛盾", False)

    def test_failed_batch_resumes_through_real_offline_http(self):
        project = self.project()
        returned = {"a": "证物 {0}", "b": "反对", "c": "证人"}
        received = []
        statuses = []

        def respond(rows, authorization):
            self.assertEqual(authorization, "Bearer integration-test-key")
            key = rows[0]["id"]
            if key == "b" and key not in received:
                received.append(key)
                return 503, []
            received.append(key)
            return 200, [{"id": key, "translation": returned[key]}]

        def progress(done, total, message):
            statuses.append((done, total, message))

        with http_provider(respond) as config:
            first = project.translate(config, False, Event(), progress)
            self.assertIn("已保存 2/3", first)
            self.assertIn("503", first)
            reopened = self.project()
            self.assertEqual(reopened.by_id["a"]["translation"], "证物 {0}")
            self.assertEqual(reopened.by_id["b"]["translation"], "")
            second = reopened.translate(config, False, Event(), progress)
        self.assertIn("已保存 1/1", second)
        self.assertEqual(received, ["a", "b", "c", "b"])
        self.assertEqual(statuses[-1][:2], (1, 1))
        self.assertEqual({key: self.project().by_id[key]["translation"] for key in returned}, returned)

    def test_cancel_during_http_leaves_entries_pending(self):
        project = self.project()
        cancel = Event()
        received = []

        def respond(rows, authorization):
            received.extend(rows)
            cancel.set()
            return 200, [{"id": "a", "translation": "证物 {0}"}]

        with http_provider(respond) as config:
            result = project.translate(config, False, cancel, lambda *_: None)
        self.assertIn("已暂停", result)
        self.assertEqual([row["id"] for row in received], ["a"])
        self.assertTrue(all(not entry["translation"] for entry in self.project().entries))

    def test_parallel_dispatch_overlaps_requests_and_can_be_disabled(self):
        for parallel, expected in ((True, 2), (False, 1)):
            with self.subTest(parallel=parallel):
                active = peak = 0
                together = Event()
                lock = Lock()

                def respond(rows, authorization):
                    nonlocal active, peak
                    with lock:
                        active += 1
                        peak = max(active, peak)
                        if active == 2:
                            together.set()
                    if parallel:
                        together.wait(1.5)
                    with lock:
                        active -= 1
                    return 200, [{"id": row["id"], "translation": row["source"] + " 译文"} for row in rows]

                with http_provider(respond) as config:
                    result = self.project().translate(
                        dict(config, parallel=parallel, concurrency=2),
                        True, Event(), lambda *_: None,
                    )
                self.assertEqual(peak, expected)
                self.assertIn("已保存 3/3", result)
                self.assertFalse(self.project().unfinished_ids)

    def test_context_reads_full_scan_for_incremental_requests(self):
        project = self.project()
        project.edit("b", "反对", True)
        sibling = {"source": self.entries[1]["source"], "context": "Court"}

        def context(scanned, entries, depth):
            self.assertIs(scanned, project.scan)
            self.assertEqual(depth, 7)
            self.assertNotIn("b", [item["id"] for item in entries])
            return [{"id": item["id"], "before": [sibling], "after": []} for item in entries]

        def translate(batch, target, config, cancel):
            self.assertEqual(config["batch_context"], [
                {"id": entry["id"], "before": [sibling], "after": []} for entry in batch
            ])
            return {item["id"]: item["source"] + "已译" for item in batch}

        with patch.object(backend.game, "batch_context", context, create=True):
            with patch.object(backend.engine, "translate", translate):
                result = project.translate({"mode": "context", "context_depth": 7}, False, Event(), lambda *_: None)
        self.assertIn("已保存 2/2", result)
        self.assertEqual(self.project().by_id["b"]["translation"], "反对")

    def test_independent_review_selects_existing_unlocked_and_resumes_remaining(self):
        self.entries.append({"id": "d", "key": "ui.d", "source": "Order", "context": "Court", "placeholders": []})
        project = self.project()
        project.edit("a", "证据 {0}", False)
        project.edit("b", "反对", False)
        project.edit("c", "证人", True)
        cancel = Event()
        calls = []
        config = {"review_scope": "single", "review_context_depth": 12, "context_depth": 0}
        reference = {"source": "Witness", "context": "Court"}

        def context(scan, entries, depth):
            self.assertEqual(depth, 12)
            return [{"id": entries[0]["id"], "before": [reference], "after": []}]

        def review(batch, target, settings, stop):
            self.assertEqual(len(batch), 1)
            key = batch[0]["id"]
            self.assertIn(key, ("a", "b"))
            self.assertEqual(settings["batch_context"][0]["before"], [reference])
            calls.append(key)
            return {key: {"translation": "证物 {0}", "reason": "明确证物编号"}
                    if key == "a" else {"translation": "", "reason": ""}}

        with patch.object(backend.engine, "validate_review_config", create=True), \
                patch.object(backend.game, "batch_context", context, create=True), \
                patch.object(backend.engine, "review", review, create=True):
            summary = project.review(config, cancel, lambda done, *_: cancel.set() if done else None)
            self.assertIn("已暂停，已复核 1/2 条", summary)
            reopened = self.project()
            self.assertEqual(reopened.review_remaining, 1)
            self.assertEqual(reopened.review_suggestions()[0]["context_count"], 1)
            self.assertEqual(reopened.by_id["a"]["translation"], "证据 {0}")
            cancel.clear()
            summary = reopened.review(config, cancel, lambda *_: None)
            self.assertIn("复核完成，已复核 1/1 条", summary)
            self.assertEqual(reopened.apply_reviews(["a"]), 1)
        self.assertEqual(calls, ["a", "b"])
        saved = self.project()
        self.assertEqual(saved.by_id["a"]["translation"], "证物 {0}")
        self.assertEqual(saved.by_id["c"]["translation"], "证人")
        self.assertFalse(saved.by_id["d"]["translation"])
        self.assertEqual(saved.review_suggestions(), [])

    def test_segment_can_propose_multiple_changes_and_bulk_apply_is_atomic(self):
        project = self.project()
        project.edit("a", "证据 {0}", False)
        project.edit("b", "反对", False)

        def review(batch, target, config, cancel):
            self.assertEqual([row["id"] for row in batch], ["a", "b"])
            return {"a": {"translation": "证物 {0}", "reason": "证物编号"},
                    "b": {"translation": "异议", "reason": "庭审用语"}}

        with patch.object(backend.engine, "validate_review_config", create=True), \
                patch.object(backend.engine, "review", review, create=True):
            result = project.review({"review_scope": "segment", "review_context_depth": 0},
                                    Event(), lambda *_: None)
        self.assertIn("复核完成，已复核 2/2 条", result)
        rows = project.review_suggestions()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["group"], rows[1]["group"])

        # A different window may save a manual edit after this window opened.
        self.project().edit("b", "手工异议", True)
        self.assertTrue(project.review_suggestions()[1]["stale"])
        with self.assertRaisesRegex(ValueError, "译文已修改或锁定"):
            project.apply_reviews(["a", "b"])
        self.assertEqual(self.project().by_id["a"]["translation"], "证据 {0}")
        self.assertEqual(project.dismiss_reviews(["b"]), 1)
        self.assertEqual(project.apply_reviews(["a"]), 1)

    def test_segment_review_round_trips_through_offline_chat_service(self):
        project = self.project()
        project.edit("a", "证据 {0}", False)
        project.edit("b", "反对", False)
        followed = []

        def respond(rows, authorization):
            followed.append([row["id"] for row in rows])
            self.assertEqual([row["current"] for row in rows], ["证据 {0}", "反对"])
            return 200, [{"id": row["id"], "status": "revise", "translation": word, "reason": "庭审语境"}
                         for row, word in zip(rows, ("证物 {0}", "异议"), strict=True)]

        with http_provider(respond, marker="审核目标 ", result_field="reviews") as config:
            status = project.review(dict(config, review_prompt="审核目标 {text}", review_scope="segment",
                                         review_context_depth=0), Event(), lambda *_: None)
        self.assertEqual(followed, [["a", "b"]])
        self.assertIn("复核完成，已复核 2/2 条", status)
        reopened = self.project()
        self.assertEqual(reopened.by_id["a"]["translation"], "证据 {0}")
        self.assertEqual(reopened.apply_reviews(["a", "b"]), 2)
        self.assertEqual(self.project().by_id["a"]["translation"], "证物 {0}")

    def test_selected_retranslation_preserves_prior_pending_ids(self):
        project = self.project()
        cancel = Event()
        def translate(batch, target, config, stop):
            return {row["id"]: row["source"] + " 重译" for row in batch}

        with patch.object(backend.engine, "translate", translate):
            project.translate({"batch_size": 1}, True, cancel,
                              lambda done, *_: cancel.set() if done else None)
            reopened = self.project()
            self.assertEqual(reopened.unfinished_ids, {"b", "c"})
            cancel.clear()
            reopened.translate({"only_ids": ["a"]}, True, cancel, lambda *_: None)
        self.assertEqual(self.project().unfinished_ids, {"b", "c"})

    def test_partial_translation_saves_before_prioritized_targeted_retries(self):
        project = self.project()
        calls = []
        updates = []

        def context(scanned, entries, depth):
            return [{"id": entry["id"], "before": [],
                     "after": [{"source": "Case note " + entry["id"], "context": "Court"}]}
                    for entry in entries]

        def translate(batch, target, config, stop):
            ids = [row["id"] for row in batch]
            calls.append(ids)
            self.assertTrue(config["accept_partial_results"])
            self.assertEqual([window["id"] for window in config["batch_context"]], ids)
            if ids == ["a", "b"]:
                return SimpleNamespace(accepted={"a": "证物 {0}"}, rejected={"b": "格式不正确"},
                                       drafts={"b": "反对"})
            if ids == ["b"]:
                reopened = self.project()
                self.assertEqual(reopened.by_id["a"]["translation"], "证物 {0}")
                self.assertEqual(reopened.unfinished_ids, {"b", "c"})
                self.assertEqual(config["retry_drafts"], {"b": "反对"})
                if len(calls) == 2:
                    self.assertEqual(config["retry_feedback"], {"b": "格式不正确"})
                    return SimpleNamespace(accepted={}, rejected={"b": "缺少返回条目"})
                self.assertEqual(config["retry_feedback"], {"b": "缺少返回条目"})
                return SimpleNamespace(accepted={"b": "异议"}, rejected={})
            self.assertNotIn("retry_feedback", config)
            return SimpleNamespace(accepted={"c": "证人"}, rejected={})

        with (patch.object(backend.game, "batch_context", context, create=True),
              patch.object(backend.engine, "translate", translate)):
            result = project.translate({"mode": "context", "batch_size": 2}, False, Event(),
                                       lambda done, *_: updates.append(done))
        self.assertEqual(calls, [["a", "b"], ["b"], ["b"], ["c"]])
        self.assertEqual(updates, [0, 1, 1, 2, 3])
        self.assertIn("翻译完成，已保存 3/3", result)
        self.assertFalse(self.project().unfinished_ids)

    def test_cancel_after_partial_save_leaves_rejected_and_unsubmitted_rows_pending(self):
        project = self.project()
        cancel = Event()

        def translate(batch, target, config, stop):
            self.assertEqual([entry["id"] for entry in batch], ["a", "b"])
            return SimpleNamespace(accepted={"a": "证物 {0}"}, rejected={"b": "格式不正确"})

        with patch.object(backend.engine, "translate", translate):
            summary = project.translate({"batch_size": 2}, False, cancel,
                                        lambda done, *_: cancel.set() if done else None)
        reopened = self.project()
        self.assertIn("已暂停，已保存 1/3 条", summary)
        self.assertEqual(reopened.by_id["a"]["translation"], "证物 {0}")
        self.assertEqual(reopened.unfinished_ids, {"b", "c"})

    def test_offline_chat_retries_only_row_with_invalid_placeholders(self):
        project = self.project()
        calls = []

        def respond(rows, authorization):
            ids = [row["id"] for row in rows]
            calls.append(ids)
            if ids == ["a", "b"]:
                return 200, [{"id": "a", "translation": "证物"}, {"id": "b", "translation": "异议"}]
            if ids == ["a"]:
                self.assertIn("占位符", rows[0]["retry_feedback"])
                self.assertIn("{0}", rows[0]["retry_feedback"])
                self.assertEqual(self.project().by_id["b"]["translation"], "异议")
                return 200, [{"id": "a", "translation": "证物 {0}"}]
            return 200, [{"id": "c", "translation": "证人"}]

        with http_provider(respond) as config:
            summary = project.translate(dict(config, batch_size=2), False, Event(), lambda *_: None)
        self.assertEqual(calls, [["a", "b"], ["a"], ["c"]])
        self.assertIn("翻译完成，已保存 3/3 条", summary)
        self.assertFalse(self.project().unfinished_ids)

    def test_long_segment_review_is_sent_whole_then_retries_only_rejected_row(self):
        self.entries[:] = [
            {"id": str(index), "key": f"ui.{index}", "source": "Witness testimony " + "w" * 80 + str(index),
             "context": "Court", "placeholders": []}
            for index in range(101)
        ]
        project = self.project()
        project._commit([(entry["id"], "机器译文 " + entry["id"], False) for entry in self.entries])
        calls = []
        first_group = [entry["id"] for entry in self.entries]

        def review(batch, target, config, stop):
            ids = [entry["id"] for entry in batch]
            calls.append(ids)
            self.assertTrue(config["accept_partial_results"])
            if len(calls) == 1:
                self.assertEqual(ids, first_group)
                accepted = {key: {"translation": "", "reason": ""} for key in ids[:-1]}
                return SimpleNamespace(accepted=accepted, rejected={"100": "模型未返回复核结果"})
            self.assertEqual(ids, ["100"])
            self.assertEqual(self.project().review_remaining, 1)
            self.assertEqual(config["retry_feedback"], {"100": "模型未返回复核结果"})
            return SimpleNamespace(accepted={}, rejected={"100": "模型未返回复核结果"})

        with (patch.object(backend.engine, "validate_review_config"),
              patch.object(backend.engine, "review", review)):
            summary = project.review({"review_scope": "segment", "review_context_depth": 0},
                                     Event(), lambda *_: None)
        self.assertEqual(calls, [first_group, ["100"], ["100"]])
        self.assertIn("已复核 100/101 条。模型未返回复核结果", summary)
        self.assertEqual(self.project().review_remaining, 1)

    def test_subscription_quota_stops_dispatching_new_batches(self):
        project = self.project()
        called = []

        def translate(batch, target, config, stop):
            called.extend(row["id"] for row in batch)
            raise backend.engine.SubscriptionQuotaError("已达到 ChatGPT 订阅用量上限。")

        with patch.object(backend.engine, "translate", translate):
            summary = project.translate({"batch_size": 1}, True, Event(), lambda *_: None)
        self.assertEqual(called, ["a"])
        self.assertIn("已达到 ChatGPT 订阅用量上限", summary)
        self.assertEqual(self.project().unfinished_ids, {"a", "b", "c"})

    def test_opens_pre_upgrade_memory_and_pending_tables(self):
        backend.memory_dir().mkdir(parents=True)
        engine_fingerprint = backend._sha(self.archive)
        with closing(sqlite3.connect(backend.memory_dir() / "translations.db")) as db, db:
            db.execute("""CREATE TABLE memory (lang TEXT, id TEXT, source TEXT, hint TEXT,
                translation TEXT, locked INTEGER, PRIMARY KEY(lang,id))""")
            db.execute("""CREATE TABLE pending (lang TEXT, version TEXT, id TEXT,
                PRIMARY KEY(lang,version,id))""")
            db.execute("INSERT INTO memory VALUES (?,?,?,?,?,?)",
                       ("zh-CN", "a", "Evidence {0}", "ui.a", "旧译文 {0}", 1))
            db.execute("INSERT INTO pending VALUES (?,?,?)", ("zh-CN", engine_fingerprint, "b"))
        project = self.project()
        self.assertEqual(project.by_id["a"]["translation"], "旧译文 {0}")
        self.assertTrue(project.by_id["a"]["locked"])
        self.assertEqual(project.unfinished_ids, {"b"})
        self.assertEqual(project.review_suggestions(), [])

    def test_database_schema_lock_error_uses_localized_message(self):
        class LockedDatabase:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, *args):
                raise sqlite3.OperationalError("database is locked")

            def close(self):
                pass

        with patch.object(backend.sqlite3, "connect", return_value=LockedDatabase()):
            with self.assertRaisesRegex(ValueError, "^无法打开译文库：database is locked$"):
                self.project()

    def test_credentials_roundtrip_uses_actual_windows_protection(self):
        keep = "test-secret-for-dpapi-only"
        discard = "unsaved-key-for-test-only"
        backend.save_settings({"provider": "OpenAI", "remember": True, "api_key": keep,
                               "secondary": {"provider": "Custom", "remember": False, "api_key": discard}})
        settings_text = (self.data / "config.json").read_text(encoding="utf-8")
        self.assertNotIn(keep, settings_text)
        self.assertNotIn(discard, settings_text)
        self.assertIn("protected_key", settings_text)
        settings = backend.load_settings()
        self.assertEqual(settings["api_key"], keep)
        self.assertNotIn("api_key", settings["secondary"])

    def test_migrates_settings_wal_snapshot_and_installed_original_between_windows(self):
        legacy = self.workspace / "legacy"
        legacy.mkdir()
        key = "old-test-secret-for-windows-dpapi"
        settings = backend._credentials({"provider": "OpenAI", "remember": True, "api_key": key}, False)
        settings["profiles"] = {"older": {"api_key": "incorrectly stored test value"}}
        old_config = legacy / "settings.json"
        old_config.write_text(json.dumps(settings), encoding="utf-8")
        original = backend._sha(self.archive)
        code = backend.hashlib.sha256(backend.os.fsencode(str(self.folder.resolve()).casefold())).hexdigest()[:20]
        stored = legacy / "originals" / code / original / "resources" / "app.asar"
        stored.parent.mkdir(parents=True)
        stored.write_bytes(self.original)
        self.archive.write_bytes(b"installed translated archive")
        patched = backend._sha(self.archive)
        record = stored.parents[2] / "install.json"
        record.write_text(json.dumps({"original": original, "patched": [patched]}), encoding="utf-8")

        portable = self.data / "translation-memory"
        old_database = legacy / "translations.db"
        with closing(sqlite3.connect(old_database)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
            db.execute("PRAGMA wal_autocheckpoint=0")
            db.execute("""CREATE TABLE memory (lang TEXT, id TEXT, source TEXT, hint TEXT,
                translation TEXT, locked INTEGER, PRIMARY KEY(lang,id))""")
            db.execute("""CREATE TABLE pending (lang TEXT, version TEXT, id TEXT,
                PRIMARY KEY(lang,version,id))""")
            db.execute("""CREATE TABLE reviews (
                lang TEXT, version TEXT, id TEXT, baseline TEXT, status TEXT, proposed TEXT DEFAULT '',
                reason TEXT DEFAULT '', context_count INTEGER DEFAULT 0, PRIMARY KEY(lang,version,id))""")
            db.execute("INSERT INTO memory VALUES (?,?,?,?,?,?)",
                       ("zh-CN", "a", "Evidence {0}", "ui.a", "旧译文 {0}", 1))
            db.execute("INSERT INTO pending VALUES (?,?,?)", ("zh-CN", original, "b"))
            db.execute("INSERT INTO reviews (lang,version,id,baseline,status) VALUES (?,?,?,?,?)",
                       ("zh-CN", original, "a", "旧译文 {0}", "queued"))
            db.commit()
            main_bytes = old_database.read_bytes()
            wal = legacy / "translations.db-wal"
            self.assertGreater(wal.stat().st_size, 0)

            barrier = Barrier(2)

            def read_from_window():
                barrier.wait(timeout=5)
                return backend.load_settings()

            with (patch.object(backend, "_APPLICATION_ROOT", self.data),
                  patch.object(backend, "LEGACY_DATA", legacy),
                  ThreadPoolExecutor(max_workers=2) as pool):
                windows = [pool.submit(read_from_window) for _ in range(2)]
                for window in windows:
                    self.assertEqual(window.result(timeout=8)["api_key"], key)
                project = self.project()
                self.assertTrue(project.installed)
                self.assertEqual(project.scan.fingerprint, original)
                self.assertEqual(project.by_id["a"]["translation"], "旧译文 {0}")
                self.assertTrue(project.by_id["a"]["locked"])
                self.assertEqual(project.unfinished_ids, {"b"})
                self.assertEqual(project.review_remaining, 1)
                project.restore()
                self.assertEqual(self.archive.read_bytes(), self.original)
            self.assertEqual(old_database.read_bytes(), main_bytes)

        self.assertEqual(stored.read_bytes(), self.original)
        self.assertEqual(old_config.read_text(encoding="utf-8"), json.dumps(settings))
        new_config = (self.data / "config.json").read_text(encoding="utf-8")
        self.assertNotIn(key, new_config)
        self.assertNotIn("incorrectly stored test value", new_config)
        self.assertIn(settings["protected_key"], new_config)
        self.assertTrue((portable / ".legacy-migrated-v1").is_file())
        self.assertTrue((portable / "translations.db").is_file())

    def test_migration_can_resume_and_respects_existing_portable_data(self):
        legacy = self.workspace / "legacy"
        legacy.mkdir()
        old_config = legacy / "settings.json"
        old_config.write_text('{"selection":"old"}', encoding="utf-8")
        with closing(sqlite3.connect(legacy / "translations.db")) as db, db:
            db.execute("CREATE TABLE older (setting TEXT)")
        with patch.object(backend, "_snapshot_database", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(ValueError, "无法迁移"):
                backend._migrate_legacy(legacy)
        self.assertFalse((backend.memory_dir() / ".legacy-migrated-v1").exists())
        backend.save_settings({"selection": "portable"})
        database = backend.memory_dir() / "translations.db"
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("CREATE TABLE portable (setting TEXT)")
        backup = backend.memory_dir() / "originals" / ("a" * 20)
        backup.mkdir(parents=True)
        (backup / "install.json").write_text('{"selection":"portable"}', encoding="utf-8")
        old_backup = legacy / "originals" / backup.name
        old_backup.mkdir(parents=True)
        (old_backup / "install.json").write_text('{"selection":"old"}', encoding="utf-8")

        backend._migrate_legacy(legacy)
        self.assertEqual(backend.load_settings(), {"selection": "portable"})
        with closing(sqlite3.connect(database)) as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(), [("portable",)])
        self.assertEqual((backup / "install.json").read_text(encoding="utf-8"), '{"selection":"portable"}')
        database.unlink()
        backend._migrate_legacy(legacy)
        self.assertFalse(database.exists())

    def test_unwritable_portable_folder_reports_where_to_move_program(self):
        with patch.object(backend, "_write_json", side_effect=PermissionError):
            with self.assertRaisesRegex(OSError, "有写入权限的文件夹"):
                backend.save_settings({"selection": "test"})
        legacy = self.workspace / "legacy"
        legacy.mkdir()
        (legacy / "settings.json").write_text("{}", encoding="utf-8")
        with patch.object(Path, "mkdir", side_effect=PermissionError):
            with self.assertRaisesRegex(OSError, "有写入权限的文件夹"):
                backend._migrate_legacy(legacy)

    def test_write_json_retries_permission_errors(self):
        path = self.workspace / "data" / "value.json"
        original_replace = backend.os.replace
        attempts = []

        def flaky_replace(source, destination):
            attempts.append(1)
            if len(attempts) < 3:
                raise PermissionError("busy")
            original_replace(source, destination)

        with patch.object(backend.os, "replace", side_effect=flaky_replace), \
                patch.object(backend.time, "sleep") as sleep_mock:
            backend._write_json(path, {"ok": True})
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"ok": True})
        self.assertEqual(len(attempts), 3)
        self.assertEqual([call.args[0] for call in sleep_mock.call_args_list], [0.02, 0.04])

    def test_decrypt_failure_preserves_ciphertext_and_hides_internal_marker(self):
        backend.save_settings({"provider": "OpenAI", "remember": True, "api_key": "test-secret-preserve"})
        raw = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        protected = raw["protected_key"]
        with patch.object(backend, "_protect", side_effect=OSError("cannot decrypt")):
            loaded = backend.load_settings()
        self.assertEqual(loaded["api_key"], "")
        self.assertTrue(loaded["key_decrypt_failed"])
        self.assertEqual(loaded["protected_key"], protected)

        backend.save_settings(loaded)
        saved = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["protected_key"], protected)
        self.assertNotIn("key_decrypt_failed", saved)

        loaded["api_key"] = "replacement-secret"
        backend.save_settings(loaded)
        replaced = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        self.assertNotEqual(replaced["protected_key"], protected)
        self.assertNotIn("key_decrypt_failed", replaced)
        self.assertEqual(backend.load_settings()["api_key"], "replacement-secret")

        backend.save_settings({"provider": "OpenAI", "remember": False})
        cleared = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        self.assertNotIn("protected_key", cleared)

    def test_remembered_key_clears_when_empty_without_decrypt_failure(self):
        backend.save_settings({"provider": "OpenAI", "remember": True, "api_key": "test-secret-clear"})
        raw = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        self.assertIn("protected_key", raw)
        backend.save_settings({"provider": "OpenAI", "remember": True, "api_key": ""})
        cleared = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        self.assertNotIn("protected_key", cleared)
        self.assertEqual(backend.load_settings().get("api_key", ""), "")

    def test_protected_key_is_not_reused_across_providers(self):
        backend.save_settings({"provider": "OpenAI", "remember": True, "api_key": "test-secret-openai"})
        backend.save_settings({"provider": "DeepSeek", "remember": True, "api_key": "",
                               "key_decrypt_failed": True})
        switched = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(switched["provider"], "DeepSeek")
        self.assertNotIn("protected_key", switched)

    def test_protected_key_incoming_is_dropped_when_provider_changes(self):
        backend.save_settings({"provider": "OpenAI", "remember": True,
                               "api_key": "test-secret-provider-change"})
        protected = json.loads((self.data / "config.json").read_text(encoding="utf-8"))["protected_key"]
        with patch.object(backend, "_protect", side_effect=OSError("cannot decrypt")):
            loaded = backend.load_settings()
        self.assertTrue(loaded["key_decrypt_failed"])
        self.assertEqual(loaded["protected_key"], protected)
        self.assertEqual(loaded["provider"], "OpenAI")

        backend.save_settings(dict(loaded, provider="DeepSeek", remember=True))
        switched = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(switched["provider"], "DeepSeek")
        self.assertNotIn("protected_key", switched)

    def test_failed_decryption_with_same_provider_preserves_protected_key(self):
        backend.save_settings({"provider": "OpenAI", "remember": True, "api_key": "test-secret-preserve-fallback"})
        protected = json.loads((self.data / "config.json").read_text(encoding="utf-8"))["protected_key"]
        backend.save_settings({"provider": "OpenAI", "remember": True, "api_key": "",
                               "key_decrypt_failed": True})
        preserved = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(preserved["protected_key"], protected)

    def test_unreadable_key_follows_same_provider_between_active_and_cached_slots(self):
        original = {"provider": "OpenAI", "remember": True, "protected_key": "unreadable-openai",
                    "provider_options": {"DeepSeek": {"remember": True, "protected_key": "unreadable-deepseek"}}}
        backend.save_settings(original)
        swapped = backend.load_settings()
        self.assertTrue(swapped["key_decrypt_failed"])
        self.assertTrue(swapped["provider_options"]["DeepSeek"]["key_decrypt_failed"])
        cached = {key: val for key, val in swapped.items() if key not in {"provider", "provider_options"}}
        backend.save_settings({"provider": "DeepSeek", **swapped["provider_options"]["DeepSeek"],
                               "provider_options": {"OpenAI": cached}})
        new_raw = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(new_raw["protected_key"], "unreadable-deepseek")
        self.assertEqual(new_raw["provider_options"]["OpenAI"]["protected_key"], "unreadable-openai")
        self.assertNotIn("key_decrypt_failed", new_raw["provider_options"]["OpenAI"])

    def test_migrate_originals_preserves_non_permission_write_errors(self):
        old = self.workspace / "migration-originals" / "old"
        game_folder = old / ("a" * 20)
        version = game_folder / ("b" * 64)
        archive = version / "resources" / "app.asar"
        archive.parent.mkdir(parents=True)
        archive.write_bytes(b"original archive")
        new = self.workspace / "migration-originals" / "new"
        failure = OSError(errno.ENOSPC, "No space left on device")
        real_open = Path.open

        class FailingWriter:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def write(self, data):
                raise failure

        def fake_open(path, mode="r", *args, **kwargs):
            if mode == "wb":
                return FailingWriter()
            return real_open(path, mode, *args, **kwargs)

        with patch.object(backend.Path, "open", fake_open):
            with self.assertRaises(OSError) as raised:
                backend._migrate_originals(old, new)
        self.assertIs(raised.exception, failure)
        self.assertNotEqual(str(raised.exception), backend._WRITABLE_FOLDER)

    def test_invalid_protected_key_types_do_not_cause_type_error(self):
        self.data.mkdir(parents=True, exist_ok=True)
        for value in (123, "not-valid-base64-or-cipher"):
            with self.subTest(value=value):
                (self.data / "config.json").write_text(
                    json.dumps({"provider": "OpenAI", "remember": True, "protected_key": value}),
                    encoding="utf-8",
                )
                loaded = backend.load_settings()
                self.assertEqual(loaded["api_key"], "")
                self.assertTrue(loaded["key_decrypt_failed"])
                self.assertEqual(loaded["protected_key"], value)
                backend.save_settings(loaded)
                saved = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
                self.assertEqual(saved["protected_key"], value)
                self.assertNotIn("key_decrypt_failed", saved)

    def test_config_and_migrated_legacy_settings_accept_utf8_bom(self):
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / "config.json").write_bytes(
            b"\xef\xbb\xbf" + json.dumps({"selection": "bom"}, ensure_ascii=False).encode("utf-8")
        )
        self.assertEqual(backend.load_settings(), {"selection": "bom"})
        legacy = self.workspace / "legacy-bom"
        legacy.mkdir()
        (legacy / "settings.json").write_bytes(
            b"\xef\xbb\xbf" + json.dumps({"selection": "legacy"}, ensure_ascii=False).encode("utf-8")
        )
        (self.data / "config.json").unlink()
        backend._migrate_legacy(legacy)
        self.assertEqual(backend.load_settings(), {"selection": "legacy"})

    def test_corrupt_legacy_settings_are_skipped_without_blocking_migration(self):
        legacy = self.workspace / "legacy-corrupt"
        legacy.mkdir()
        (legacy / "settings.json").write_text("{broken json", encoding="utf-8")
        with closing(sqlite3.connect(legacy / "translations.db")) as db, db:
            db.execute("""CREATE TABLE memory (lang TEXT, id TEXT, source TEXT, hint TEXT,
                translation TEXT, locked INTEGER, PRIMARY KEY(lang,id))""")
            db.execute("INSERT INTO memory VALUES (?,?,?,?,?,?)",
                       ("zh-CN", "a", "Evidence", "ui.a", "证物", 0))
        backend._migrate_legacy(legacy)
        self.assertTrue((backend.memory_dir() / ".legacy-migrated-v1").is_file())
        self.assertFalse((self.data / "config.json").exists())
        self.assertTrue((backend.memory_dir() / "translations.db").is_file())
        self.assertEqual(backend.load_settings(), {})

    def test_legacy_read_permission_error_is_not_reported_as_portable_folder(self):
        legacy = self.workspace / "legacy-permission"
        legacy.mkdir()
        (legacy / "settings.json").write_text("{}", encoding="utf-8")
        with patch.object(Path, "read_text", side_effect=PermissionError("legacy read denied")):
            with self.assertRaises(ValueError) as raised:
                backend._migrate_legacy(legacy)
        self.assertIn("无法迁移", str(raised.exception))
        self.assertNotIn("有写入权限的文件夹", str(raised.exception))

    def test_migration_checks_junctions_before_overwriting_targets(self):
        legacy = self.workspace / "legacy-junction"
        legacy.mkdir()
        (legacy / "settings.json").write_text(json.dumps({"selection": "old"}), encoding="utf-8")
        target = self.data / "config.json"
        with patch.object(backend, "_is_junction", side_effect=lambda path: path == target):
            backend._migrate_legacy(legacy)
        self.assertFalse(target.exists())

    def test_pending_rows_for_locked_entries_are_cleared(self):
        project = self.project()
        project.edit("a", "锁定证书 {0}", True)
        fingerprint = project.scan.fingerprint
        with closing(sqlite3.connect(backend.memory_dir() / "translations.db")) as db, db:
            db.execute("INSERT INTO pending VALUES (?,?,?)", ("zh-CN", fingerprint, "a"))
        project.unfinished_ids.add("a")
        self.assertEqual(project._commit([("a", "新证书 {0}", False)]), 0)
        self.assertEqual(project.unfinished_ids, set())
        with closing(sqlite3.connect(backend.memory_dir() / "translations.db")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM pending").fetchone()[0], 0)

    def test_reopen_cleans_stale_and_locked_pending_entries(self):
        project = self.project()
        project.edit("a", "锁定证书 {0}", True)
        fingerprint = project.scan.fingerprint
        with closing(sqlite3.connect(backend.memory_dir() / "translations.db")) as db, db:
            db.executemany("INSERT INTO pending VALUES (?,?,?)", [
                ("zh-CN", fingerprint, "a"),
                ("zh-CN", fingerprint, "b"),
                ("zh-CN", fingerprint, "missing"),
            ])
        reopened = self.project()
        self.assertEqual(reopened.unfinished_ids, {"b"})
        with closing(sqlite3.connect(backend.memory_dir() / "translations.db")) as db:
            self.assertEqual({row[0] for row in db.execute("SELECT id FROM pending")}, {"b"})

    def test_translate_with_only_locked_ids_clears_their_pending_rows(self):
        project = self.project()
        project.edit("a", "锁定证书 {0}", True)
        fingerprint = project.scan.fingerprint
        with closing(sqlite3.connect(backend.memory_dir() / "translations.db")) as db, db:
            db.execute("INSERT INTO pending VALUES (?,?,?)", ("zh-CN", fingerprint, "a"))
        project.unfinished_ids.add("a")
        with patch.object(backend.engine, "translate") as translate:
            result = project.translate({"only_ids": ["a"]}, False, Event(), lambda *_: None)
        translate.assert_not_called()
        self.assertIn("没有需要翻译的条目", result)
        self.assertEqual(project.unfinished_ids, set())
        with closing(sqlite3.connect(backend.memory_dir() / "translations.db")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM pending").fetchone()[0], 0)

    def test_detect_game_finds_both_game_folder_names(self):
        for name in backend.GAME_NAMES:
            with self.subTest(name=name):
                root = self.workspace / ("steam-" + name.replace(" ", "_"))
                archive = root / "steamapps" / "common" / name / "resources" / "app.asar"
                archive.parent.mkdir(parents=True)
                archive.write_bytes(b"x")

                @contextmanager
                def fake_open(*args, **kwargs):
                    yield object()

                with patch.dict(backend.os.environ, {
                            "ProgramFiles(x86)": str(self.workspace / "missing-program-files-x86"),
                            "ProgramFiles": str(self.workspace / "missing-program-files"),
                        }), \
                        patch.object(backend.winreg, "OpenKey", side_effect=fake_open), \
                        patch.object(backend.winreg, "QueryValueEx", return_value=(str(root), None)):
                    self.assertEqual(backend.detect_game(), str(archive.parents[1]))

    def test_review_segment_remains_whole_and_single_remains_one(self):
        pending = [{"id": f"id{index}", "key": f"key{index}", "source": "Line", "context": "Court",
                    "translation": "旧译"} for index in range(205)]
        batches = list(backend._review_batches(None, pending, {
            "review_scope": "segment", "review_context_depth": 0, "review_batch_size": 500,
        }))
        self.assertEqual([len(batch) for batch, _ in batches], [205])
        batches = list(backend._review_batches(None, pending[:3], {
            "review_scope": "segment", "review_context_depth": 0, "review_batch_size": 0,
        }))
        self.assertEqual([len(batch) for batch, _ in batches], [3])
        batches = list(backend._review_batches(None, pending[:3], {
            "review_scope": "single", "review_context_depth": 0, "review_batch_size": 50,
        }))
        self.assertEqual([len(batch) for batch, _ in batches], [1, 1, 1])

    def test_review_segment_splits_over_budget_with_context_per_part(self):
        pending = [{"id": f"id{index}", "key": f"key{index}", "source": "s" * 5000,
                    "context": "Court", "translation": "t" * 5000} for index in range(3)]
        seen = []

        def batch_context(scan, group, depth):
            seen.append([entry["id"] for entry in group])
            return [{"id": entry["id"], "before": [], "after": []} for entry in group]

        with patch.object(backend.game, "batch_context", batch_context, create=True):
            batches = list(backend._review_batches(None, pending, {
                "review_scope": "segment", "review_context_depth": 4,
            }))
        self.assertEqual(
            [([entry["id"] for entry in batch], [window["id"] for window in settings["batch_context"]])
             for batch, settings in batches],
            [(["id0", "id1"], ["id0", "id1"]), (["id2"], ["id2"])],
        )
        self.assertEqual(seen, [["id0", "id1"], ["id2"]])

    def test_all_rejected_batches_trip_streak_breaker(self):
        self.entries[:] = [
            {"id": str(index), "key": f"ui.{index}", "source": f"Text {index}", "context": "Court", "placeholders": []}
            for index in range(5)
        ]
        project = self.project()
        calls = []

        def translate(batch, target, config, stop):
            key = batch[0]["id"]
            calls.append(key)
            return SimpleNamespace(accepted={}, rejected={key: "格式不正确"})

        with patch.object(backend.engine, "translate", translate):
            summary = project.translate({"batch_size": 1}, True, Event(), lambda *_: None)
        self.assertEqual(calls, ["0"] * 3 + ["1"] * 3 + ["2"] * 3)
        self.assertIn("已保存 0/5", summary)
        self.assertEqual(self.project().unfinished_ids, {"0", "1", "2", "3", "4"})

    def test_saved_partial_batch_resets_failure_streak(self):
        self.entries[:] = [
            {"id": str(index), "key": f"ui.{index}", "source": f"Text {index}", "context": "Court", "placeholders": []}
            for index in range(5)
        ]
        project = self.project()
        calls = []

        def translate(batch, target, config, stop):
            key = batch[0]["id"]
            calls.append(key)
            if key == "2":
                return SimpleNamespace(accepted={"2": "文本 2"}, rejected={})
            return SimpleNamespace(accepted={}, rejected={key: "格式不正确"})

        with patch.object(backend.engine, "translate", translate):
            summary = project.translate({"batch_size": 1}, True, Event(), lambda *_: None)
        self.assertEqual(calls, ["0"] * 3 + ["1"] * 3 + ["2"] + ["3"] * 3 + ["4"] * 3)
        self.assertIn("已保存 1/5", summary)
        self.assertEqual(self.project().by_id["2"]["translation"], "文本 2")

    def test_batch_forget_clears_pending_and_unfinished_ids_from_payload(self):
        project = self.project()
        payload = json.dumps({
            "c1": [{"id": "a", "source": "Evidence {0}", "translation": ""},
                   {"id": "x", "source": "Unknown", "translation": ""}],
        })
        with project._database() as db:
            db.execute("INSERT INTO batch_jobs VALUES (?,?,?,?,?,?)",
                       (*project._review_key, "addr", "Custom", "batch-1", payload))
            db.executemany("INSERT INTO pending VALUES (?,?,?)",
                           ((*project._review_key, key) for key in ("a", "b")))
        project.unfinished_ids.update({"a", "b"})
        project.batch_forget()
        with project._database() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM batch_jobs").fetchone())
            self.assertEqual([row[0] for row in db.execute("SELECT id FROM pending")], ["b"])
        self.assertEqual(project.unfinished_ids, {"b"})

    def test_batch_forget_nested_payload_respects_operation(self):
        project = self.project()
        with project._database() as db:
            db.execute("INSERT INTO pending VALUES (?,?,?)", (*project._review_key, "a"))
        project.unfinished_ids.add("a")
        for kind in ("review", "translate"):
            payload = json.dumps({"_operation": kind, "groups": {"c1": [{"id": "a"}]}})
            with project._database() as db:
                db.execute("INSERT INTO batch_jobs VALUES (?,?,?,?,?,?)",
                           (*project._review_key, "addr", "Custom", "batch-1", payload))
            project.batch_forget()
            with project._database() as db:
                self.assertEqual(bool(db.execute("SELECT 1 FROM pending WHERE id='a'").fetchone()), kind == "review")
            self.assertEqual("a" in project.unfinished_ids, kind == "review")

    def test_batch_forget_tolerates_corrupt_payload(self):
        project = self.project()
        with project._database() as db:
            db.execute("INSERT INTO batch_jobs VALUES (?,?,?,?,?,?)",
                       (*project._review_key, "addr", "Custom", "batch-1", "{broken"))
            db.execute("INSERT INTO pending VALUES (?,?,?)", (*project._review_key, "a"))
        project.unfinished_ids.add("a")
        project.batch_forget()
        with project._database() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM batch_jobs").fetchone())
            self.assertEqual(db.execute("SELECT id FROM pending").fetchall(), [("a",)])
        self.assertEqual(project.unfinished_ids, {"a"})

    def test_save_ui_language_preserves_disk_data_and_credentials(self):
        config = {
            "ui_language": "zh-CN",
            "profiles": {"A": {"provider": "OpenAI", "remember": True, "protected_key": "top-secret"}},
            "prompt_profiles": {"P": {"prompt": "翻译草稿", "review_prompt": "复核", "glossary": "FTA = 未出庭"}},
            "provider_options": {"DeepSeek": {"protected_key": "nested-secret"}},
        }
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / "config.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        backend.save_ui_language("en")
        saved = json.loads((self.data / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(saved, {**config, "ui_language": "en"})

        (self.data / "config.json").unlink()
        backend.save_ui_language("zh-CN")
        self.assertEqual(json.loads((self.data / "config.json").read_text(encoding="utf-8")),
                         {"ui_language": "zh-CN"})
        with patch.object(backend, "_write_json", side_effect=PermissionError):
            with self.assertRaisesRegex(OSError, "有写入权限的文件夹"):
                backend.save_ui_language("en")

    def test_save_ui_language_keeps_disk_file_when_config_cannot_be_read(self):
        config = {
            "ui_language": "zh-CN",
            "profiles": {"A": {"provider": "OpenAI", "remember": True, "protected_key": "top-secret"}},
        }
        path = self.data / "config.json"
        self.data.mkdir(parents=True, exist_ok=True)
        original = json.dumps(config, ensure_ascii=False)
        path.write_text(original, encoding="utf-8")
        with patch.object(backend.Path, "read_text", side_effect=PermissionError("read denied")):
            with self.assertRaises(OSError):
                backend.save_ui_language("en")
        self.assertEqual(path.read_text(encoding="utf-8"), original)
        for broken in ("{not json", "[]"):
            with self.subTest(broken=broken):
                path.write_text(broken, encoding="utf-8")
                with self.assertRaises(ValueError):
                    backend.save_ui_language("en")
                self.assertEqual(path.read_text(encoding="utf-8"), broken)

    def test_detect_game_does_not_probe_hardcoded_developer_path(self):
        probed = []

        def is_file(path):
            probed.append(path)
            return False

        with patch.dict(backend.os.environ, {
                    "ProgramFiles(x86)": str(self.workspace / "missing-x86"),
                    "ProgramFiles": str(self.workspace / "missing"),
                }), \
                patch.object(backend.winreg, "OpenKey", side_effect=OSError), \
                patch.object(backend.Path, "is_file", is_file):
            self.assertEqual(backend.detect_game(), "")
        hardcoded = Path("E:/steam").resolve()
        self.assertFalse(any(path.resolve().is_relative_to(hardcoded) for path in probed))

    def test_migrate_originals_distinguishes_read_and_write_permission_errors(self):
        old = self.workspace / "migration-read" / "old"
        game_folder = old / ("a" * 20)
        version = game_folder / ("b" * 64)
        archive = version / "resources" / "app.asar"
        archive.parent.mkdir(parents=True)
        archive.write_bytes(b"original archive")
        new = self.workspace / "migration-read" / "new"
        real_open = Path.open

        class DeniedReader:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read(self, *args):
                raise PermissionError("read denied")

        def read_denied(path, mode="r", *args, **kwargs):
            if mode == "rb" and path == archive:
                return DeniedReader()
            return real_open(path, mode, *args, **kwargs)

        with patch.object(backend.Path, "open", read_denied):
            with self.assertRaises(PermissionError) as raised:
                backend._migrate_originals(old, new)
        self.assertEqual(str(raised.exception), "read denied")

        def write_denied(path, mode="r", *args, **kwargs):
            if mode == "wb":
                raise PermissionError("write denied")
            return real_open(path, mode, *args, **kwargs)

        with patch.object(backend.Path, "open", write_denied):
            with self.assertRaises(OSError) as raised:
                backend._migrate_originals(old, self.workspace / "migration-write" / "new")
        self.assertEqual(str(raised.exception), backend._WRITABLE_FOLDER)

    def test_release_packages_notices_and_cleanup_stay_aligned(self):
        root = SRC.parent
        spec = importlib.util.spec_from_file_location("prepare_release_under_test", root / "prepare_release.py")
        release = importlib.util.module_from_spec(spec)
        with patch.object(sys, "path", [str(root), *sys.path]):
            spec.loader.exec_module(release)
        requirements = {
            line.split("==")[0].split("[")[0].strip()
            for line in (root / "requirements.txt").read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        self.assertTrue(requirements <= set(release.PACKAGES))
        notices_text = (root / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8").lower()
        for component in ("cffi", "pycparser", "pyinstaller", "pyside6", "shiboken", "tree-sitter", "pyjwt", "cryptography"):
            self.assertIn(component, notices_text)

        build = self.workspace.resolve() / "build"
        notices = build / "notices"
        notices.mkdir(parents=True)
        (notices / "stale.txt").write_text("old", encoding="utf-8")
        with patch.object(release, "BUILD", build), \
                patch.object(release, "distribution", return_value=SimpleNamespace(files=[])):
            release.write_notices()
        self.assertFalse((notices / "stale.txt").exists())
        self.assertTrue((notices / "LICENSE").is_file())
        self.assertTrue((notices / "LGPL-3.0.txt").is_file())
        self.assertTrue((notices / "THIRD_PARTY_NOTICES.md").is_file())


if __name__ == "__main__":
    unittest.main()
