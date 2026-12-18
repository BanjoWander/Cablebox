#!/usr/bin/env python3
"""Project Cablebox: local, user-supplied IPTV and XMLTV recorder."""
import argparse
import captions, broadcast, studio, tmdb
import datetime as dt
import gzip
import hashlib
import io
import json
import mimetypes
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAX_IMPORT = 45 * 1024 * 1024
MAX_XML = 120 * 1024 * 1024
TOKEN = secrets.token_urlsafe(32)
NOW = lambda: int(time.time())
ACTIVE = {'Recording', 'Starting', 'Stopping'}
FINAL = {'Completed', 'Partial', 'Failed', 'Cancelled', 'Missed', 'Interrupted'}


def ident(*args):
    return hashlib.sha256('|'.join(map(str, args)).encode()).hexdigest()[:20]


def clean(s, n=500):
    return str(s or '').strip()[:n]


def norm(s):
    return ''.join(c for c in clean(s).casefold() if c.isalnum())


def stream_url(s):
    s = clean(s, 8192)
    # Some copied chat links use backslashes as URL separators.
    if re.match(r'^https?:[\\/]+',s,re.I):
        s=re.sub(r'^(https?):[\\/]+',r'\1://',s,flags=re.I).replace('\\','/')
    p = urllib.parse.urlsplit(s)
    if p.scheme.lower() not in ('http', 'https') or not p.hostname or any(c in s for c in '\r\n\x00'):
        raise ValueError('Enter an HTTP or HTTPS stream URL.')
    return s


def source_label(url):
    return urllib.parse.urlsplit(url).hostname or 'Local source'


def split_extinf(s):
    quote = None
    for i, c in enumerate(s):
        if c in ('"', "'"):
            if quote is None: quote = c
            elif quote == c: quote = None
        if c == ',' and quote is None:
            return s[:i], s[i+1:]
    return s, ''


def parse_m3u(raw, base=''):
    text = raw.decode('utf-8-sig', errors='replace') if isinstance(raw, bytes) else raw
    if '#EXT-X-STREAM-INF' in text or '#EXT-X-TARGETDURATION' in text:
        raise ValueError('This is a single HLS stream, not a channel playlist. Use Add single channel.')
    channels, meta, title = [], {}, ''
    for line in text.splitlines():
        line = line.strip()
        if not line: continue
        if line.startswith('#EXTINF:'):
            head, title = split_extinf(line)
            meta = {k.lower(): (a or b or c) for k, a, b, c in re.findall(r'([\w-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s,]+))', head)}
        elif not line.startswith('#'):
            try: url = stream_url(urllib.parse.urljoin(base, line) if base else line)
            except ValueError: meta, title = {}, ''; continue
            name = clean(title or meta.get('tvg-name') or source_label(url), 120)
            channels.append({'id':ident('stream',url), 'name':name, 'tvg':clean(meta.get('tvg-id'),200),
                             'tvgName':clean(meta.get('tvg-name'),120), 'group':clean(meta.get('group-title') or 'Other',80),
                             'url':url, 'mapping':None, 'probe':None})
            meta, title = {}, ''
            if len(channels) >= 5000: break
    if not channels: raise ValueError('No HTTP(S) channels found in this playlist.')
    return list({c['id']:c for c in channels}.values())


