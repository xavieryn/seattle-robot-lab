import json,urllib.request,urllib.parse
from concurrent.futures import ThreadPoolExecutor as T
def g(u,**p):
    try: return json.load(urllib.request.urlopen(u+'?'+urllib.parse.urlencode({**p,'f':'json'}),timeout=25))
    except Exception as e: return {'error':str(e)}
S='https://www.arcgis.com/sharing/rest/search'
qs=['sidewalks','curb ramps','sidewalk observations','marked crosswalks','street slope','snow ice routes','curb','bike racks','poles']
def s(q): return q,g(S,q=f'{q} (owner:SeattleData OR owner:Transportation_SeattleCityGIS) type:"Feature Service"',num=5).get('results',[])
items={}
with T(9) as t:
    for q,r in t.map(s,qs):
        for i in r: items[i['id']]=i
def d(i):
    u=i.get('url')
    if not u: return
    if not u.rstrip('/')[-1].isdigit():
        ls=g(u).get('layers') or [{'id':0}]; u=u.rstrip('/')+'/'+str(ls[0]['id'])
    m=g(u); c=g(u+'/query',where='1=1',returnCountOnly='true').get('count')
    k=[f['name'] for f in m.get('fields',[]) if any(w in f['name'].upper() for w in('SLOPE','WIDTH','HEIGHT','CURB','GRADE','RAMP','MATERIAL','SURF','COND'))]
    return f"{i['title']} | {c} | {m.get('geometryType')} | {k} | {u}"
with T(10) as t:
    for x in t.map(d,items.values()): print(x)
