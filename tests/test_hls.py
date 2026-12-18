from test_cablebox import cb, tempfile, subprocess, Path, ThreadingHTTPServer, partial, QuietHandler, threading, time, unittest
class WebVTTTest(unittest.TestCase):
 def test_hls(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)
   subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','testsrc2=size=320x240:rate=25','-t','8','-c:v','libx264','-preset','ultrafast','-g','50','-f','hls','-hls_time','2','-hls_playlist_type','vod',str(p/'v.m3u8')],check=True)
   (p/'master.m3u8').write_text('#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="sub",NAME="English",LANGUAGE="en",URI="s.m3u8"\n#EXT-X-STREAM-INF:BANDWIDTH=2000000,SUBTITLES="sub"\nv.m3u8\n')
   (p/'s.m3u8').write_text('#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\na.vtt\n#EXTINF:4,\nb.vtt\n#EXT-X-ENDLIST\n')
   for name,t in [('a',1),('b',4)]:
    (p/(name+'.vtt')).write_text(f'WEBVTT\nX-TIMESTAMP-MAP=LOCAL:00:00:00.000,MPEGTS:126000\n\n00:00:0{t}.000 --> 00:00:0{t+1}.000\nCue {name}\n')
   srv=ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=d)); threading.Thread(target=srv.serve_forever,daemon=True).start()
   app=cb.Cablebox(p/'state')
   try:
    app.add_channel({'name':'Local','url':f'http://127.0.0.1:{srv.server_port}/master.m3u8'})
    app.queue({'channelId':app.setup()['channels'][0]['id'],'minutes':1})
    for i in range(100):
     j=app.setup()['jobs'][0]
     if j['status'] in cb.FINAL:break
     time.sleep(.2)
    print(j['message'])
    sub=subprocess.check_output(['ffmpeg','-v','error','-i',j['path'],'-map','0:s:0','-f','srt','-']).decode()
    print(sub);self.assertIn('00:00:01,000',sub);self.assertIn('00:00:04,000',sub);self.assertEqual(j['actualProbe']['subtitles'][0]['language'],'eng')
   finally: app.shutdown();srv.shutdown();srv.server_close()
