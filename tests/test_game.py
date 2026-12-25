"""Regression tests for the game package and renderer adapter."""
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import game


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.package = self.root / "resources" / "app.asar"
        self.package.parent.mkdir()
        self.renderer = game._ASSETS + "/Main-abcdef01.js"
        self.vendor = game._ASSETS + "/react-vendor-abcdef01.js"
        self.css = game._ASSETS + "/index-abcdef01.css"
        self.case = game._BUILD + "/data/cases/demo.json"
        self.source = {
            "package.json": b'{"name":"attorney-adventure","version":"0.7.3"}',
            self.renderer: (
                b'import{j as e}from"./react-vendor-abcdef01.js";'
                b'const caseData={id:"case_test",description:"Case evidence remains original",'
                b'tags:["fingerprint","DNA"],keywords:["cloth"]};'
                b'export const app=n=>e.jsxs("button",{title:"Open game settings",'
                b'"data-testid":"open_game",children:[`Continue as ${n}`,"Start New Game"]});'
            ),
            self.vendor: (
                b'function create(type,props,key){return {type,props,key}}'
                b'export const j={jsx:create,jsxs:create,Fragment:Symbol.for("react.fragment")};'
            ),
            game._HTML: b'<!doctype html><html lang="en"><head><style>body{font-family:Inter,sans-serif}</style></head></html>',
            self.css: b'body{font-family:Inter,system-ui,sans-serif}',
            self.case: (
                b'{"id":"demo","description":"Example case description.","charges":["alleged_theft"],'
                b'"testimony":[{"id":"z","line":"Zed saw an exhibit."},'
                b'{"id":"b","line":"Before the judge arrived."},{"id":"a","line":"After the objection."}]}'
            ),
        }
        self.source[self.renderer + ".gz"] = gzip.compress(self.source[self.renderer], mtime=0)
        self.source[self.css + ".gz"] = gzip.compress(self.source[self.css], mtime=0)
        header = {"files": {}}
        offset = 0
        for name, value in self.source.items():
            self._add(header, name, {"size": len(value), "offset": str(offset), "integrity": game._integrity(value, None)})
            offset += len(value)
        self.unpacked = {"unpacked": True, "size": 111}
        self.link = {"link": self.case}
        self._add(header, "someNodeModule.node", self.unpacked)
        self._add(header, "case-link.json", self.link)
        self.package.write_bytes(game._encode_header(header) + b"".join(self.source.values()))

    @staticmethod
    def _add(header, path, item):
        parent = header["files"]
        parts = path.split("/")
        for chunk in parts[:-1]:
            parent = parent.setdefault(chunk, {"files": {}})["files"]
        parent[parts[-1]] = item

    def test_scan_and_build(self):
        scanned = game.scan(str(self.root))
        self.assertEqual(scanned.version, "0.7.3")
        self.assertEqual(scanned.fingerprint, game._sha(self.package.read_bytes()))
        sources = {entry["source"]: entry for entry in scanned.entries}
        self.assertIn("Open game settings", sources)
        self.assertIn("Example case description.", sources)
        self.assertNotIn("open_game", sources)
        self.assertNotIn("alleged_theft", sources)
        self.assertNotIn("fingerprint", sources)
        self.assertNotIn("cloth", sources)
        self.assertEqual(sources["Continue as {0}"]["placeholders"], ["{0}"])
        self.assertEqual(game.scan(str(self.root)).entries, scanned.entries)
        translations = {
            sources["Continue as {0}"]["id"]: "以{0}继续",
            sources["Start New Game"]["id"]: "开始新游戏",
            sources["Example case description."]["id"]: "案件描述。",
        }
        output = self.root / "translation.asar"
        self.assertEqual(game.build(scanned, translations, "zh-Hans", str(output)), 3)
        self.assertEqual(game._fingerprint(self.package), scanned.fingerprint)
        result = game._Archive(output)
        self.assertEqual(result.files["someNodeModule.node"], self.unpacked)
        self.assertEqual(result.files["case-link.json"], self.link)
        with output.open("rb") as file:
            self.assertEqual(result.read(file, self.case), self.source[self.case])
            self.assertIn(b'<html lang="zh-Hans">', result.read(file, game._HTML))
            self.assertIn(b'Microsoft YaHei', result.read(file, self.css))
            for name in [self.renderer, self.css]:
                plain = result.read(file, name)
                self.assertEqual(gzip.decompress(result.read(file, name + ".gz")), plain)
                self.assertEqual(result.files[name]["integrity"]["hash"], game._sha(plain))
            self.assertIn(game._FACADE_NAME.encode(), result.read(file, self.renderer))
            for name in [self.renderer, self.vendor, game._FACADE]:
                (self.root / Path(name).name).write_bytes(result.read(file, name))
        if shutil.which("node"):
            (self.root / "package.json").write_text('{"type":"module"}', encoding="utf-8")
            check = self.root / "test.mjs"
            check.write_text(
                'import assert from "node:assert/strict";\n'
                'import {app} from "./Main-abcdef01.js";\n'
                'import {j} from "./attorney-adventure-localization.js";\n'
                'assert.deepEqual(app("Avery").props.children, ["以Avery继续", "开始新游戏"]);\n'
                'assert.equal(j.jsx("p", {children:"Example case description."}).props.children,"案件描述。");\n'
                'const option = j.jsx("option",{children:"Start New Game"});\n'
                'assert.equal(option.props.children,"开始新游戏");\n'
                'assert.equal(option.props.value,"Start New Game");\n'
                'const input = j.jsx("input",{children:"",value:"Start New Game"});\n'
                'assert.equal(input.props.value,"Start New Game");\n',
                encoding="utf-8",
            )
            subprocess.run(["node", str(check)], check=True)

    def test_context_uses_source_sequence_and_stays_within_testimony(self):
        scanned = game.scan(str(self.root))
        sources = {entry["source"]: entry for entry in scanned.entries}
        first = sources["Zed saw an exhibit."]
        middle = sources["Before the judge arrived."]
        last = sources["After the objection."]
        result, = game.batch_context(scanned, [middle], 1)
        self.assertEqual([x["source"] for x in result["before"]], [first["source"]])
        self.assertEqual([x["source"] for x in result["after"]], [last["source"]])
        earlier, = game.batch_context(scanned, [last], 30)
        self.assertEqual([x["source"] for x in earlier["before"]], [first["source"], middle["source"]])
        self.assertEqual(earlier["after"], [])
        self.assertEqual(game.batch_context(scanned, [middle], 0), [])
        self.assertEqual(game.batch_context(scanned, [sources["Example case description."]], 30), [])

    def test_review_groups_preserve_discovery_and_order_within_each_scope(self):
        scanned = game.scan(str(self.root))
        sources = {entry["source"]: entry for entry in scanned.entries}
        first = sources["Zed saw an exhibit."]
        middle = sources["Before the judge arrived."]
        last = sources["After the objection."]
        summary = sources["Example case description."]
        setting = sources["Open game settings"]
        start = sources["Start New Game"]
        unknown = {"id": "other-version", "source": "Other version"}
        entries = [last, start, summary, middle, unknown, first, setting]
        self.assertEqual(
            game.review_groups(scanned, entries),
            [[first, middle, last], [setting, start], [summary], [unknown]],
        )
        self.assertEqual(game.review_groups(scanned, [last, first]), [[first, last]])
        self.assertEqual(game.review_groups(scanned, []), [])

    def test_rejects_missing_placeholder_and_changed_source(self):
        scanned = game.scan(str(self.root))
        entry = next(entry for entry in scanned.entries if entry["source"] == "Continue as {0}")
        output = self.root / "translation.asar"
        with self.assertRaisesRegex(ValueError, "占位符"):
            game.build(scanned, {entry["id"]: "继续"}, "zh-Hans", str(output))
        self.assertFalse(output.exists())
        with self.package.open("ab") as file:
            file.write(b"!")
        with self.assertRaisesRegex(ValueError, "重新扫描"):
            game.build(scanned, {entry["id"]: "以{0}继续"}, "zh-Hans", str(output))
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()

