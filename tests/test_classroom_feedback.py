import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import classroom_feedback as school
import game

SOURCE = b'''const d=h=>h?"Hmm. Accurate. Let's dig deeper.":"Incorrect. Have you done the reading, counselor? Let's try that again.";
const e={jsx:(type,props)=>({type,props})}, k=()=>{};
export function show(l,h,c,u){return [e.jsx(k,{text:l.professorPrompt}),e.jsx(k,{text:h.text}),e.jsx(k,{text:c.content}),e.jsx(k,{text:u.feedback}),{children:['"',d(!0),'"']},{children:['"',d(!1),'"']}];}'''


class ClassroomFeedbackTests(unittest.TestCase):
    def test_collect_both_branches_only_in_school(self):
        output = []
        def record(dest, value, *args, **kwargs): output.append(value)
        school.collect('LawSchoolDashboard', SOURCE, record, {})
        self.assertEqual(len(output), 2)
        self.assertIn("Hmm. Accurate. Let's dig deeper.", output)
        school.collect('Other', SOURCE, record, {})
        self.assertEqual(len(output), 2)
        self.assertEqual(school.patch(SOURCE, 'Other.js', game._parse, 'facade.js'), SOURCE)
        self.assertEqual(school.patch(SOURCE.replace(b'counselor?', b'friend?'), 'LawSchoolDashboard-x.js', game._parse, 'facade.js'), SOURCE.replace(b'counselor?', b'friend?'))
        def rejecting_parse(data, path):
            if b'__aatSchoolText' in data:
                raise ValueError('syntax error')
            return game._parse(data, path)
        self.assertEqual(school.patch(SOURCE, 'LawSchoolDashboard-x.js', rejecting_parse, 'facade.js'), SOURCE)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_localizes_full_values_before_custom_component(self):
        patched = school.patch(SOURCE, 'LawSchoolDashboard-x.js', game._parse, 'facade.js')
        self.assertNotEqual(patched, SOURCE)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'package.json').write_text('{"type":"module"}')
            (root/'facade.js').write_text("export function searchLocalize(x){return ({'Prompt with glossary':'完整问题','Correct. Complete feedback.':'完整反馈'})[x] ?? x;}", encoding='utf8')
            (root/'school.js').write_bytes(patched)
            (root/'check.mjs').write_text("""import assert from 'node:assert/strict'; import {show} from './school.js';
const values=show({professorPrompt:'Prompt with glossary'},{text:'unknown'},{content:'unknown'},{feedback:'Correct. Complete feedback.'});
assert.equal(values[0].props.text,'完整问题'); assert.equal(values[1].props.text,'unknown'); assert.equal(values[3].props.text,'完整反馈');
""", encoding='utf8')
            subprocess.run(['node', str(root/'check.mjs')], check=True)
