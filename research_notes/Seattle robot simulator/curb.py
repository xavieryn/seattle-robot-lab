import json,math,io,urllib.request,urllib.parse,numpy as np,laspy,sys
from concurrent.futures import ThreadPoolExecutor as T
lat,lon,tag=float(sys.argv[1]),float(sys.argv[2]),sys.argv[3]
U='https://s3-us-west-2.amazonaws.com/usgs-lidar-public/WA_KingCo_1_2021/'
get=lambda p:urllib.request.urlopen(U+p,timeout=40).read()
b=json.loads(get('ept.json'))['bounds'];W=b[3]-b[0];R=6378137
mx=lambda o:math.radians(o)*R
my=lambda a:math.log(math.tan(math.pi/4+math.radians(a)/2))*R
X,Y,k=mx(lon),my(lat),math.cos(math.radians(lat));h=70/k;nodes={}
def hit(d,x,y,z):
    s=W/2**d;return b[0]+x*s<X+h and b[0]+(x+1)*s>X-h and b[1]+y*s<Y+h and b[1]+(y+1)*s>Y-h
def walk(key):
    H=json.loads(get(f'ept-hierarchy/{key}.json'));sub=[]
    for n,c in H.items():
        if not hit(*map(int,n.split('-'))):continue
        if c==-1 and n!=key: sub.append(n)
        elif c>0: nodes[n]=c
    with T(8) as t:list(t.map(walk,sub))
walk('0-0-0-0')
def rd(n):
    l=laspy.read(io.BytesIO(get(f'ept-data/{n}.laz')));x,y=np.array(l.x),np.array(l.y);m=(abs(x-X)<h)&(abs(y-Y)<h)
    return np.c_[(x[m]-X)*k,(y[m]-Y)*k,np.array(l.z)[m],np.array(l.classification)[m]]
with T(12) as t:P=np.vstack(list(t.map(rd,nodes)))
print(tag,'pts/m2',round(len(P)/140**2,1),'ground',round((P[:,3]==2).sum()/140**2,1))
q=dict(where='1=1',geometry=f'{lon-.0009},{lat-.0006},{lon+.0009},{lat+.0006}',geometryType='esriGeometryEnvelope',inSR=4326,outSR=4326,outFields='*',f='json')
S=json.load(urllib.request.urlopen('https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/Seattle_Streets_1/FeatureServer/0/query?'+urllib.parse.urlencode(q),timeout=40))['features']
G=P[P[:,3]==2]
for f in S:
    a=f['attributes'];L=np.array([[(mx(o)-X)*k,(my(c)-Y)*k] for o,c in max(f['geometry']['paths'],key=len)])
    A,B=L[0],L[-1];n=np.linalg.norm(B-A)
    if n<30 or np.abs(L-A-np.outer((L-A)@(B-A)/n**2,B-A)).max()>1:continue
    u=(B-A)/n;v=np.array([-u[1],u[0]])
    s=(P[:,:2]-A)@u;d=(P[:,:2]-A)@v;m=(s>12)&(s<n-12)&(abs(d)<11)&(abs(P[:,0])<69)&(abs(P[:,1])<69)
    s,d,z,c=s[m],d[m],P[m,2],P[m,3]
    r=(c==2)&(abs(d)<2.5)
    if r.sum()<60 or np.ptp(s[r])<30:continue
    p=np.polyfit(s[r],z[r],3);e=z-np.polyval(p,s)
    g=c==2
    prof=[(x,int((g&(abs(d-x)<.25)).sum()),round(float(np.median(e[g&(abs(d-x)<.25)]))*100) if (g&(abs(d-x)<.25)).sum()>5 else None) for x in np.arange(-10,10.1,.5)]
    grade=(np.polyval(p,s[r].max())-np.polyval(p,s[r].min()))/np.ptp(s[r])*100
    print(' ',a.get('UNITDESC') or a.get('STNAME_ORD') or a.get('ONSTREET'),'width_ft',a.get('SURFACEWIDTH'),'city_slope%',a.get('SLOPE_PCT'),'lidar_slope%',round(grade,1),'road noise cm',round(float(np.std(e[r]))*100,1))
    print('    cm by offset:',' '.join(f'{x:g}:{w}' for x,_,w in prof))
