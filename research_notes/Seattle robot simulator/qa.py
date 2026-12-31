import json,urllib.request,urllib.parse,collections,statistics as st
from concurrent.futures import ThreadPoolExecutor as T
B='https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/'
box='-122.3610,47.6240,-122.3520,47.6325'
L={'Sidewalks_(Active)':['SW_WIDTH','CURBTYPE','SURFTYPE','PRIMARYCROSSSLOPE','CONDITION'],
'Curb_Ramps_(Active)':['RAMP_WIDTH','CONDITION'],
'Sidewalk_Observation':['OBSERVATION_TYPE','UPLIFT_HEIGHT','ISOLATED_CROSS_SLOPE','MIN_WIDTH_OBS','HEIGHT_DIFFERENCE_TYPE'],
'Seattle_Streets_1':['SLOPE_PCT','SURFACEWIDTH','SPEEDLIMIT'],
'Marked_Crosswalks_(Active)':['WIDTH'],
'SDOT_Trees_CDL':['SCIENTIFIC_NAME','GENUS','DIAM','TREEHEIGHT','CURRENT_STATUS'],
'Building_Outlines_2023':['AREA']}
def q(n):
    fs=[];o=0
    while True:
        p=dict(where='1=1',geometry=box,geometryType='esriGeometryEnvelope',inSR=4326,outFields='*',returnGeometry='false',resultOffset=o,resultRecordCount=2000,f='json')
        r=json.load(urllib.request.urlopen(B+urllib.parse.quote(n)+'/FeatureServer/0/query?'+urllib.parse.urlencode(p),timeout=40))
        if 'error' in r: return n,r['error']
        f=r.get('features',[]); fs+=[x['attributes'] for x in f]; o+=len(f)
        if not r.get('exceededTransferLimit') or not f: return n,fs
with T(7) as t:
    for n,f in t.map(q,L):
        print('##',n,len(f) if isinstance(f,list) else f)
        if not isinstance(f,list) or not f: continue
        for k in L[n]:
            if k not in f[0]: print('  no field',k,[x for x in f[0]][:40]); continue
            v=[a[k] for a in f if a[k] not in(None,'',' ',0)]
            s=f'  {k}: filled {len(v)}/{len(f)} '
            if v and isinstance(v[0],(int,float)): s+=f'min {min(v)} med {st.median(v)} max {max(v)}'
            else: s+=str(collections.Counter(v).most_common(7))
            print(s)
