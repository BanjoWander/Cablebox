"""Non-destructive exports from completed Cablebox jobs."""
import smartcuts, os, extras
import base64, json, math, re, subprocess, tempfile, threading, uuid
from pathlib import Path
from fractions import Fraction

gate=threading.Lock()
active_exports={}
export_lock=threading.Lock()

def encode(args,event,duration,report,base=0,weight=100):
    import time
    with tempfile.TemporaryFile() as logs:
        proc=subprocess.Popen([args[0],'-progress','pipe:1','-nostats',*args[1:]],stdout=subprocess.PIPE,stderr=logs)
        def monitor():
            while proc.poll() is None:
                if event.wait(.3):
                    if proc.poll() is None:proc.kill()
                    return
        watcher=threading.Thread(target=monitor,daemon=True)
        watcher.start()
        last=0
        try:
            for line in proc.stdout:
                if line.startswith(b'out_time_us=') and time.monotonic()-last>1:
                    try:seconds=int(line.split(b'=')[1])/1000000
                    except ValueError:continue
                    report(exportProgress=max(base,min(99,int(base+weight*seconds/duration))))
                    last=time.monotonic()
            code=proc.wait()
            if event.is_set():raise InterruptedError('Export stopped. Archive unchanged.')
            if code:
                logs.seek(0)
                raise ValueError(logs.read().decode(errors='replace')[-420:] or 'Encoding failed.')
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
            proc.stdout.close()
            watcher.join(1)

def cleanup(text):
    text=re.sub(r'\{[^{}]*\\(?:an?\d|pos\(|move\()[^{}]*\}', '',text,flags=re.I)
    return re.sub(r'</?font\b[^>]*>','',text,flags=re.I)

def stamp(ms):
    s,m=divmod(ms,1000)
    return f'{s//3600:02}:{s//60%60:02}:{s%60:02},{m:03}'

def retime(text,ranges):
    cues=[]
    for block in re.split(r'\n\s*\n',cleanup(text.replace('\r','')).strip()):
        lines=block.splitlines()
        for i,line in enumerate(lines):
            if '-->' not in line: continue
            nums=list(map(int,re.findall(r'\d+',line)))
            if len(nums)<8: break
            def ms(h,m,s,t):return ((h*60+m)*60+s)*1000+t
            cues.append((ms(*nums[:4]),ms(*nums[4:8]),'\n'.join(lines[i+1:]).strip()))
            break
    out=[]; offset=0
    for a,b in ranges:
        a,b=round(a*1000),round(b*1000)
        for start,end,body in cues:
            x,y=max(a,start),min(b,end)
            if x<y and body:
                out.append(f'{len(out)+1}\n{stamp(offset+x-a)} --> {stamp(offset+y-a)}\n{body}\n\n')
        offset+=b-a
    return ''.join(out)

def run(args,timeout=60):
    r=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
    if r.returncode:raise ValueError(r.stderr.decode(errors='replace')[-420:] or 'Media operation failed.')
    return r.stdout

def inspect(path,s):
    data=json.loads(run([s['ffprobe'],'-v','error','-show_format','-show_streams','-of','json',str(path)]))
    streams=data['streams']
    video=next((v for v in streams if v['codec_type']=='video'),None)
    if not video:raise ValueError('No video found.')
    rate=video.get('avg_frame_rate','0/0')
    if rate in ('0/0','0/1'):rate=video.get('r_frame_rate','25/1')
    tracks=[dict(index=t['index'],label=' · '.join([str(t['index']),t.get('tags',{}).get('language','und'),t.get('tags',{}).get('title') or t['codec_name']])) for t in streams if t['codec_name'] in ('subrip','ass','webvtt','mov_text')]
    return dict(duration=float(data['format']['duration']),fps=float(Fraction(rate)),tracks=tracks,audio=any(t['codec_type']=='audio' for t in streams))

