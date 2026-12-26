import json, shutil, subprocess, unittest
from types import SimpleNamespace
import deadline_display as d

DATA = b'''const a="Statutory Deadlines";const b={className:"kanban-card-deadline-text",children:[t.nextDeadline.type.replace(/_/g," ")," in ",t.nextDeadline.daysUntil,"d"]};const c={children:typeof me.daysRemaining=="number"?me.daysRemaining<0?`${me.label} overdue`:`${me.label} ${me.daysRemaining}d (${me.dueDate})`:`${me.label} ${me.dueDate}`};'''

class DeadlineDisplayTests(unittest.TestCase):
    def test_scoped_patch(self):
        patched = d.patch(DATA, 'CaseWorkspaceView-abcdef12.js')
        self.assertIn(b'__aatDeadlineLabel(t.nextDeadline.type.replace(/_/g," "))', patched)
        self.assertIn(b'children:__aatDeadlineBadge(me.label,me.daysRemaining,me.dueDate)', patched)
        self.assertEqual(d.patch(DATA, 'Other-abcdef12.js'), DATA)
        self.assertEqual(d.patch(DATA + DATA, 'CaseWorkspaceView-abcdef12.js'), DATA + DATA)

    def test_alias_priority_and_scope(self):
        def entry(s,k,expanded=()): return SimpleNamespace(source=s,key=k,expanded=expanded)
        rows = [(entry('Status Conference','renderer/Main game/game data evt_chen_status/title'),'案件状态会议'),
                (entry('Status conference','renderer/Main game/game data/description'),'案件进展会议'),
                (entry('Status Conference','renderer/MasterDocumentViewer/docket hearing type'),'案件进展会议'),
                (entry('Discovery','renderer/CaseWorkspaceView/kanban evidence discovered percentage'),'已发现证据'),
                (entry('discovery','renderer/career/visible enum/tab'),'证据开示'),
                (entry('Motion','renderer/CaseWorkspaceView/game data/label'),'动议'),
                (entry('{0} in {1}d','renderer/CaseWorkspaceView/span/children',('{0}','{1}')),'{0} 在 {1} 天内')]
        aliases=dict(d.aliases(rows))
        self.assertEqual(aliases['status conference'],'案件进展会议')
        self.assertEqual(aliases['discovery'],'证据开示')
        self.assertEqual(aliases['motion'],'动议')
        self.assertEqual(aliases['{0} in {1}d'],'{0} 在 {1} 天内')

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_badges_existing_template_and_fallback(self):
        labels=[['status conference','案件进展会议'],['discovery deadline','证据开示期限'],['{0} in {1}d','{0} 在 {1} 天内'],['{0} overdue','{0} 已逾期']]
        script='const localization={deadlineLabels:'+json.dumps(labels,ensure_ascii=False)+'};const localize=x=>x === "Discovery deadline 21d (2026-03-03)" ? "证据开示期限 21 天（2026-03-03）" : x;'+d.RENDERER+'''
const assert=require('assert');
assert.equal(deadlineLabel('STATUS CONFERENCE'),'案件进展会议');
assert.equal(deadlineBadge('Discovery deadline',21,'2026-03-03'),'证据开示期限 21 天（2026-03-03）');
assert.equal(deadlineBadge('Status conference',28,'2026-03-03'),'案件进展会议 在 28 天内 (2026-03-03)');
assert.equal(deadlineBadge('Status conference',-1,'2026-03-03'),'案件进展会议 已逾期');
assert.equal(deadlineBadge('Status conference',null,'2026-03-03'),'案件进展会议 2026-03-03');
assert.equal(deadlineBadge('Next court date (Status Conference)',28,'2026-03-03'),'Next court date (Status Conference) 28d (2026-03-03)');
assert.equal(deadlineBadge('Custom description',-1,'2026-03-03'),'Custom description overdue');
'''
        subprocess.run(['node','-e',script],check=True)
