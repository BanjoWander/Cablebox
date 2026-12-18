"""Broadcast caption post-processing. Never replace a recording without verifying the result."""
import studio
import os, re, subprocess, shutil, tempfile, json
from pathlib import Path
OPTIONS=['Off','Auto','CC1','CC2','CC3','CC4','708-1','708-2','708-3','708-4','708-5','708-6']

def run(args,cwd=None,timeout=900):
    return subprocess.run(args,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

def inspect_cc(path,exe):
    try:
        args=[exe,'-v','error']
        if str(path).startswith(('http://','https://')):args+=['-rw_timeout','5000000']
        r=run(args+['-read_intervals','%+6','-select_streams','v:0','-show_entries','frame_side_data=side_data_type','-of','csv=p=0',str(path)],timeout=14)
        if b'Closed Captions' in r.stdout:return 'A53 captions detected (608 or 708)'
        return 'Scan unavailable' if r.returncode else 'No CC seen in first 6 seconds'
    except Exception:return 'Scan unavailable'

def flags(ch):
    if ch.startswith('708-'):return ['--service',ch[4:]]
    return ['--output-field','1' if ch in ('CC1','CC2') else '2']+(['--cc2'] if ch in ('CC2','CC4') else [])

def timings(text,duration):
    pairs=re.findall(r'(?m)^(\d+:\d\d:\d\d,\d{3}) --> (\d+:\d\d:\d\d,\d{3})',text)
    def sec(v):
        h,m,s=v.replace(',','.').split(':')
        return int(h)*3600+int(m)*60+float(s)
    spans=[(sec(a),sec(b)) for a,b in pairs]
    if not spans:return 0,'Missing timestamps'
    warn=[]
    if any(a>=b or (duration and b>duration+1) for a,b in spans):warn.append('check cue duration or end time')
    if any(b[0]<a[0] for a,b in zip(spans,spans[1:])):warn.append('out-of-order cues')
    return len(spans),', '.join(warn) or 'Cue order and bounds OK'

def process(path,j,s):
    try:return extract(Path(path).resolve(),j,s)
    except Exception as e:return 'Caption processing failed ('+type(e).__name__+'). Original recording retained.'

def extract(path,j,s):
    choice=j.get('cc','Off')
    if choice=='Off' or choice not in OPTIONS:return ''
    ff=shutil.which(s['ffmpeg']);fp=shutil.which(s['ffprobe'])
    cc=shutil.which(s.get('ccextractor','ccextractor'))
    if not ff or not fp:return 'CC extraction needs FFmpeg and FFprobe.'
    if choice not in ('Auto','CC1') and not cc:return choice+' requires CCExtractor. Original recording retained.'
    ff,fp=map(os.path.abspath,(ff,fp))
    meta=json.loads(run([fp,'-v','error','-show_streams','-show_format','-of','json',str(path)],timeout=30).stdout)
    count=sum(x['codec_type']=='subtitle' for x in meta['streams'])
    duration=float(meta['format'].get('duration') or j.get('seconds') or 0)
    with tempfile.TemporaryDirectory(dir=path.parent,prefix='cc-') as tmp:
        folder=Path(tmp); local=folder/('source'+path.suffix)
        try:os.link(path,local)
        except OSError:shutil.copyfile(path,local)
        def collect(ch,backend):
            for f in folder.glob('*.srt'):f.unlink()
            if backend=='CCExtractor':
                args=[os.path.abspath(cc),*flags(ch),'--out=srt','-o','result.srt',local.name]
            else:
                args=[ff,'-v','error','-y','-data_field','0','-f','lavfi','-i','movie='+local.name+'[out0+subcc]','-map','0:s:0','result.srt']
            r=run(args,folder)
            if r.returncode:return None
            for file in sorted(folder.glob('*.srt')):
                text=file.read_text(encoding='utf-8-sig',errors='replace')
                n,check=timings(text,duration)
                if n:return text,n,check
        for ch in (['CC1','708-1'] if choice=='Auto' else [choice]):
            for backend in (['CCExtractor'] if cc else [])+(['FFmpeg'] if ch=='CC1' else []):
                result=collect(ch,backend)
                if not result:continue
                text,n,check=result
                label=ch if backend=='CCExtractor' else '608-field1'
                side=path.with_suffix('.'+label+'.eng.srt')
                side.write_text(studio.cleanup(text),encoding='utf-8-sig')
                summary=f'{backend} {label}, {n} cues. {check}. '
                if path.suffix.lower()!='.mkv' or check!='Cue order and bounds OK':return summary+'SRT saved alongside the video.'
                out=folder/'checked.mkv'
                r=run([ff,'-v','error','-i',str(path),'-i',str(side),'-map','0','-map','1:s:0','-c','copy','-metadata:s:s:'+str(count),'language=eng','-metadata:s:s:'+str(count),'title=English ('+label+')',str(out)])
                if r.returncode:return summary+'Mux failed. SRT and original retained.'
                verify=json.loads(run([fp,'-v','error','-show_streams','-show_format','-of','json',str(out)]).stdout)
                subs=[x for x in verify['streams'] if x['codec_type']=='subtitle']
                if len(subs)!=count+1 or subs[-1].get('tags',{}).get('language')!='eng' or len(verify['streams'])!=len(meta['streams'])+1 or abs(float(verify['format']['duration'])-duration)>1.5:return summary+'Mux check failed. Original retained.'
                os.replace(out,path)
                return summary+'English track and SRT saved.'
    return 'No usable captions extracted. '+('Install CCExtractor for precise CC selection and digital 708 services.' if not cc else 'Check the selected service and source.')
