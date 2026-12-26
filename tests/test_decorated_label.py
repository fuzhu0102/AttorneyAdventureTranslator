import json
import shutil
import subprocess
import unittest
import game

@unittest.skipUnless(shutil.which('node'), 'Node required')
class DecoratedLabelTests(unittest.TestCase):
    def test_exact_label_and_template_priority(self):
        def candidate(source, expanded=()):
            return game._Candidate(source, 'test', 'renderer/test', expanded, 2, 3)
        translated=[(candidate('Chain of custody and evidence handling logs'),'完整标签'),
                    (candidate('Chain of custody'),'保管链'),
                    (candidate('Complete label:'),'整串优先'),
                    (candidate('Complete label'),'标签'),
                    (candidate('Ask'),'询问'),
                    (candidate('2L: Evidence & the Constitution'),'二年级课程'),
                    (candidate('(Locked)'),'（锁定）'),
                    (candidate('Ask (Locked)'),'整串锁定'),
                    (candidate('Chain of custody {0}',('{0}',)),'保管链 {0}'),
                    (candidate('The hearing begins in {0} days.',('{0}',)),'听证将在 {0} 天后开始。')]
        js=game._localization('./unused.js',translated).decode('utf8')
        js=js[js.index('const localization'):].split('export const j =')[0].replace('export function localize','function localize')
        js+='''\nconsole.log(JSON.stringify([
          renderChildren(['Chain of custody and evidence handling logs',':']),
          renderChildren(['Complete label',':']),
          renderChildren(['• ','Chain of custody and evidence handling logs']),
          renderChildren(['Unknown Name',':']),
          renderChildren(['12',':']),
          renderChildren(['The hearing begins in ', 44, ' days.']),
          renderChildren(['Ask','?']),
          localize('2L: Evidence & the Constitution (Locked)'),
          localize('Ask (Locked)'),
          localize('Unknown Name (Locked)'),
          localize('2L: Evidence & the Constitution (Orion)')]));'''
        p=subprocess.run(['node','-'],input=js,text=True,encoding='utf8',capture_output=True,check=True)
        rows=json.loads(p.stdout)
        self.assertEqual(rows[0][0],'完整标签:')
        self.assertEqual(rows[1][0],'整串优先')
        self.assertEqual(rows[2][0],'• 完整标签')
        self.assertEqual(rows[3],['Unknown Name',':'])
        self.assertEqual(rows[4],['12',':'])
        self.assertEqual(rows[5][0],'听证将在 44 天后开始。')
        self.assertNotEqual(rows[6][0], '询问?')
        self.assertEqual(rows[7:],['二年级课程（锁定）','整串锁定','Unknown Name (Locked)',
                                    '2L: Evidence & the Constitution (Orion)'])
