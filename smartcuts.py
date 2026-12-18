"""Local signal-based estimates. Only user-approved ranges reach the encoder."""
import safeguards
import tempfile, re, subprocess, threading, math
from bisect import bisect_left

scan_lock=threading.Lock()

def rate(size,seconds,audio):
    if not math.isfinite(size) or not 1<=size<=50000:raise ValueError('Enter 1–50000 MiB.')
    kbps=int(size*8388.608*.985/seconds)-(160 if audio else 0)
    if kbps<150:raise ValueError('Target too small for this duration. Increase MiB.')
    if kbps>100000:raise ValueError('Target too large for this short clip. Reduce MiB or use constant quality.')
    return kbps

def suggestions(log,duration):
    black=[(float(x),float(y)) for x,y in re.findall(r'black_start:([\d.]+) black_end:([\d.]+)',log)]
    silence=[(float(x),float(y)) for x,y in zip(re.findall(r'silence_start: (-?[\d.]+)',log),re.findall(r'silence_end: ([\d.]+)',log))]
    scenes=sorted(float(x) for x in re.findall(r'lavfi.scd.time: ([\d.]+)',log))
    marks=[]
    for a,b in black:
        t=(a+b)/2
        if t<1 or t>duration-1 or b-a>6:continue
        side=bisect_left(scenes,a-.45)
        scene=side<len(scenes) and scenes[side]<=b+.45
        quiet=any(x<=b+.25 and y>=a-.25 and y-x<8 for x,y in silence)
        if quiet or scene or b-a>=.35:marks.append((t,int(scene)+2*int(quiet)))
    pairs=[]
    for i,(a,left) in enumerate(marks):
        for b,right in marks[i+1:]:
            delta=b-a
            if delta>305:break
            if delta<12:continue
            offset=abs(delta-15*round(delta/15))
            if offset>2.2 or left+right<2:continue
            score=left+right+int(offset<.9)+int(delta>=30)
            pairs.append((score,a,b))
    chosen=[]
    for score,a,b in sorted(pairs,key=lambda v:(-v[0],v[2]-v[1])):
        if any(a<y and b>x for x,y,_ in chosen):continue
        chosen.append((a,b,score))
        if len(chosen)>=30:break
    return {'breaks':[dict(start=round(a*1000),end=round(b*1000),strength='Stronger' if score>=6 else 'Possible') for a,b,score in sorted(chosen)],'markers':len(marks)}

def scan(path,settings,meta,corner="auto",reference=None):
    if not scan_lock.acquire(False): raise ValueError('A scan is already running.')
    try:
        cmd=[settings['ffmpeg'],'-nostdin','-hide_banner','-nostats','-filter_threads','1','-i',str(path),'-map','0:v:0','-vf','fps=10,scale=320:-2,blackdetect=d=0.1:pic_th=0.96:pix_th=0.12,scdet=threshold=10']
        audio=[]
        if meta['audio']:audio+=['-map','0:a:0','-af','silencedetect=n=-40dB:d=0.16','-f','null','-']
        # The first -vf may be followed by audio options.
        i=cmd.index('-vf')+1
        cmd[i]+=',fps=2,scale=160:90,format=gray'
        with tempfile.TemporaryFile() as frames:
            r=subprocess.run(cmd+['-threads:v','1','-f','rawvideo','pipe:1']+audio,stdout=frames,stderr=subprocess.PIPE,timeout=3600)
            if r.returncode:raise ValueError('Scan failed. Check FFmpeg blackdetect, scdet and silencedetect support.')
            result=suggestions(r.stderr.decode(errors='replace'),meta['duration'])
            frames.seek(0)
            wide=aspect(frames)
            logos=safeguards.overlay(frames,corner,reference)
        for w in wide:
            hits=[c for c in result['breaks'] if c['start']<w['end'] and c['end']>w['start']]
            if any(abs(c['start']-w['start'])<1500 and abs(c['end']-w['end'])<1500 for c in hits):
                w['strength']='Widescreen + break cues'
            result['breaks']=[c for c in result['breaks'] if c not in hits]+[w]
        result['breaks']=sorted(result['breaks'],key=lambda x:x['start'])[:30]
        cues,source=safeguards.read_cues(path,settings,meta) if 'tracks' in meta else ([], 'No readable captions')
        return safeguards.review(result,cues,logos,meta['duration'],source)
    finally:scan_lock.release()

def aspect(stream):
    # Sample upper side regions to avoid station logos and bottom captions.
    runs=[]
    for n,frame in enumerate(iter(lambda:stream.read(14400),b'')):
        if len(frame)!=14400:break
        def lit(x,y):
            strip=b''.join(frame[row*160+x:row*160+y] for row in range(12,66,3))
            return sum(p>24 for p in strip)/len(strip)
        if lit(35,125)<.08:continue
        left,right=lit(3,17),lit(143,157)
        kind='bar' if max(left,right)<.035 else 'wide' if min(left,right)>.13 else None
        if not kind:continue
        if runs and runs[-1][0]==kind:runs[-1][2]=n;runs[-1][3]+=1
        else:runs.append([kind,n,n,1])
    stable=[]
    for k,a,b,count in runs:
        if count<4:continue
        if stable and stable[-1][0]==k:stable[-1][2]=b
        else:stable.append([k,a,b])
    return [dict(start=a*500,end=(b+1)*500,strength='4:3 → widescreen → 4:3')
            for i,(k,a,b) in enumerate(stable) if k=='wide' and i>0 and i+1<len(stable)
            and 8<=b-a+1<=1200 and a-stable[i-1][2]<14 and stable[i+1][1]-b<14]