def parse_inventory(raw):
    """Import the channel/endpoint columns of a local Cablebox inventory workbook."""
    ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(i.file_size for i in z.infolist())>MAX_XML: raise ValueError('Workbook is too large.')
        shared=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            shared=[''.join(t.text or '' for t in s.findall('.//s:t',ns)) for s in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si',ns)]
        sheet_names=[n for n in z.namelist() if re.fullmatch(r'xl/worksheets/sheet\d+\.xml',n)]
        channels=[]
        for sheet in sheet_names:
            root=ET.fromstring(z.read(sheet)); columns=None
            for row in root.findall('.//s:row',ns):
                cells={}
                for cell in row.findall('s:c',ns):
                    col=re.sub(r'\d','',cell.get('r','')); value=cell.findtext('s:v',default='',namespaces=ns)
                    if cell.get('t')=='s' and value.isdigit() and int(value)<len(shared): value=shared[int(value)]
                    elif cell.get('t')=='inlineStr': value=''.join(t.text or '' for t in cell.findall('.//s:t',ns))
                    cells[col]=value
                if columns is None:
                    name_col=next((k for k,v in cells.items() if norm(v) in ('channelfeed','channel','channelname')),None)
                    url_col=next((k for k,v in cells.items() if norm(v) in ('submittedendpointunverified','streamurl','url','endpoint')),None)
                    group_col=next((k for k,v in cells.items() if norm(v) in ('regionlanguage','group','region')),None)
                    if name_col and url_col: columns=(name_col,url_col,group_col)
                    continue
                name_col,url_col,group_col=columns
                name=clean(cells.get(name_col),120)
                if not name: continue
                try: url=stream_url(cells.get(url_col))
                except ValueError: continue
                if name=='Unidentified IPTV' and cells.get(group_col)=='Spanish' and source_label(url)=='digisat.ddns.net': name='Boing'
                channels.append({'id':ident('stream',url),'name':name,'tvg':'','tvgName':'','group':clean(cells.get(group_col) or 'Other',80),'url':url,'mapping':None,'probe':None})
        if not channels: raise ValueError('No valid channel and HTTP(S) URL columns found in the workbook.')
        return list({c['id']:c for c in channels[:5000]}.values())


def xml_time(s):
    m = re.match(r'^\s*(\d{14}|\d{12}|\d{8})\s*([+-]\d{4}|Z|UTC)?', s or '')
    if not m: raise ValueError('Invalid XMLTV timestamp')
    x, zone = m.groups()
    fmt = {14:'%Y%m%d%H%M%S',12:'%Y%m%d%H%M',8:'%Y%m%d'}[len(x)]
    value = dt.datetime.strptime(x,fmt)
    tz = dt.timezone.utc
    if zone and zone not in ('Z','UTC'):
        off = dt.timedelta(hours=int(zone[1:3]), minutes=int(zone[3:5]))
        tz = dt.timezone(off if zone[0]=='+' else -off)
    return int(value.replace(tzinfo=tz).timestamp())


def xml_items(raw, wanted):
    source=io.BytesIO(raw)
    if raw[:2]==bytes([31,139]): source=gzip.GzipFile(fileobj=source)
    parser=ET.XMLPullParser(events=('start','end'))
    total=0; depth=0; tail=b''
    while True:
        chunk=source.read(65536)
        if not chunk:break
        total+=len(chunk)
        if total>512*1024*1024: raise ValueError('Guide exceeds 512 MiB expanded.')
        if b'<!ENTITY' in (tail+chunk).upper():raise ValueError('XML entities are not supported.')
        tail=chunk[-16:]
        parser.feed(chunk)
        for event,elem in parser.read_events():
            if event=='start':
                depth+=1
                if depth==1:
                    root=elem
                    if elem.tag!='tv':raise ValueError('Expected XMLTV.')
            else:
                if depth==2:
                    if elem.tag==wanted:yield elem
                    root.remove(elem)
                    elem.clear()
                depth-=1
    parser.close()

def parse_xmltv(raw, selection=''):
    channels={}
    keys={norm(x) for x in selection.split(',') if norm(x)}
    for ch in xml_items(raw,'channel'):
        cid=clean(ch.get('id'),200)
        names=[clean(n.text,120) for n in ch.findall('display-name') if clean(n.text)]
        if cid and (not keys or norm(cid) in keys or any(norm(n) in keys for n in names)):
            channels[cid]={'id':cid,'name':names[0] if names else cid,'aliases':names}
    programmes=[]
    cutoff,horizon=NOW()-3*86400,NOW()+21*86400
    for p in xml_items(raw,'programme'):
        if keys and p.get('channel') not in channels and norm(p.get('channel')) not in keys:continue
        try: start, stop = xml_time(p.get('start')), xml_time(p.get('stop'))
        except (ValueError,TypeError): continue
        if stop<=start or stop<cutoff or start>horizon: continue
        cid = clean(p.get('channel'),200)
        if not cid: continue
        title = clean(p.findtext('title') or 'Untitled programme',160)
        episode = ''
        for num in p.findall('episode-num'):
            v = clean(num.text,100)
            if num.get('system') == 'xmltv_ns':
                m = re.match(r'\s*(\d+)(?:/\d+)?\s*\.\s*(\d+)',v)
                if m: episode = f'S{int(m[1])+1:02d}E{int(m[2])+1:02d}'
            elif not episode: episode = v
        if cid not in channels: channels[cid]={'id':cid,'name':cid,'aliases':[]}
        programmes.append({'id':ident(cid,start,stop,title),'channel':cid,'start':start,'end':stop,'title':title,
                           'episode':episode,'subtitle':clean(p.findtext('sub-title'),160),'desc':clean(p.findtext('desc'),1800),
                           'category':clean(p.findtext('category'),80),'subtitles':bool(p.findall('subtitles'))})
        if len(programmes)>75000: raise ValueError('Too many programmes. Enter a channel ID in the guide filter.')
    if keys and not programmes:raise ValueError('No current listings match this filter. Check the XMLTV ID or display name. Your previous guide is unchanged.')
    return channels, sorted(programmes,key=lambda p:p['start'])


def match_channel(ch, guide):
    manual = ch.get('mapping')
    if manual is not None:
        return (manual,'Manual') if manual in guide else ('','Unmatched')
    tvg = ch.get('tvg','')
    if not tvg and norm(ch.get('name')) in ('nicktoonsusa','nicktoonsuseast','nicktoonsusaeast') and 'Nicktoons.us2' in guide:
        return 'Nicktoons.us2','US2 name match'
    if tvg in guide: return tvg,'TVG ID'
    same = [g for g in guide if tvg and g.casefold()==tvg.casefold()]
    if len(same)==1: return same[0],'TVG ID'
    keys = {norm(ch.get('name')),norm(ch.get('tvgName'))}-{''}
    same = [gid for gid,g in guide.items() if keys & ({norm(g['name'])}|{norm(x) for x in g.get('aliases',[])})]
    if len(same)==1: return same[0],'Name match'
    return '', 'Ambiguous' if len(same)>1 else 'Unmatched'


def download_source(url):
    url = stream_url(url)
    req = urllib.request.Request(url,headers={'User-Agent':'Project-Cablebox/0.1','Accept':'*/*'})
    with urllib.request.urlopen(req,timeout=18) as res:
        if urllib.parse.urlsplit(res.geturl()).scheme not in ('http','https'): raise ValueError('Unsupported redirect.')
        raw = res.read(MAX_IMPORT+1)
        if len(raw)>MAX_IMPORT: raise ValueError('Source exceeds the 45 MB import limit.')
        return raw,res.geturl()


def filename(s):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',s).strip(' .')[:115] or 'Recording'


def probe(path, executable, live=False):
    cmd=[executable,'-v','error']
    if live: cmd += ['-rw_timeout','5000000','-analyzeduration','3000000','-probesize','3000000']
    cmd += ['-show_streams','-show_format','-of','json',str(path)]
    r=subprocess.run(cmd,capture_output=True,timeout=16 if live else 12,encoding='utf-8',errors='replace')
    if r.returncode: raise ValueError('Could not inspect media. Check the source or FFprobe installation.')
    data=json.loads(r.stdout)
    streams=data.get('streams',[])
    videos=[s for s in streams if s.get('codec_type')=='video' and not s.get('disposition',{}).get('attached_pic')]
    v=max(videos,key=lambda s:(int(s.get('width',0))*int(s.get('height',0)),int(s.get('bit_rate','0') or 0) if str(s.get('bit_rate','0')).isdigit() else 0),default={})
    audios=[s for s in streams if s.get('codec_type')=='audio']
    subs=[s for s in streams if s.get('codec_type')=='subtitle']
    track=lambda s:{'index':s.get('index'),'codec':s.get('codec_name','?'),'language':s.get('tags',{}).get('language','und')}
    return {'width':v.get('width',0),'height':v.get('height',0),'videoIndex':v.get('index'),'codec':v.get('codec_name','?'),
            'fps':v.get('avg_frame_rate','?'),'fieldOrder':v.get('field_order','unknown'),'audio':[track(s) for s in audios],
            'subtitles':[track(s) for s in subs],'bitrate':data.get('format',{}).get('bit_rate',''),'checked':NOW()}


class Cablebox:
    def __init__(self, data_dir):
        self.dir = Path(data_dir).resolve(); self.dir.mkdir(parents=True,exist_ok=True)
        self.file = self.dir/'state.json'
        self.lock=threading.RLock(); self.processes={}; self.stop_events={}; self.workers={}; self.closing=threading.Event()
        self.data={'channels':[],'guideChannels':{},'programmes':[],'jobs':[],'guideUpdated':0,'epgSuggestion':'','settings':{
            'exportDir':"",'recordDir':str(self.dir/'recordings'),'ffmpeg':'ffmpeg','ffprobe':'ffprobe','ccextractor':'ccextractor','paddingBefore':30,'paddingAfter':60,'maxConcurrent':2}}
        if self.file.exists():
            try:
                old=json.loads(self.file.read_text(encoding='utf-8'))
                if not isinstance(old,dict) or any(not isinstance(old.get(k),type(self.data[k])) for k in ('channels','jobs','settings','programmes','guideChannels')):
                    raise ValueError('Unexpected state format')
                self.data.update({k:v for k,v in old.items() if k != 'settings'})
                self.data['settings'].update(old.get('settings',{}))
            except (OSError,ValueError) as error:
                raise RuntimeError(f'Could not load {self.file}. Original kept. Check permissions or restore a valid backup before restarting.') from error
        for j in self.data['jobs']:
            if j.get('exportStatus')=='Exporting':j.update(exportStatus='Interrupted',exportMessage='Restart the export.')
            if j['status'] in ACTIVE or j['status']=='Finalizing': j.update(status='Interrupted',message='App stopped before this recording finished.')
        self.save()
        self.scheduler=threading.Thread(target=self.loop,daemon=True); self.scheduler.start()

    def save(self):
        with self.lock:
            tmp=self.file.with_suffix('.tmp'); tmp.write_text(json.dumps(self.data,ensure_ascii=False),encoding='utf-8'); os.replace(tmp,self.file)

    def readiness(self):
        import tempfile
        with self.lock:
            settings=self.data['settings'].copy()
        folder=Path(settings['recordDir'])
        try:
            if folder == self.dir/"recordings": folder.mkdir(exist_ok=True)
            if not folder.is_dir():
                return dict(ok=False,message='Choose an existing recording folder in Settings.')
            with tempfile.TemporaryFile(dir=folder) as check:
                check.write(b'1')
                check.flush()
            free=shutil.disk_usage(folder).free
            return dict(ok=free>0,message=f'Recording folder writable · {free/1073741824:.1f} GiB free')
        except OSError:
            return dict(ok=False,message='Cannot write to the recording folder. Check drive access and permissions.')

    def setup(self):
        with self.lock:
            d=self.data; demo=not d['channels']
            channels=[]
            for c in d['channels']:
                gid,method=match_channel(c,d['guideChannels']); safe={k:v for k,v in c.items() if k!='url'}
                channels.append(dict(safe,guideId=gid,match=method,source=source_label(c['url']),demo=False))
            if demo: channels=demo_channels()
            jobs=[{k:v for k,v in j.items() if k not in ('url','videoIndex')} for j in d['jobs']]
            jobs.sort(key=lambda j:j['created'],reverse=True)
            return {'tmdbReady':bool(tmdb.token(self)),'metadata':d.get('metadata',{}).copy(),'channels':channels,'guideChannels':list(d['guideChannels'].values()),'guideUpdated':d['guideUpdated'],'guideFilter':d.get('guideFilter',''),'epgSuggestion':d.get('epgSuggestion',''),
                    'settings':d['settings'].copy(),'jobs':jobs,'demo':demo,'now':NOW(),
                    'ccAvailable':bool(shutil.which(d['settings']['ccextractor'])),'ffmpegAvailable':bool(shutil.which(d['settings']['ffmpeg'])),'ffprobeAvailable':bool(shutil.which(d['settings']['ffprobe']))}

    def guide(self,start,end):
        if end<=start or end-start>86400: raise ValueError('Choose a guide window of at most 24 hours.')
        with self.lock:
            if not self.data['channels']: return demo_programmes(start,end)
            return [p for p in self.data['programmes'] if p['start']<end and p['end']>start]

    def import_playlist(self,raw,base=''):
        inventory=isinstance(raw,bytes) and raw[:4]==b'PK\x03\x04'
        cs=parse_inventory(raw) if inventory else parse_m3u(raw,base)
        suggestion=''
        if not inventory:
            head=(raw.decode('utf-8-sig',errors='replace') if isinstance(raw,bytes) else raw).splitlines()[0:1]
            m=re.search(r'(?:x-tvg-url|url-tvg)\s*=\s*["\']([^"\']+)["\']',head[0],re.I) if head else None
            if m:
                try: suggestion=stream_url(urllib.parse.urljoin(base,m[1].split(',')[0].strip()))
                except ValueError: pass
        with self.lock:
            known={c['id'] for c in self.data['channels']}; new=[c for c in cs if c['id'] not in known]
            self.data['channels']+=new
            if suggestion: self.data['epgSuggestion']=suggestion
            self.save()
        return {'message':f'Imported {len(new)} new channels. {len(cs)-len(new)} duplicates skipped.'+(' XMLTV URL detected.' if suggestion else '')}

    def import_guide(self,raw,selection=''):
        try: channels,programmes=parse_xmltv(raw,selection)
        except (ET.ParseError,gzip.BadGzipFile,EOFError) as e:raise ValueError('Invalid or incomplete XMLTV file.') from e
        with self.lock:
            self.data.update(guideFilter=selection,guideChannels=channels,programmes=programmes,guideUpdated=NOW()); self.save()
        return {'message':f'Guide imported: {len(channels)} channel IDs, {len(programmes)} programmes.'}

    def channel(self,cid):
        c=next((c for c in self.data['channels'] if c['id']==cid),None)
        if c is None: raise ValueError('Channel not found.')
        return c

    def add_channel(self,b):
        url=stream_url(b.get('url')); name=clean(b.get('name'),120)
        if not name: raise ValueError('Enter a channel name.')
        c={'id':ident('stream',url),'name':name,'tvg':clean(b.get('tvg'),200),'tvgName':'','group':clean(b.get('group') or 'Other',80),'url':url,'mapping':None,'probe':None}
        with self.lock:
            if any(x['id']==c['id'] for x in self.data['channels']): raise ValueError('This URL is already in your channel list.')
            self.data['channels'].append(c); self.save()
        return {'message':f'{name} added.'}

    def update_channel(self,b):
        with self.lock:
            c=self.channel(b.get('id'))
            if 'name' in b:
                if not clean(b['name'],120): raise ValueError('Name cannot be blank.')
                c['name']=clean(b['name'],120)
            if 'mapping' in b:
                g=b['mapping']
                if g not in (None,'') and g not in self.data['guideChannels']: raise ValueError('Guide channel not found.')
                c['mapping']=g
            self.save()
        return {'message':'Channel updated.'}

    def inspect_channel(self,b):
        with self.lock: c=self.channel(b.get('id')).copy(); exe=self.data['settings']['ffprobe']
        result=probe(c['url'],exe,True)
        result['ccScan']=broadcast.inspect_cc(c['url'],exe)
        with self.lock: self.channel(c['id'])['probe']=result; self.save()
        return {'message':'Stream inspection finished. Verify the channel identity visually.', 'probe':result}

    def settings(self,b):
        s=self.data['settings'].copy()
        for k in ('ffmpeg','ffprobe','ccextractor'):
            if k in b:
                value=clean(b[k],1024)
                if not value: raise ValueError(k+' executable cannot be blank.')
                s[k]=value
        if 'exportDir' in b:
            folder=clean(b['exportDir'],1024)
            if folder:
                target=Path(folder).expanduser().resolve()
                target.mkdir(parents=True,exist_ok=True)
                folder=str(target)
            s['exportDir']=folder
        if 'recordDir' in b:
            target=Path(clean(b['recordDir'],1024)).expanduser().resolve(); target.mkdir(parents=True,exist_ok=True); s['recordDir']=str(target)
        for k,lo,hi in [('paddingBefore',0,600),('paddingAfter',0,600),('maxConcurrent',1,5)]:
            if k in b: s[k]=min(hi,max(lo,int(b[k])))
        with self.lock: self.data['settings']=s; self.save()
        return {'message':'Settings saved.'}

    def queue(self,b):
        now=NOW()
        with self.lock:
            s=self.data['settings']; mode=b.get('mode','copy'); container=b.get('container','mkv')
            if mode not in ('copy','nvenc') or container not in ('mkv','ts'): raise ValueError('Invalid recording format.')
            if not shutil.which(s['ffmpeg']): raise ValueError('FFmpeg is missing. Set the executable path in Settings.')
            demo=bool(b.get('demo'))
            cc=b.get('cc','Off') if not demo else 'Off'
            if cc not in broadcast.OPTIONS:raise ValueError('Unknown CC service.')
            if cc!='Off' and mode!='copy':raise ValueError('Choose Original stream for broadcast CC extraction.')
            if cc not in ('Off','CC1','Auto') and not shutil.which(s['ccextractor']):raise ValueError('Install CCExtractor or select Auto for the FFmpeg fallback.')
            if demo:
                c={'name':'Cablebox Demo','url':'','id':'demo','probe':None}; p={'title':'Synthetic colour bars','episode':'','subtitle':'','start':now,'end':now+10}; start=now; end=now+10; mode='copy'; container='mkv'
            else:
                c=self.channel(b.get('channelId')); p=None
                if b.get('programmeId'):
                    gid,_=match_channel(c,self.data['guideChannels'])
                    p=next((p for p in self.data['programmes'] if p['id']==b['programmeId'] and p['channel']==gid),None)
                    if not p: raise ValueError('Programme no longer matches this channel. Refresh the guide.')
                    if p['end']<=now: raise ValueError('This broadcast already ended. A live stream cannot retrieve past episodes.')
                    start=max(now,p['start']-s['paddingBefore']); end=p['end']+s['paddingAfter']
                    if any(j['channelId']==c['id'] and j.get('programmeId')==p['id'] and j['status'] not in {'Cancelled','Failed','Missed','Interrupted','Partial'} for j in self.data['jobs']):
                        raise ValueError('This programme already has a recording job.')
                else:
                    minutes=int(b.get('minutes',30))
                    if not 1<=minutes<=360: raise ValueError('Manual duration must be 1–360 minutes.')
                    p={'title':clean(b.get('title') or c['name']+' recording',160),'episode':'','subtitle':'','start':now,'end':now+minutes*60}; start=now; end=p['end']
            intervals=[(max(start,x['scheduledStart']),min(end,x['scheduledEnd'])) for x in self.data['jobs'] if x['status'] in ACTIVE|{'Scheduled'} and x['scheduledStart']<end and x['scheduledEnd']>start]
            if any(sum(a<=t<b for a,b in intervals)>=s['maxConcurrent'] for t,_ in intervals):
                raise ValueError('Recording limit reached during this time. Cancel an overlap or adjust simultaneous recordings in Settings.')
            j={'id':secrets.token_hex(8),'channelId':c['id'],'channel':c['name'],'url':c['url'],'programmeId':p.get('id'),
               'title':p['title'],'episode':p.get('episode',''),'subtitle':p.get('subtitle',''),'scheduledStart':start,'scheduledEnd':end,
               'description':p.get('desc',''),'programmeStart':p['start'],'programmeEnd':p['end'],'created':now,'status':'Scheduled','mode':mode,'container':container,
               'cc':cc,'keepSubs':bool(b.get('keepSubs',True)),'demo':demo,'path':'','bytes':0,'seconds':0,'message':'Waiting for scheduled start.',
               'videoIndex':(c.get('probe') or {}).get('videoIndex'),'actualProbe':None}
            if p['start']<now-2: j['message']='Starts now; the earlier portion of this broadcast is not available.'
            self.data['jobs'].append(j); self.save()
        return {'message':'Recording scheduled.' if start>now+2 else 'Recording queued.','id':j['id']}

    def stop_job(self,jid):
        with self.lock:
            j=next((j for j in self.data['jobs'] if j['id']==jid),None)
            if not j: raise ValueError('Recording not found.')
            if j['status']=='Scheduled': j.update(status='Cancelled',message='Cancelled before recording began.'); self.save()
            elif j['status'] in ACTIVE:
                j['status']='Stopping'; self.stop_events[jid].set(); proc=self.processes.get(jid)
                if proc and proc.stdin:
                    try: proc.stdin.write(b'q\n'); proc.stdin.flush()
                    except (OSError,ValueError): pass
                self.save()
            else: raise ValueError('This recording is not running or scheduled.')
        return {'message':'Stop requested.'}

    def loop(self):
        while not self.closing.wait(.65):
            with self.lock:
                active=sum(j['status'] in ACTIVE for j in self.data['jobs']); now=NOW(); dirty=False
                for j in sorted(self.data['jobs'],key=lambda j:j['scheduledStart']):
                    if j['status']!='Scheduled': continue
                    if j['scheduledEnd']<=now and not j['demo']:
                        j.update(status='Missed',message='The recording window ended while the app was unavailable or busy.'); dirty=True; continue
                    if j['scheduledStart']<=now and active<self.data['settings']['maxConcurrent']:
                        j.update(status='Starting',message='Preparing recording…'); dirty=True; active+=1
                        self.stop_events[j['id']]=threading.Event()
                        worker=threading.Thread(target=self.run_job,args=(j['id'],),daemon=True); self.workers[j['id']]=worker; worker.start()
                if dirty: self.save()

    def run_job(self,jid):
        with self.lock:
            j=next(j for j in self.data['jobs'] if j['id']==jid); s=self.data['settings'].copy(); stop=self.stop_events[jid]
        path=None; proc=None; subfile=None; collector=None; note=""
        try:
            target=Path(s['recordDir']); target.mkdir(parents=True,exist_ok=True)
            stamp=dt.datetime.fromtimestamp(j['programmeStart']).strftime('%Y-%m-%d_%H-%M')
            path=target/(filename(f"{j['channel']} - {j['title']} {j['episode']}")+f' - {stamp} - {jid[:5]}.{j["container"]}')
            d=max(1,10 if j['demo'] else j['scheduledEnd']-NOW())
            cmd=[s['ffmpeg'],'-hide_banner','-loglevel','warning','-nostats','-progress','pipe:1','-y']
            if j['demo']:
                subfile=self.dir/(jid+'.srt'); subfile.write_text('1\n00:00:00,000 --> 00:00:04,000\nCablebox synthetic subtitle test\n\n2\n00:00:04,500 --> 00:00:09,000\nNo broadcast content included.\n',encoding='utf-8')
                cmd += ['-re','-f','lavfi','-i','testsrc2=size=1280x720:rate=25','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-i',str(subfile),'-map','0:v:0','-map','1:a:0']
                if j['keepSubs']: cmd+=['-map','2:s:0','-c:s','srt','-metadata:s:s:0','language=eng']
                cmd += ['-c:v','libx264','-preset','ultrafast','-crf','22','-c:a','aac']
            else:
                cmd += ['-rw_timeout','15000000','-i',j['url'],'-map',f"0:{j['videoIndex']}?" if j['videoIndex'] is not None else '0:v:0?','-map','0:a?']
                if j['keepSubs']: cmd += ['-map','0:s?']
                cmd += ['-c','copy']
                if j['mode']=='nvenc': cmd += ['-c:v','h264_nvenc','-preset','p4','-cq','21','-b:v','0']
            cmd += ['-t',str(d),str(path)]
            if stop.is_set(): raise InterruptedError('Cancelled before opening the stream.')
            # Keep diagnostics private and avoid leaking URLs/credentials into the UI.
            if not j['demo'] and j['keepSubs'] and '.m3u8' in j['url'].lower():
                collector=captions.Capture(j['url'])
                cmd[cmd.index('warning')]='info'
            logpath=self.dir/(jid+'.log')
            with logpath.open('wb') as log:
                proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                with self.lock:
                    self.processes[jid]=proc; j.update(status='Stopping' if stop.is_set() else 'Recording',path=str(path),started=NOW(),message='Capturing stream.'); self.save()
                if stop.is_set():
                    try: proc.stdin.write(b'q\n'); proc.stdin.flush()
                    except OSError: pass
                def watchdog():
                    # A blocked network read must not leave the recording running forever.
                    deadline=time.monotonic()+d+35; requested=None
                    while proc.poll() is None:
                        if stop.is_set() or self.closing.is_set() or time.monotonic()>deadline:
                            if requested is None:
                                requested=time.monotonic()
                                try: proc.stdin.write(b'q\n'); proc.stdin.flush()
                                except (OSError,ValueError): pass
                            elif time.monotonic()-requested>8:
                                proc.kill(); return
                        time.sleep(.5)
                watch=threading.Thread(target=watchdog,daemon=True); watch.start()
                last=0
                for raw in proc.stdout:
                    line=raw.decode(errors='replace').strip(); key,_,val=line.partition('=')
                    with self.lock:
                        if key=='out_time_us' and val.lstrip('-').isdigit(): j['seconds']=max(0,int(val)/1e6)
                        if key=='total_size' and val.isdigit(): j['bytes']=int(val)
                        if key=='speed': j['speed']=val
                        if key=='progress' and time.time()-last>3: self.save(); last=time.time()
                rc=proc.wait(timeout=10)
            size=path.stat().st_size if path.exists() else 0
            if collector and size and rc==0:
                with logpath.open('rb') as logs:
                    hit=re.search(rb'start: (-?[0-9.]+)',logs.read(131072))
                collector.origin=float(hit[1]) if hit else None
                note=collector.finish(path,j,s)
                size=path.stat().st_size
            if size and rc==0 and j.get('cc','Off')!='Off':
                with self.lock:
                    j.update(status='Finalizing',message='Extracting broadcast captions and checking timing…')
                    self.save()
                note+=' '+broadcast.process(path,j,s)
                size=path.stat().st_size
            actual=None
            if size>0:
                try: actual=probe(path,s['ffprobe'])
                except (ValueError,OSError,subprocess.TimeoutExpired): pass
            with self.lock:
                if stop.is_set(): status='Partial' if size else 'Cancelled'; message='Stopped by user; any saved portion was retained.'
                elif rc!=0: status='Partial' if size else 'Failed'; message='FFmpeg ended with an error. Check source, codec and container compatibility; any output was retained.'
                elif not size: status='Failed'; message='No media was written.'
                elif j['seconds']<d-3 and not j['demo']: status='Partial'; message='Stream ended before the requested recording duration.'
                else: status='Completed'; message='Recording saved.'
                j.update(status=status,message=(message+" "+note).strip(),bytes=size,actualProbe=actual,finished=NOW()); self.save()
        except Exception as e:
            if proc and proc.poll() is None: proc.kill(); proc.wait()
            with self.lock:
                j.update(status='Cancelled' if isinstance(e,InterruptedError) else 'Failed',message='Cancelled before capture.' if isinstance(e,InterruptedError) else 'Recording could not start or finish. Check FFmpeg and the output folder.',finished=NOW()); self.save()
        finally:
            if collector: collector.done.set()
            if subfile: subfile.unlink(missing_ok=True)
            if proc:
                if proc.stdin: proc.stdin.close()
                if proc.stdout: proc.stdout.close()
            with self.lock: self.processes.pop(jid,None); self.stop_events.pop(jid,None); self.workers.pop(jid,None)

    def shutdown(self):
        self.closing.set()
        with self.lock: running=list(self.processes.items()); active=list(self.stop_events); workers=list(self.workers.values())
        for jid in active:
            try: self.stop_job(jid)
            except ValueError: pass
        for _,p in running:
            try: p.wait(timeout=5)
            except subprocess.TimeoutExpired: p.kill()
        for w in workers: w.join(timeout=3)
        self.save()


DEMO_NAMES=[('demo1','Retro Animation','Classic cartoons'),('demo2','Toon Workshop','Animation'),('demo3','Saturday Club','Family'),('demo4','Ink & Paint TV','Animation')]
DEMO_SHOWS=[['Robot Repair Shop','Moonlight Mischief','The Tiny Detectives','Pencil Pals'],['Cloud Station','The Button Factory','Rocket Raccoons','The Animation Hour'],['Saturday Sketches','The Great Bake-Off','Ocean Explorers','The Secret Treehouse'],['Paintbox Stories','The Midnight Garden','Marble Madness','Cartoon Workshop']]


def demo_channels():
    return [{'id':k,'name':n,'group':g,'tvg':'','guideId':k,'match':'Demo','source':'Synthetic demo','demo':True,'probe':None} for k,n,g in DEMO_NAMES]


def demo_programmes(start,end):
    rows=[]
    for i,(cid,_,__) in enumerate(DEMO_NAMES):
        slot=1800; first=(start//slot)*slot
        for t in range(first,end,slot):
            k=(t//slot+i*2)%4; title=DEMO_SHOWS[i][k]
            rows.append({'id':ident(cid,t),'channel':cid,'start':t,'end':t+slot,'title':title,'subtitle':'A new adventure','episode':f'S01E{(t//slot)%12+1:02d}',
                         'desc':'Fictional programme used to demonstrate the Cablebox guide. Real programmes appear after you import an XMLTV guide.', 'category':'Animation','subtitles':True,'demo':True})
    return rows


class Handler(BaseHTTPRequestHandler):
    server_version='Cablebox/1.0-rc.2'
    def end_headers(self):
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"frame-ancestors 'none'; base-uri 'none'; object-src 'none'; script-src 'self'")
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        super().end_headers()
    def log_message(self,*a): pass
    def allowed(self):
        host=self.headers.get('Host','').split(':')[0].lower()
        return host in ('localhost','127.0.0.1')
    def reply(self,obj,code=200):
        raw=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(code); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',len(raw)); self.end_headers(); self.wfile.write(raw)
    def bytes_reply(self,raw,typ):
        self.send_response(200); self.send_header('Content-Type',typ); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',len(raw)); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(raw)
    def body(self):
        length=int(self.headers.get('Content-Length','0'))
        if not 0<=length<=MAX_IMPORT: raise ValueError('Import is too large (45 MB limit).')
        return self.rfile.read(length)
    def do_GET(self):
        if not self.allowed(): return self.reply({'error':'Local host required.'},403)
        u=urllib.parse.urlsplit(self.path); q=urllib.parse.parse_qs(u.query); app=self.server.app
        try:
            if u.path=='/api/find':
                term=q.get('q',[''])[0].strip().casefold()
                with app.lock:
                    pool=app.data['programmes'] if app.data['channels'] else demo_programmes(NOW(),NOW()+86400)
                    channels=app.setup()['channels']
                    names={c['guideId']:c['name'] for c in channels}
                    def normalize(value):
                        return re.sub(r's0*(\d+)\s*e0*(\d+)',r's\1e\2',value.casefold())
                    words=normalize(term).split()
                    followed=set(q.get('show',[]))
                    now=NOW()
                    results=[]
                    for p in pool:
                        if followed and p['title'] not in followed:continue
                        if p['channel'] not in names or p['end']<=now:continue
                        if q.get('live') and p['start']>now:continue
                        hay=normalize(' '.join([names[p['channel']]]+[p.get(k,'') for k in ('title','subtitle','episode','category','desc')]))
                        if all(w in hay for w in words):results.append(p)
                    results.sort(key=lambda p:p['start'])
                    return self.reply({'programmes':results[:250]})
            if u.path=='/api/state': return self.reply(app.setup())
            if u.path=='/api/guide': return self.reply({'programmes':app.guide(int(q['start'][0]),int(q['end'][0]))})
            if u.path=='/api/file':
                jid=q.get('id',[''])[0]
                with app.lock: job=next((j for j in app.data['jobs'] if j['id']==jid and j['status'] in FINAL and j['path']),None)
                if not job or not Path(job['path']).is_file(): return self.reply({'error':'Saved recording not found.'},404)
                file=Path(job['path']); self.send_response(200); self.send_header('Content-Type','application/octet-stream'); self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+urllib.parse.quote(file.name)); self.send_header('Content-Length',str(file.stat().st_size)); self.end_headers()
                with file.open('rb') as f: shutil.copyfileobj(f,self.wfile,1024*1024)
                return
            assets={'/cablebox-icon.svg':'cablebox-icon.svg','/':'index.html','/styles.css':'styles.css','/app.js':'app.js','/studio.js':'studio.js','/metadata.js':'metadata.js'}
            if u.path not in assets: return self.reply({'error':'Not found.'},404)
            raw=(ROOT/'web'/assets[u.path]).read_bytes()
            if u.path=='/': raw=raw.replace(b'__CABLEBOX_TOKEN__',TOKEN.encode())
            return self.bytes_reply(raw,mimetypes.guess_type(assets[u.path])[0] or 'text/plain')
        except (ValueError,KeyError,IndexError) as e: return self.reply({'error':str(e)},400)
        except (BrokenPipeError,ConnectionResetError): return
    def do_POST(self):
        if not self.allowed() or self.headers.get('X-Cablebox-Token')!=TOKEN: return self.reply({'error':'Local session required. Refresh the page.'},403)
        app=self.server.app; path=urllib.parse.urlsplit(self.path).path
        try:
            raw=self.body()
            if path=='/api/playlist/file': result=app.import_playlist(raw)
            elif path=='/api/epg/file': result=app.import_guide(raw,urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('filter',[''])[0])
            else:
                b=json.loads(raw or b'{}')
                if path in ('/api/playlist/url','/api/epg/url'):
                    raw,base=download_source(b['url']); result=app.import_playlist(raw,base) if 'playlist' in path else app.import_guide(raw,clean(b.get('filter'),2048))
                    if 'epg' in path:
                        with app.lock: app.data['epgSuggestion']=stream_url(b['url']); app.save()
                elif path=='/api/channel/add': result=app.add_channel(b)
                elif path=='/api/channel/update': result=app.update_channel(b)
                elif path=='/api/channel/probe': result=app.inspect_channel(b)
                elif path=='/api/channel/remove':
                    with app.lock:
                        c=app.channel(b['id']); app.data['channels'].remove(c); app.save(); result={'message':'Channel removed. Existing recording jobs are unchanged.'}
                elif path=='/api/tmdb': result=tmdb.request(app,b)
                elif path=='/api/readiness': result=app.readiness()
                elif path=='/api/studio': result=studio.request(app,b)
                elif path=='/api/settings': result=app.settings(b)
                elif path=='/api/record': result=app.queue(b)
                elif path=='/api/stop': result=app.stop_job(b['id'])
                else: return self.reply({'error':'Not found.'},404)
            return self.reply(result)
        except (ValueError,KeyError,TypeError,FileNotFoundError,PermissionError,subprocess.TimeoutExpired) as e:
            msg='Operation timed out. Check that the source is reachable.' if isinstance(e,subprocess.TimeoutExpired) else str(e)
            return self.reply({'error':msg},400)
        except Exception:
            return self.reply({'error':'Could not complete the request. Check the URL, network or local file permissions.'},400)


def main():
    p=argparse.ArgumentParser(description='Project Cablebox local recording server')
    p.add_argument('--port',type=int,default=8765); p.add_argument('--data',default=str(ROOT/'data')); p.add_argument('--no-browser',action='store_true'); a=p.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler); server.app=Cablebox(a.data)
    url=f'http://127.0.0.1:{server.server_port}'; print(f'Project Cablebox is running: {url}\nKeep this window open for scheduled recordings.')
    if not a.no_browser: threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.app.shutdown(); server.server_close()


if __name__=='__main__': main()
