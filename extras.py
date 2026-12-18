"""Cablebox optional local helpers."""
import io, re, json, shutil
import xml.etree.ElementTree as ET
from pathlib import Path
import safeguards

def free(path):
    p=Path(path)
    while not p.exists() and p!=p.parent:p=p.parent
    try:return shutil.disk_usage(p).free
    except OSError:return None

def learn(run,path,settings,corner,t,duration):
    if corner not in ('br','bl','tr','tl') or not 0<=t<duration:raise ValueError('Choose a corner and a frame.')
    start=max(0,min(t-6,duration-12))
    frames=run([settings['ffmpeg'],'-v','error','-ss',str(start),'-i',str(path),'-t','12','-an','-sn','-vf','fps=2,scale=160:90,format=gray','-threads:v','1','-f','rawvideo','pipe:1'])
    group=safeguards.overlay(io.BytesIO(frames),corner,learn=True)
    if not group:raise ValueError('No stable pattern found. Choose a moving scene with a clear logo and at least eight seconds of footage.')
    return {'corner':corner,'anchors':group}

def nfo(job,match):
    show=match.get('show',{})
    episodes=match.get('episodes',[])
    root=ET.Element('episodedetails')
    label='; '.join(e.get('name','') for e in episodes) or job.get('subtitle') or job.get('title')
    values={'title':label,'showtitle':show.get('name') or job.get('title'),'plot':'\n\n'.join(e.get('overview','') for e in episodes) or job.get('description','')}
    if episodes:values['aired']=episodes[0].get('air_date')
    nums=[re.fullmatch(r'S(\d+)E(\d+)',e.get('code',''),re.I) for e in episodes] or [re.fullmatch(r'S(\d+)E(\d+)',job.get('episode',''),re.I)]
    if all(nums) and len({int(m[1]) for m in nums})==1:
        values['season']=int(nums[0][1])
        for m in nums:ET.SubElement(root,'episode').text=str(int(m[2]))
    for k,v in values.items():
        if v is not None and v!='':ET.SubElement(root,k).text=str(v)
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)

def bundle(dest,job,match,ranges,sub,lang):
    dest.with_suffix('.nfo').write_bytes(nfo(job,match))
    if sub:dest.with_suffix('.'+lang+'.srt').write_text(sub,encoding='utf-8-sig')
    dest.with_suffix('.cuts.json').write_text(json.dumps({'version':2,'sourceId':job['id'],'keptSeconds':ranges,'segments':[e.get('name') for e in match.get('episodes',[])]},indent=2),encoding='utf8')
