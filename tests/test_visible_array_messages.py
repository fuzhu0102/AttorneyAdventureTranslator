import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import game
import visible_array_messages as messages


class VisibleArrayTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_visible_list_message_reaches_real_facade(self):
        item = game._Candidate('A visible message here.', 'Testimony advice',
                               'renderer/career/report display', (), 2, 1)
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            (p/'package.json').write_text('{"type":"module"}')
            (p/'v.js').write_text('export const j={jsx:(t,p)=>p,jsxs:(t,p)=>p};')
            (p/'f.js').write_bytes(game._localization('./v.js', [(item, 'VISIBLE TRANSLATION')]))
            script = "import assert from 'node:assert/strict';import {j} from './f.js';assert.equal(j.jsx('li',{children:'A visible message here.'}).children,'VISIBLE TRANSLATION');"
            (p/'t.mjs').write_text(script,encoding='utf8')
            subprocess.run(['node',str(p/'t.mjs')],check=True)

    def collect(self, screen, source):
        data = source.encode()
        found = {}
        messages.collect(screen, game._parse(data, 'fixture').root_node, data,
                         game._walk, game._name, game._literal, game._record, found)
        return {item.source for item in found.values()}

    def test_four_visible_array_families(self):
        for screen, field in [('PracticeDashboard', 'warnings'), ('TrialView', 'reasons'),
                              ('VersusApp', 'errors'), ('VersusApp', 'courtRemarks')]:
            source = 'function build(){const a=[];a.push("A visible message here.");return {' + field + ':a};}const render=x=>x.' + field + '.map(v=>v);'
            with self.subTest(screen=screen, field=field):
                self.assertEqual(self.collect(screen, source), {'A visible message here.'})
                self.assertEqual(self.collect('Other', source), set())
                self.assertEqual(self.collect(screen, source.replace('.map(v=>v)', '.join()')), set())
                self.assertEqual(self.collect(screen, source.replace(field+':a', field+':b')), set())

    def test_reject_dynamic_reassigned_and_nested_shadow(self):
        base = 'function build(){let a=[];BODY;return {reasons:a};}const render=x=>x.reasons.map(v=>v);'
        for body in ('a.push(input)', 'a.push(`Secret ${input}`)', 'a.push("A visible message here.");a=other',
                     'a.push("A visible message here.");function nested(){let a=[];a.push("Unrelated string.")}'):
            with self.subTest(body=body):
                self.assertEqual(self.collect('TrialView', base.replace('BODY',body)), set())


if __name__ == '__main__': unittest.main()
