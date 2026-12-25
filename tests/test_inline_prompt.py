import unittest

import engine


class InlinePromptTests(unittest.TestCase):
    def test_only_inline_requests_receive_layout_guidance(self):
        row = dict(id='one', source='{0} opens the file.', context='File Review',
                   translation='{0}打开案卷。')
        self.assertNotIn('跨控件条目', engine._llm_text([row], {}, 'zh-CN', 'context'))
        row['variable_types'] = ['inline']
        for mode in ('context', 'suggestions'):
            text = engine._llm_text([row], {}, 'zh-CN', mode)
            self.assertIn('不抄入标签', text)
            self.assertIn('File Review', text)
            self.assertIn('{0} opens the file.', text)
            english = engine._llm_text([row], {'ui_language': 'en'}, 'zh-CN', mode)
            self.assertIn('Keep the placeholder itself', english)
