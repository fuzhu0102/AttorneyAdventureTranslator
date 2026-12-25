import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest

import game


@unittest.skipUnless(shutil.which('node'), 'Node.js is required')
class MultilineTests(unittest.TestCase):
    def test_multiline_fallback_and_precedence(self):
        def item(source, expanded=()):
            return game._Candidate(source=source, context='test', key=source, expanded=expanded, priority=2, modes=1)
        entries = [(item('Known line'), '已知行'),
                   (item('Value: {0}', ('{0}',)), '数值：{0}'),
                   (item('Full line one\nFull line two'), '完整译文'),
                   (item('Start {0}\nEnd {1}', ('{0}', '{1}')), '整体{0}结束{1}'),
                   (item('{0} end', ('{0}',)), '结尾{0}'),
                   (item('{0} day', ('{0}',)), '{0}天'),
                   (item('{0} item', ('{0}',)), '{0}项'),
                   (item('{0} button', ('{0}',)), '{0}按钮'),
                   (item('{0} key', ('{0}',)), '{0}键'),
                   (item('{0} portrait', ('{0}',)), '{0}画像')]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'package.json').write_text('{"type":"module"}', encoding='utf8')
            (root / 'vendor.js').write_text('export const j={jsx:(t,p)=>({props:p}),jsxs:(t,p)=>({props:p})};', encoding='utf8')
            (root / 'facade.js').write_bytes(game._localization('./vendor.js', entries))
            (root / 'check.mjs').write_text('''import assert from "node:assert/strict";
import {localize} from "./facade.js";
assert.equal(localize("  Known line  \\r\\nValue: 7\\nUnknown\\r"), "  已知行  \\r\\n数值：7\\nUnknown\\r");
assert.equal(localize("Full line one\\nFull line two"), "完整译文");
assert.equal(localize("Start A\\nEnd B"), "整体A结束B");
assert.equal(localize("1,234.5 day"), "1,234.5天");
assert.equal(localize("3 item"), "3项");
assert.equal(localize("A button"), "A按钮");
assert.equal(localize("Escape key"), "Escape键");
assert.equal(localize("Alex portrait"), "Alex画像");
assert.equal(localize("another day"), "another day");
assert.equal(localize("bad 1,23 item"), "bad 1,23 item");
assert.equal(localize("unknown\\u2028text\\nKnown line"), "unknown\\u2028text\\n已知行");
assert.equal(localize("Unknown line\\nother end"), "Unknown line\\n结尾other");
''', encoding='utf8')
            subprocess.run(['node', str(root / 'check.mjs')], check=True)


if __name__ == '__main__':
    unittest.main()
