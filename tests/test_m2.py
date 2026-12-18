import unittest, tempfile, io, extras, studio, safeguards
from pathlib import Path
from xml.etree import ElementTree as ET
class M2(unittest.TestCase):
 def test_metadata(self):
    root=ET.fromstring(extras.nfo({},dict(show={'name':'Show'},episodes=[dict(name='A & B',code='S03E05'),dict(name='Next',code='S03E06')])))
    self.assertEqual(root.findtext('title'),'A & B; Next')
    self.assertEqual([x.text for x in root.findall('episode')],['5','6'])
 def test_reference(self):
    with tempfile.TemporaryDirectory() as folder:
        f=Path(folder)/'clip.mkv'
        studio.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=320x180:r=10:d=14','-vf','drawgrid=x=0:y=0:w=12:h=10:t=2:c=white',str(f)])
        ref=extras.learn(studio.run,f,dict(ffmpeg='ffmpeg'),'br',6,14)['anchors']
        self.assertGreaterEqual(len(ref),12)
        self.assertTrue(all(abs(p)//160>=66 and abs(p)%160>=117 for p in ref))
 def test_bounce(self):
    frame=bytearray(14400)
    for y in range(70,80):
        for x in range(125,142,4):frame[160*y+x:160*y+x+2]=bytes([240,240])
    on=bytes(frame)*40
    ref=safeguards.overlay(io.BytesIO(on),'br',learn=True)
    self.assertTrue(ref)
    sample=on+bytes(14400)*4+on+bytes(14400)*24+on
    self.assertEqual(safeguards.overlay(io.BytesIO(sample),'br',ref),[(42000,54000)])
 def test_stop(self):
    import threading
    event=threading.Event();event.set()
    with self.assertRaises(InterruptedError):
        studio.encode(['ffmpeg','-v','error','-re','-f','lavfi','-i','color=blue:d=5','-f','null','-'],event,5,lambda **kw:None)
 def test_follow(self):
    import cablebox,threading,urllib.request,urllib.parse,json
    with tempfile.TemporaryDirectory() as d:
        app=cablebox.Cablebox(d)
        server=cablebox.ThreadingHTTPServer(('127.0.0.1',0),cablebox.Handler)
        server.app=app
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            title=cablebox.DEMO_SHOWS[0][0]
            url='http://127.0.0.1:'+str(server.server_port)+'/api/find?'+urllib.parse.urlencode({'show':title})
            rows=json.load(urllib.request.urlopen(url))['programmes']
            self.assertTrue(rows)
            self.assertTrue(all(p['title']==title for p in rows))
        finally:server.shutdown();server.server_close();app.shutdown()
