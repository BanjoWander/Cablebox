import unittest,studio,smartcuts,tempfile,time,threading,hashlib
from pathlib import Path
from types import SimpleNamespace
class SmartTests(unittest.TestCase):
 def test_rate(self):
    self.assertEqual(smartcuts.rate(600,1320,True),3595)
    with self.assertRaises(ValueError):smartcuts.rate(1,1800,True)
    self.assertFalse(smartcuts.suggestions('',500)['breaks'])
 def test_scan_export(self):
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'archive.mkv'
        sub=Path(d)/'sample.srt'
        sub.write_text('1\n00:00:02,000 --> 00:00:03,000\nOpening\n\n2\n00:00:10,000 --> 00:00:12,000\nBreak\n\n3\n00:00:22,000 --> 00:00:23,000\nReturn\n')
        studio.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=480x270:rate=25:duration=25','-f','lavfi','-i','anoisesrc=duration=25:sample_rate=48000','-i',str(sub),'-vf',"drawbox=c=black:t=fill:enable='between(t,5,5.4)+between(t,20,20.4)'",'-af',"volume=0:enable='between(t,5,5.4)+between(t,20,20.4)'",'-c:v','libx264','-preset','ultrafast','-c:a','aac','-c:s','srt',str(f)])
        digest=lambda:hashlib.sha256(f.read_bytes()).digest()
        original=digest()
        j=dict(id='test',path=str(f),status='Completed')
        app=SimpleNamespace(data=dict(jobs=[j],settings=dict(ffmpeg='ffmpeg',ffprobe='ffprobe')),lock=threading.Lock(),save=lambda:None)
        def call(op,**kw):return studio.request(app,dict(id='test',op=op,**kw))
        result=call('scan')['breaks']
        self.assertEqual(len(result),1)
        cut=result[0]
        self.assertAlmostEqual(cut['start'],5200,delta=250)
        self.assertAlmostEqual(cut['end'],20200,delta=250)
        call('export',mode='libx264',bundle=True,mib=1,track=2,ranges=[[0,cut['start']/1000],[cut['end']/1000,25]])
        for _ in range(500):
            if not studio.gate.locked():break
            time.sleep(.1)
        self.assertEqual(j['exportStatus'],'Ready',j['exportMessage'])
        dest=Path(j['exportPath'])
        self.assertTrue(dest.with_suffix('.nfo').exists())
        self.assertTrue(dest.with_suffix('.cuts.json').exists())
        self.assertIn('Return',next(dest.parent.glob('*.srt')).read_text())
        self.assertEqual(len(j['exportHistory']),1)
        print('Actual MiB',dest.stat().st_size/1048576)
        self.assertAlmostEqual(dest.stat().st_size/1048576,1,delta=.13)
        self.assertEqual(digest(),original)
        text=studio.run(['ffmpeg','-v','error','-i',str(dest),'-map','0:s:0','-f','srt','-'])
        self.assertNotIn(b'Break',text)
        self.assertIn(b'Return',text)
        self.assertIn(b'00:00:07',text)
 def test_wide(self):
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'wide.mkv'
        studio.run(['ffmpeg','-v','error','-f','lavfi','-i','color=white:size=320x180:duration=20','-vf',"drawbox=x=0:y=0:w=40:h=180:color=black:t=fill:enable='not(between(t,5,14.99))',drawbox=x=280:y=0:w=40:h=180:color=black:t=fill:enable='not(between(t,5,14.99))'",str(f)])
        result=smartcuts.scan(f,{'ffmpeg':'ffmpeg'},{'duration':20,'audio':False})['breaks']
        self.assertEqual(len(result),1)
        self.assertAlmostEqual(result[0]['start'],5000,delta=500)
        self.assertAlmostEqual(result[0]['end'],15000,delta=500)
