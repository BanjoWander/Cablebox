import datetime as dt
import importlib.util
import json
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.request
import urllib.error
import zipfile
import io
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

SPEC=importlib.util.spec_from_file_location('cablebox',Path(__file__).resolve().parents[1]/'cablebox.py')
cb=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(cb)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self,*a): pass


def xt(t): return dt.datetime.fromtimestamp(t,dt.timezone.utc).strftime('%Y%m%d%H%M%S +0000')


class ParserTests(unittest.TestCase):
    def test_m3u(self):
        p=cb.parse_m3u('#EXTM3U\n#EXTINF:-1 tvg-id="demo.channel" tvg-name="Demo, TV" group-title="Cartoons",Demo TV\nhttps://example.test/stream.m3u8\n')
        self.assertEqual(p[0]['name'],'Demo TV'); self.assertEqual(p[0]['tvgName'],'Demo, TV');self.assertEqual(p[0]['tvg'],'demo.channel')
        with self.assertRaises(ValueError): cb.parse_m3u('#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=200000\nhttps://example.test/variant.m3u8')

    def test_xmltv_match(self):
        t=cb.NOW(); raw=f'<tv><channel id="abc"><display-name>Boing Test</display-name></channel><programme start="{xt(t)}" stop="{xt(t+120)}" channel="abc"><title>Sample</title><sub-title>Part two</sub-title><episode-num system="xmltv_ns">0.1.</episode-num><subtitles type="teletext"/></programme></tv>'.encode()
        guide,progs=cb.parse_xmltv(raw); self.assertEqual(progs[0]['episode'],'S01E02'); self.assertTrue(progs[0]['subtitles']);self.assertEqual(progs[0]['end']-progs[0]['start'],120)
        self.assertEqual(cb.match_channel({'tvg':'abc','name':'Something else'},guide),('abc','TVG ID'))
        self.assertEqual(cb.match_channel({'tvg':'wrong','name':'Boing Test'},guide),('abc','Name match'))
        self.assertEqual(cb.match_channel({'tvg':'abc','name':'Boing Test','mapping':''},guide),('','Unmatched'))
        self.assertEqual(cb.xml_time('20261217190000 +0100'),cb.xml_time('20261217180000 +0000'))

    def test_inventory(self):
        raw=io.BytesIO()
        with zipfile.ZipFile(raw,'w') as z:
            z.writestr('xl/worksheets/sheet1.xml','<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row><c r="C8" t="inlineStr"><is><t>Channel / feed</t></is></c><c r="H8" t="inlineStr"><is><t>Submitted endpoint (unverified)</t></is></c></row><row><c r="C9" t="inlineStr"><is><t>Test channel</t></is></c><c r="H9" t="inlineStr"><is><t>https://example.test/stream</t></is></c></row></sheetData></worksheet>')
        self.assertEqual(cb.parse_inventory(raw.getvalue())[0]['name'],'Test channel')

    def test_local_http_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=cb.Cablebox(tmp); server=ThreadingHTTPServer(('127.0.0.1',0),cb.Handler);server.app=app;threading.Thread(target=server.serve_forever,daemon=True).start();base=f'http://127.0.0.1:{server.server_port}'
            def req(path,data=None,raw=False,token=True):
                headers={'X-Cablebox-Token':cb.TOKEN} if token else {}
                if data is not None: data=data if raw else json.dumps(data).encode()
                with urllib.request.urlopen(urllib.request.Request(base+path,data=data,headers=headers)) as r: return r.read()
            try:
                self.assertIn(b'Project Cablebox',req('/')); self.assertIn(cb.TOKEN.encode(),req('/'));self.assertIn(b'loadGuide',req('/app.js'));self.assertTrue(json.loads(req('/api/state'))['demo'])
                with self.assertRaises(urllib.error.HTTPError) as e:req('/api/channel/add',{'name':'bad'},token=False)
                self.assertEqual(e.exception.code,403)
                req('/api/playlist/file',b'#EXTM3U x-tvg-url="https://example.test/guide.xml"\n#EXTINF:-1 tvg-id="test.channel",Test Channel\nhttp://example.test/test.m3u8',raw=True);st=json.loads(req('/api/state'));cid=st['channels'][0]['id'];t=cb.NOW();self.assertEqual(st['epgSuggestion'],'https://example.test/guide.xml')
                guide=f'<tv><channel id="test.channel"><display-name>Test Channel</display-name></channel><programme start="{xt(t+600)}" stop="{xt(t+1800)}" channel="test.channel"><title>Test episode</title><subtitles/></programme></tv>'.encode()
                req('/api/epg/file',guide,raw=True);programmes=json.loads(req(f'/api/guide?start={t}&end={t+3600}'))['programmes'];self.assertEqual(programmes[0]['title'],'Test episode')
                self.assertEqual(json.loads(req('/api/state'))['channels'][0]['guideId'],'test.channel')
                assert json.loads(req('/api/find?q=episode'))['programmes'][0]['title']=='Test episode'
                if shutil.which('ffmpeg'):
                    job=json.loads(req('/api/record',{'channelId':cid,'programmeId':programmes[0]['id']}))['id'];req('/api/stop',{'id':job});self.assertEqual(json.loads(req('/api/state'))['jobs'][0]['status'],'Cancelled')
                req('/api/channel/update',{'id':cid,'name':'Boing Test','mapping':'test.channel'});self.assertEqual(json.loads(req('/api/state'))['channels'][0]['name'],'Boing Test')
            finally: app.shutdown();server.shutdown();server.server_close()


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg and FFprobe required')
class CaptureTests(unittest.TestCase):
    def test_authorized_local_fixture_and_demo(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp); fixture=path/'test.mkv'; srt=path/'test.srt'; srt.write_text('1\n00:00:00,000 --> 00:00:03,000\nSynthetic subtitle test!\n',encoding='utf-8')
            subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','lavfi','-i','testsrc2=size=320x240:rate=25','-f','lavfi','-i','sine=frequency=440','-i',str(srt),'-map','0:v','-map','1:a','-map','2:s','-c:v','libx264','-preset','ultrafast','-c:a','aac','-c:s','srt','-metadata:s:s:0','language=eng','-t','8',str(fixture)],check=True)
            server=ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=tmp)); threading.Thread(target=server.serve_forever,daemon=True).start()
            app=cb.Cablebox(path/'state')
            try:
                app.settings({'paddingBefore':0,'paddingAfter':0});url=f'http://127.0.0.1:{server.server_port}/test.mkv'
                app.import_playlist(f'#EXTM3U\n#EXTINF:-1 tvg-id="local.demo",Local test channel\n{url}')
                c=app.setup()['channels'][0]; cid=c['id']; self.assertEqual(c['match'],'Unmatched')
                inspected=app.inspect_channel({'id':cid})['probe'];self.assertEqual(inspected['height'],240);self.assertEqual(len(inspected['subtitles']),1)
                t=cb.NOW(); raw=f'<tv><channel id="local.demo"><display-name>Local Test Channel</display-name></channel><programme start="{xt(t+2)}" stop="{xt(t+7)}" channel="local.demo"><title>Future sample</title><subtitles/></programme><programme start="{xt(t-12)}" stop="{xt(t-4)}" channel="local.demo"><title>Past sample</title></programme></tv>'.encode(); app.import_guide(raw)
                p=next(x for x in app.data['programmes'] if x['title']=='Future sample');past=next(x for x in app.data['programmes'] if x['title']=='Past sample');self.assertEqual(app.setup()['channels'][0]['guideId'],'local.demo')
                with self.assertRaises(ValueError): app.queue({'channelId':cid,'programmeId':past['id']})
                jid=app.queue({'channelId':cid,'programmeId':p['id'],'keepSubs':True})['id']
                with self.assertRaises(ValueError): app.queue({'channelId':cid,'programmeId':p['id']})
                demo=app.queue({'demo':True,'keepSubs':True})['id']
                stop_at=time.monotonic()+35
                while time.monotonic()<stop_at:
                    jobs={j['id']:j for j in app.setup()['jobs']}
                    if all(jobs[x]['status'] in cb.FINAL for x in (jid,demo)):break
                    time.sleep(.2)
                for x in (jid,demo):
                    j=jobs[x]; self.assertEqual(j['status'],'Completed',j);self.assertGreater(j['bytes'],1000);self.assertTrue(Path(j['path']).is_file());self.assertEqual(len(j['actualProbe']['subtitles']),1)
                self.assertEqual(jobs[jid]['actualProbe']['height'],240);self.assertEqual(jobs[demo]['actualProbe']['height'],720)
                # Check persisted state can be read on restart.
                saved=json.loads(app.file.read_text());self.assertEqual(len(saved['jobs']),2)
            finally: app.shutdown();server.shutdown();server.server_close()


if __name__=='__main__':unittest.main(verbosity=2)
