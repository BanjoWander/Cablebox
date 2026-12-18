import safeguards as s, unittest,io
class Guard(unittest.TestCase):
 def test_review(self):
    cues=s.parse('1\n00:01:50,300 --> 00:01:55,800\n♪\n\n2\n00:27:28,000 --> 00:27:31,000\nDialogue')
    r=s.review(dict(breaks=[dict(start=108150,end=138250),dict(start=1647150,end=1872750)]),cues,[],1890,'test')
    self.assertTrue(all(c['protected'] for c in r['breaks']))
    self.assertIn('theme',r['breaks'][0]['reason'])
 def test_logo(self):
    f=bytearray(14400)
    for y in range(70,80):
        for x in range(125,142,4):f[160*y+x:160*y+x+2]=bytes([240,240])
    buf=bytes(f)*40+bytes(14400)*30+bytes(f)*40
    self.assertEqual(s.overlay(io.BytesIO(buf)),[(20000,35000)])
    self.assertFalse(s.overlay(io.BytesIO(bytes(f)*100)))
 def test_gap(self):
    r=s.review(dict(breaks=[]),[(100,10000,False),(170000,171000,False)],[],200,'test')
    self.assertTrue(r['breaks'][0]['protected'])
    self.assertEqual(r['breaks'][0]['start'],11500)
