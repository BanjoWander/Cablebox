import unittest,studio,threading,tempfile,shutil,time
from pathlib import Path
from types import SimpleNamespace
class TestStudio(unittest.TestCase):
 def test_cut(self):
    raw='1\n00:00:00,500 --> 00:00:04,000\n{\\an7}<i>Test</i>\n'
    s=studio.retime(raw,[(0,1),(3,5)])
    self.assertIn('00:00:01,000 --> 00:00:02,000',s)
    self.assertEqual(s.count('<i>Test</i>'),2)
    self.assertNotIn('an7',s)
 def test_exports(self):
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'archive.mkv'
        studio.run(['ffmpeg','-v','error','-i','samples/CC1-Test.mkv','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-map','0','-map','1:a','-c','copy','-c:a','aac','-t','5',str(f)])
        original=f.read_bytes()
        j=dict(id='test',path=str(f),status='Completed')
        app=SimpleNamespace(data=dict(jobs=[j],settings=dict(ffmpeg='ffmpeg',ffprobe='ffprobe')),lock=threading.Lock(),save=lambda:None)
        meta=studio.request(app,dict(id='test',op='info'))
        for mode in ('libx264','remux'):
            studio.request(app,dict(id='test',op='export',mode=mode,track=meta['tracks'][0]['index'],ranges=[[0,1.5],[2,3.5]]))
            for _ in range(300):
                if not studio.gate.locked():break
                time.sleep(.1)
            self.assertEqual(j['exportStatus'],'Ready',j['exportMessage'])
            self.assertEqual(f.read_bytes(),original)
            if mode=='libx264':
                result=studio.run(['ffmpeg','-v','error','-i',j['exportPath'],'-map','0:s:0','-f','srt','-'])
                self.assertNotIn(b'an7',result)
                self.assertIn(b'CABLEBOX TEST',result)