def request(app,b):
    with app.lock:
        j=next((i for i in app.data['jobs'] if i['id']==b['id'] and i['status']=='Completed'),None)
        if not j:raise ValueError('Choose a completed recording.')
        s=app.data['settings'].copy()
    if b['op']=='cancel':
        with export_lock:
            event=active_exports.get(j['id'])
            if not event:raise ValueError('This export already finished.')
            event.set()
        return dict(message='Stopping export…')
    path=Path(j['path'])
    if not path.is_file():raise ValueError('Archive missing. Check the drive.')
    if b['op']=='frame':
        t=float(b['time'])
        if not 0<=t<864000:raise ValueError('Invalid time')
        raw=run([s['ffmpeg'],'-v','error','-ss',str(t),'-i',str(path),'-frames:v','1','-vf','scale=768:-2','-f','image2pipe','-c:v','mjpeg','pipe:1'])
        return dict(image=base64.b64encode(raw).decode())
    meta=inspect(path,s)
    cid=j.get('channelId',j['id'])
    profile=app.data.get('logos',{}).get(cid,{})
    match=app.data.get('metadata',{}).get(j.get('programmeId') or j['id'],{})
    dest=Path(s['exportDir']) if s.get('exportDir') else path.parent/'Encodes'
    if b['op']=='info':
        return dict(meta,freeBytes=extras.free(dest),corner=profile.get('corner','br' if 'boomerang' in j.get('channel','').lower() else 'auto'),trained=bool(profile),sourceBytes=path.stat().st_size)
    if b['op'] in ('learn','forget'):
        group=extras.learn(run,path,s,b.get('corner'),float(b['time']),meta['duration']) if b['op']=='learn' else None
        with app.lock:
            logos=app.data.setdefault('logos',{})
            if group:logos[cid]=group
            else:logos.pop(cid,None)
            app.save()
        return dict(message='Saved logo pattern for this channel.' if group else 'Removed logo pattern.')
    if b['op']=='scan':
        corner=b.get('corner','auto')
        ref=profile.get('anchors') if corner==profile.get('corner') else None
        result=smartcuts.scan(path,s,meta,corner,ref)
        return dict(result,trained=bool(ref))
    mode=b['mode']
    if mode not in ('remux','libx264','h264_nvenc','hevc_nvenc'):raise ValueError('Unknown profile.')
    d=meta['duration']
    ranges=[[0,d]] if mode=='remux' else sorted((float(a),float(z)) for a,z in b['ranges'])
    if not 1<=len(ranges)<=32 or any(not 0<=a<z<=d+.001 or z-a<.1 or (i and a<ranges[i-1][1]) for i,(a,z) in enumerate(ranges)):
        raise ValueError('Keep 1–32 non-overlapping sections of at least 0.1 seconds.')
    target=float(b.get('mib',0)) if mode!='remux' else 0
    bitrate=smartcuts.rate(target,sum(z-a for a,z in ranges),meta['audio']) if target else 0
    track=int(b.get('track',-1))
    if track!=-1 and track not in [t['index'] for t in meta['tracks']]:raise ValueError('Invalid subtitle track.')
    lang=next((x['label'].split(' · ')[1] for x in meta['tracks'] if x['index']==track),'und')
    if not re.fullmatch('[a-z]{3}',lang):lang='und'
    available=extras.free(dest)
    if target and available is not None and target*1048576>available:raise ValueError('Not enough space in the export folder for this target.')
    if not gate.acquire(False):raise ValueError('Another export is running.')
    event=threading.Event()
    with export_lock:active_exports[j['id']]=event
    duration=sum(z-a for a,z in ranges)
    def update(**kw):
        with app.lock:j.update(kw);app.save()
    def worker():
        try:
            dest=Path(s['exportDir']) if s.get('exportDir') else path.parent/'Encodes'
            dest.mkdir(parents=True,exist_ok=True)
            label=export_label(b.get('name') or path.stem)
            with tempfile.TemporaryDirectory(dir=dest) as tmp:
                temp=Path(tmp)/'video.mkv'
                ff=[s['ffmpeg'],'-nostdin','-v','error','-i',str(path)]
                args=ff.copy()
                if mode=='remux':
                    args+=['-map','0','-c','copy','-cues_to_front','1']
                else:
                    sub=''
                    if track>=0:
                        sub=retime(run(ff+['-map',f'0:{track}','-f','srt','pipe:1'],300).decode('utf-8-sig'),ranges)
                        if sub:
                            side=Path(tmp)/'clean.srt';side.write_text(sub,encoding='utf8')
                            args+=['-i',str(side)]
                    graph=[]; parts=''
                    for i,(a,z) in enumerate(ranges):
                        graph.append(f'[0:v:0]trim=start={a}:end={z},setpts=PTS-STARTPTS[v{i}]')
                        parts+=f'[v{i}]'
                        if meta['audio']:
                            graph.append(f'[0:a:0]aresample=async=1:first_pts=0,atrim=start={a}:end={z},asetpts=PTS-STARTPTS[a{i}]')
                            parts+=f'[a{i}]'
                    graph.append(parts+f"concat=n={len(ranges)}:v=1:a={int(meta['audio'])}[video]"+('[audio]' if meta['audio'] else ''))
                    args+=['-filter_complex',';'.join(graph),'-map','[video]']
                    if meta['audio']:args+=['-map','[audio]','-c:a','aac','-ar','48000','-ac','2','-b:a','160k']
                    if sub:args+=['-map','1:s:0','-c:s','srt','-metadata:s:s:0','title=Clean captions','-metadata:s:s:0','language='+lang]
                    args+=['-map_chapters','-1','-c:v',mode,'-force_key_frames','expr:gte(t,n_forced*2)','-pix_fmt','yuv420p']
                    if not bitrate:
                        args+=['-preset','fast','-crf','18'] if mode=='libx264' else ['-preset','p4','-cq','19','-b:v','0']
                    elif mode=='libx264':
                        args+=['-preset','fast','-b:v',str(bitrate)+'k','-passlogfile',str(Path(tmp)/'stats')]
                        update(exportMessage='Pass 1 of 2 · analysing kept sections')
                        encode(args+['-pass','1','-f','matroska','-y',os.devnull],event,duration,update,0,50)
                        args+=['-pass','2']
                        update(exportMessage='Pass 2 of 2 · encoding copy')
                    else:
                        args+=['-preset','p4','-rc','vbr','-b:v',str(bitrate)+'k','-maxrate',str(2*bitrate)+'k','-bufsize',str(4*bitrate)+'k']
                        update(exportMessage='NVENC · aiming for '+str(bitrate)+' kb/s')
                two=bool(bitrate and mode=='libx264')
                encode(args+[str(temp)],event,duration,update,50 if two else 0,50 if two else 100)
                check=inspect(temp,s)
                if abs(check['duration']-sum(z-a for a,z in ranges))>1 or check['audio']!=meta['audio'] or (mode!='remux' and sub and not check['tracks']):
                    raise ValueError('Output failed duration or track check.')
                files=[]
                if b.get('bundle') and mode!='remux':
                    extras.bundle(temp,j,match,ranges,sub,lang)
                    files=[f for f in Path(tmp).glob('video.*') if f!=temp]
                with export_lock:
                    if event.is_set():raise InterruptedError('Export stopped. Archive unchanged.')
                    active_exports.pop(j['id'],None)
                out=publish_copy(dest,label,[temp]+files)
                update(exportStatus='Ready',exportProgress=100,exportHistory=(j.get('exportHistory',[])+[dict(path=str(out),size=out.stat().st_size,mode=mode,extras=len(files))])[-30:],exportPath=str(out),exportMessage=f'{out.stat().st_size/1048576:.1f} MiB · '+out.name)
        except InterruptedError as e:update(exportStatus='Stopped',exportMessage=str(e))
        except Exception as e:update(exportStatus='Failed',exportMessage=str(e)[:500])
        finally:
            with export_lock:active_exports.pop(j['id'],None)
            gate.release()
    update(exportStatus='Exporting',exportProgress=0,exportMessage='Keep Cablebox running. Original retained.')
    threading.Thread(target=worker,daemon=False).start()
    return dict(message='Export started. Follow it in Recordings.')

def export_label(raw):
    name=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',str(raw)).strip(' .')
    name=re.sub(r'(?i)(?:\.mkv)+$','',name).rstrip(' .') or 'Recording'
    if re.match(r'(?i)^(?:con|prn|aux|nul|com[1-9]|lpt[1-9]) *(?:\.|$)',name):
        name='_'+name
    return name.encode()[:190].decode(errors='ignore').rstrip(' .')

def publish_copy(dest,label,files):
    # Reserve every destination exclusively before moving the validated export.
    for i in range(1,10001):
        stem=label if i==1 else f'{label} ({i})'
        targets=[dest/(stem+f.name[5:]) for f in files]
        reserved=[]
        try:
            for target in targets:
                try:
                    with target.open('xb'): pass
                except FileExistsError: break
                reserved.append(target)
            else:
                for f,target in zip(files,targets):os.replace(f,target)
                reserved.clear()
                return targets[0]
        finally:
            for target in reserved:target.unlink(missing_ok=True)
    raise ValueError('Choose another export name.')
