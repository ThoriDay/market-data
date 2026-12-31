import sys,json,datetime as D;sys.path.insert(0,'study')
from nse import *; from emit import emit
want=json.load(open('study/want.json'))
c=C();c.cookies();rows=[];bad=[]
def pull(u,**p):
    r=c.get(u,params=p)
    try:x=r.json();return x if isinstance(x,list) else x.get('data',[])
    except Exception: bad.append(p);return []
def months(a,b):
    while a<b:
        n=(a+D.timedelta(days=16));n=min(n,b);yield a,n-D.timedelta(days=1);a=n
f=lambda d:d.strftime('%d-%m-%Y')
for a,b in months(D.date(2018,4,1),D.date(2025,7,1)):
    x=pull(W+'/api/corporates-financial-results',index='equities',period='Quarterly',from_date=f(a),to_date=f(b))
    rows+=[(r['symbol'],r['toDate'],'C' if r['consolidated']=='Consolidated' else 'S',r['broadCastDate'],r.get('xbrl') or '','R33',r.get('bank',''),r.get('isin','')) for r in x]
    print(a,len(x))
for a,b in months(D.date(2025,1,1),D.date(2026,12,31)):
    x=pull(W+'/api/integrated-filing-results',index='equities',type='Integrated Filing- Financials',from_date=f(a),to_date=f(b),size=10000)
    rows+=[(r['symbol'],r['qe_Date'],'C' if r['consolidated']=='Consolidated' else 'S',r['broadcast_Date'],r.get('xbrl') or '','IF',r.get('type_Sub',''),'') for r in x]
    print(a,len(x))
print('BAD windows',bad)
def ts(v):
    for f in ('%d-%b-%Y %H:%M:%S','%d-%b-%Y %H:%M','%d-%b-%Y'):
        try: return D.datetime.strptime(str(v).title(),f)
        except ValueError: pass
    return D.datetime(2099,1,1)
old=set(json.load(open('study/old.json')))
import re
def again(r):
    m=re.search(r'_(\d\d)(\d\d)(20\d\d)\d+_WEB',r[4]);return r[0] not in old or not m or (int(m[3]),int(m[2]))<(2023,7)
G={}
for r in dict.fromkeys(rows):
    try: e=D.datetime.strptime(r[1].title(),'%d-%b-%Y')
    except Exception: continue
    q=f'{e.year}Q{(e.month-1)//3+1}'
    if r[0] in want and q in want[r[0]]: G.setdefault((r[0],q),[]).append(r)
sel=[];no=0
for k,L in sorted(G.items()):
    x=[r for r in L if r[4].endswith('.xml')]
    if not x: no+=1;continue
    cs=[r for r in x if r[2]=='C'] or x
    # every version of the preferred basis, first one first, at most 3
    seen=[];[seen.append(r) for r in sorted(cs,key=lambda r:ts(r[3])) if r[4] not in [s[4] for s in seen]]
    sel+=[(k[0],k[1])+r[2:] for r in seen[:2]]
print('wanted',sum(map(len,want.values())),'found',len(G),'without xml',no,'to fetch',len(sel))
fe=[r for r in sel if again(r)];print('fetch now',len(fe));json.dump(fe,open('sel.json','w'));emit('index2',json.dumps(sel).encode())
emit('all2',json.dumps([k+(len(L),) for k,L in G.items()]).encode())
ca=[]
for y in range(2018,2027):
    for a,b in(('01-01','30-06'),('01-07','31-12')):
        ca+=[(r['symbol'],r['exDate'],r['subject'],r['faceVal'],r['series']) for r in pull(W+'/api/corporates-corporateActions',index='equities',from_date=f'{a}-{y}',to_date=f'{b}-{y}')]
print('corp actions',len(ca));emit('ca2',json.dumps(ca).encode())
