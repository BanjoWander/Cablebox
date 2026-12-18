"""Collect clear HLS WebVTT renditions alongside a recording."""
import re, threading, urllib.request, urllib.parse, subprocess, tempfile, os
from pathlib import Path

def read(url):
    if urllib.parse.urlsplit(url).scheme not in ('http','https'): raise ValueError()
    with urllib.request.urlopen(url,timeout=4) as r:
        data=r.read(2000000)
        if len(data)==2000000: raise ValueError()
        return data.decode('utf-8-sig').replace('\r',''),r.geturl()

def renditions(url):
    text,base=read(url)
    tracks=[]
    for line in text.splitlines():
        if line.startswith('#EXT-X-MEDIA:') and 'TYPE=SUBTITLES' in line:
            a=dict(re.findall(r'([A-Z-]+)="([^"]*)"',line))
            if a.get('URI'):
                tracks.append((a.get('LANGUAGE','und'),urllib.parse.urljoin(base,a['URI'])))
    return list(dict.fromkeys(tracks))[:6]

def seconds(x):
    v=0
    for part in x.split(':'): v=v*60+float(part)
    return v

def stamp(t):
    ms=round(t*1000)
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'

def parse(text):
    m=re.search(r'X-TIMESTAMP-MAP=.*?LOCAL:([\d:.]+).*?MPEGTS:(\d+)',text)
    offset=int(m[2])/90000-seconds(m[1]) if m else None
    for block in re.split(r'\n\s*\n',text.strip()):
        match=re.search(r'(?m)^([\d:.]+)\s+-->\s+([\d:.]+)[^\n]*\n([\s\S]+)',block)
        if match: yield seconds(match[1]),seconds(match[2]),match[3].strip(),offset

class Capture:
    def __init__(self,url):
        self.done=threading.Event()
        self.tracks={}
        self.warning=''
        self.thread=threading.Thread(target=self.collect,args=(url,),daemon=True)
        self.thread.start()
    def collect(self,url):
        try:
            tracks=renditions(url)
            seen=set()
            while tracks:
                ended=True
                for lang,uri in tracks:
                    cues=self.tracks.setdefault((lang,uri),set())
                    try:
                        pl,base=read(uri)
                        if '#EXT-X-KEY:' in pl: continue
                        if '#EXT-X-ENDLIST' not in pl: ended=False
                        lines=[l.strip() for l in pl.splitlines() if l.strip() and not l.startswith('#')]
                        for line in lines:
                            seg=urllib.parse.urljoin(base,line)
                            if (uri,seg) in seen: continue
                            if self.done.is_set() and len(lines)>60: return
                            vtt,_=read(seg)
                            cues.update(parse(vtt))
                            seen.add((uri,seg))
                    except Exception: self.warning='Some caption segments were unavailable.'
                if ended or self.done.wait(1.5): break
        except Exception: self.warning='Could not inspect separate HLS captions.'
    def finish(self,path,j,s):
        self.done.set()
        self.thread.join(6)
        if self.thread.is_alive(): return 'Caption collection timed out.'
        if not self.tracks: return self.warning
        duration=j['seconds']
        try:
            pts=getattr(self,"origin",None)
            files=[]
            for (lang,uri),cues in self.tracks.items():
                lines=[]
                for a,b,body,offset in sorted(cues,key=lambda x:x[0]):
                    if offset is not None:
                        if pts is None:
                            pts=float(subprocess.check_output([s['ffprobe'],'-v','error','-select_streams','v:0','-show_entries','stream=start_time','-of','csv=p=0',str(path)],timeout=10).splitlines()[0])
                        delta=offset-pts
                        wrap=2**33/90000
                        delta-=round(delta/wrap)*wrap
                        a+=delta;b+=delta
                    a=max(0,a);b=min(b,duration)
                    if b>a: lines.append(f'{len(lines)+1}\n{stamp(a)} --> {stamp(b)}\n{body}\n')
                if lines:
                    lang=re.sub('[^a-z]','',lang.lower())[:3] or 'und'
                    lang={'en':'eng','nl':'nld','es':'spa','fr':'fra','de':'deu'}.get(lang,lang)
                    f=path.with_suffix(f'.{len(files)+1}.{lang}.srt')
                    f.write_text('\n'.join(lines),encoding='utf-8')
                    files.append((lang,f))
            if not files: return 'No usable WebVTT cues in the recorded interval.'
            if j['container']=='ts': return 'WebVTT saved as adjacent SRT files.'
            tmp=path.with_suffix('.mux.mkv')
            cmd=[s['ffmpeg'],'-y','-loglevel','error','-i',str(path)]
            for lang,f in files: cmd+=['-i',str(f)]
            cmd+=['-map','0']
            for i in range(len(files)):cmd+=['-map',str(i+1)+':s']
            count=int(len(subprocess.check_output([s['ffprobe'],'-v','error','-select_streams','s','-show_entries','stream=index','-of','csv=p=0',str(path)],timeout=10).splitlines()))
            for i,(lang,f) in enumerate(files): cmd+=['-metadata:s:s:'+str(count+i),'language='+lang]
            cmd+=['-c','copy',str(tmp)]
            try:
                subprocess.run(cmd,check=True,timeout=300,stderr=subprocess.DEVNULL)
                if tmp.stat().st_size>0: os.replace(tmp,path)
            finally: tmp.unlink(missing_ok=True)
            return f'Added {len(files)} WebVTT track(s). SRT copies saved. '+self.warning
        except Exception: return 'Caption processing incomplete. Original capture retained.'
