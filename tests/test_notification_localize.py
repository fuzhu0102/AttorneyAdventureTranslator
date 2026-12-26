import unittest
import notification_localize as notice

class NotificationLocalizeTests(unittest.TestCase):
    def test_proven_join_only(self):
        data=b'''let c=[r.title,r.message].map(u=>u.trim()).filter(Boolean).join(": "),d=r.priority;c?(n(c),a(d),z?.announce(c,d)):0;return m.jsx("div",{role:"status","aria-live":i,children:t})'''
        out=notice.patch(data,'release/build/assets/index-Abcd1234.js')
        self.assertIn(b'u=>__aatNoticeText(u.trim())',out)
        self.assertIn(b'z?.announce(c,d)',out)
        self.assertEqual(notice.patch(data,'release/build/assets/Other-Abcd1234.js'),data)
        self.assertEqual(notice.patch(data.replace(b'role:"status"',b'role:"alert"'),'release/build/assets/index-Abcd1234.js'),data.replace(b'role:"status"',b'role:"alert"'))
        self.assertEqual(notice.patch(data+data,'release/build/assets/index-Abcd1234.js'),data+data)

    def test_non_announcement_join_remains_unchanged(self):
        data=b'''let c=[r.title,r.message].map(u=>u.trim()).filter(Boolean).join(": ");return c'''
        self.assertEqual(notice.patch(data,'release/build/assets/index-Abcd1234.js'),data)
