"""Small, opt-in TMDB client. Only the server handles authentication."""
import json, os, re, urllib.request, urllib.error, urllib.parse
from functools import lru_cache

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None

def token(app):
    f=app.dir/'tmdb.token'
    return os.environ.get('TMDB_TOKEN','').strip() or (f.read_text(encoding='utf8').strip() if f.exists() else '')

def number(n):
    if not re.fullmatch('[0-9]{1,10}',str(n)):raise ValueError('Invalid TMDB number.')
    return int(n)

@lru_cache(maxsize=32)
def fetch(key,path,lang,query=''):
    args={'language':lang}
    if query:args.update(query=query,include_adult='false')
    req=urllib.request.Request('https://api.themoviedb.org/3/'+path+'?'+urllib.parse.urlencode(args),
        headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=12) as res:
            return json.loads(res.read(8000000))
    except urllib.error.HTTPError as ex:
        raise ValueError({401:'Check your TMDB API Read Access Token.',404:'No listing found.',429:'TMDB is busy. Retry later.'}.get(ex.code,'TMDB request failed.')) from None
    except (OSError,ValueError):raise ValueError('Could not reach TMDB. Check your connection.') from None

def request(app,b):
    op=b['op']
    if op=='connect':
        key=b['token'].strip().removeprefix('Bearer ').strip()
        if not re.fullmatch(r'[A-Za-z0-9._-]{20,3000}',key):raise ValueError('Enter an API Read Access Token.')
        fetch(key,'configuration','en-US')
        f=app.dir/'tmdb.token'
        with os.fdopen(os.open(f,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600),'w') as stream:stream.write(key)
        return {'message':'TMDB connected.'}
    if op=='disconnect':
        (app.dir/'tmdb.token').unlink(missing_ok=True)
        fetch.cache_clear()
        return {'message':'Local token removed.'}
    if op=='save':
        pid=str(b['pid'])[:128]
        match=b.get('match')
        with app.lock:
            matches=app.data.setdefault('metadata',{})
            if not match:matches.pop(pid,None)
            else:
                def entry(obj):
                    return {k:str(obj.get(k) or '')[:1200] for k in ('name','overview','air_date','code','poster_path','still_path','first_air_date','id','vote_average','runtime')}
                episodes=[entry(e) for e in match['episodes'][:12]]
                matches[pid]={'show':entry(match['show']),'episodes':episodes}
            app.save()
        return {'message':'Metadata saved.' if match else 'Match removed.'}
    key=token(app)
    if not key:raise ValueError('Connect TMDB in Settings first.')
    lang='nl-NL' if b.get('lang')=='nl-NL' else 'en-US'
    if op=='search':
        q=b['q'].strip()[:160]
        if not q:raise ValueError('Enter a series title.')
        return {'results':[i for i in fetch(key,'search/tv',lang,q)['results'] if not i.get('adult')][:12]}
    path='tv/'+str(number(b['series']))
    if op=='show':
        d=fetch(key,path,lang)
        return {k:d.get(k) for k in ['name','overview','id','poster_path','first_air_date','genres','seasons','vote_average','status']}
    if op=='season':
        d=fetch(key,path+'/season/'+str(number(b['season'])),lang)
        return {'episodes':[{k:i.get(k) for k in ['id','name','overview','season_number','episode_number','runtime','air_date','still_path','vote_average']} for i in d['episodes']]}
    raise ValueError('Unknown action.')
