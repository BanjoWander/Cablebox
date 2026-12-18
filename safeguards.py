"""Conservative cue and corner-overlay checks for the local editor."""
import re, subprocess
from collections import Counter

def read_cues(path,settings,meta):
    def priority(t):
        label=t['label'].lower()
        return ('608-field1' in label or 'cc1' in label, 'eng' in label)
    for t in sorted(meta['tracks'],key=priority,reverse=True):
        try:
            r=subprocess.run([settings['ffmpeg'],'-nostdin','-v','error','-i',str(path),'-map',f"0:{t['index']}",'-f','srt','pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=180)
            data=parse(r.stdout.decode('utf-8-sig','replace'))
            if not r.returncode and data:return data,'Embedded track '+str(t['index'])
        except (OSError,subprocess.TimeoutExpired):pass
    for suffix in ['.608-field1.eng.srt','.CC1.eng.srt','.eng.srt','.srt']:
        f=path.with_suffix(suffix)
        if f.is_file() and f.stat().st_size<16000000:
            data=parse(f.read_text(encoding='utf-8-sig',errors='replace'))
            if data:return data,'Sidecar captions'
    return [],'No readable captions'

def parse(text):
    def stamp(h,m,s,t):return ((int(h)*60+int(m))*60+int(s))*1000+int(t)
    cues=[]
    for block in re.split(r'\n[ \t]*\n',text.replace('\r','')):
        hit=re.search(r'(\d+):(\d+):(\d+)[,.](\d{3})\s*-->\s*(\d+):(\d+):(\d+)[,.](\d{3})',block)
        if hit:
            a,b=stamp(*hit.groups()[:4]),stamp(*hit.groups()[4:])
            if b>a:cues.append((a,b,bool(re.search(r'[♪♫♬]|\b(?:theme|music|singing)\b',block[hit.end():],re.I))))
    return sorted(cues)

def overlay(stream,corner="auto",reference=None,learn=False):
    # Learn stationary, oriented edges in four corners at one sample per second.
    points=[(y*160+x) for y in (*range(4,23),*range(66,86)) for x in (*range(3,43),*range(117,157))]
    if corner!='auto':
        points=[i for i in points if (i%160>80)==corner.endswith('r') and (i//160>45)==corner.startswith('b')]
    counts=Counter()
    def edges(frame):
        for i in points:
            delta=frame[i+1]-frame[i-1]
            if abs(delta)>48:yield i if delta>0 else -i
    def samples():
        stream.seek(0)
        while True:
            f=stream.read(28800)
            if len(f)<14400:return
            yield f
    if reference:
        group=reference
    else:
        n=0
        for i,f in enumerate(samples()):
            if learn or i%3==0:counts.update(edges(f));n+=1
        if n<8:return []
        anchors=[i for i,v in counts.most_common(180) if v>=n*(.72 if learn else .43)]
        if len(anchors)<12:return []
        def near(p,q):return abs(abs(p)%160-abs(q)%160)<12 and abs(abs(p)//160-abs(q)//160)<9
        group=max(([q for q in anchors if near(p,q)] for p in anchors),key=len)
        if len(group)<12 or len({abs(p)%160 for p in group})<5:return []
        if learn:return group
    scores=[sum((f[abs(p)+1]-f[abs(p)-1])*(1 if p>0 else -1)>28 for p in group)/len(group) for f in samples()]
    if sum(s>.6 for s in scores)<len(scores)*.35:return []
    spans=[];start=None
    for i in range(len(scores)):
        absent=sum(s<.28 for s in scores[max(0,i-1):i+2])>=2
        if absent and start is None:start=i
        elif not absent and start is not None:
            if 8<=i-start<=480 and start>=5 and i+5<=len(scores) and min(sum(s>.5 for s in scores[start-5:start]),sum(s>.5 for s in scores[i:i+5]))>=3:
                spans.append((start*1000,i*1000))
            start=None
    return spans

def review(result,cues,logos,duration,source):
    end=round(duration*1000)
    gaps=[];last=0
    for a,b,_ in cues:
        if last and 45000<=a-last<=480000 and a<=end:gaps.append((last+1500,a-1500))
        last=max(last,b)
    items=result['breaks']
    def overlaps(a,b,c):return c['start']<b and c['end']>a
    for a,b in logos:
        if not any(overlaps(a,b,c) for c in items):
            items.append(dict(start=a,end=b,strength='Possible logo break'))
    for a,b in gaps:
        if any(overlaps(a,b,c) for c in items) or b-a>90000:
            if not any(abs(c['start']-a)<4000 and abs(c['end']-b)<4000 for c in items):
                items.append(dict(start=a,end=b,strength='Caption gap · inspect edges',gap=True))
    for c in items:
        a,b=c['start'],c['end']
        inside=[x for x in cues if x[0]<b+350 and x[1]>a-350]
        why=[]
        if a<240000 and any(x[2] for x in inside):why.append('Possible opening theme')
        if inside:why.append(f'{len(inside)} caption cues near cut')
        if a<180000 and b-a>=18000 and b-a<=65000:why.append('Early short segment')
        if c.get('gap'):why.append('Quiet scenes can have no captions')
        c['protected']=bool(why)
        if any(x<b and y>a for x,y in logos):why.append('Possible logo disappearance')
        if not inside and cues and cues[0][0]<a and cues[-1][1]>b:why.append('No caption overlap')
        c['reason']=' · '.join(why)
    result.update(breaks=sorted(items,key=lambda c:c['start'])[:60],captionSource=source,captionCount=len(cues),logoCount=len(logos))
    return result
