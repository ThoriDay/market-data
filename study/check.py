import sys,json,csv,time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'.')
import build_intraday as I
from build_brief import A,get,rows
W,L,B=[json.load(open(f'study/{f}.json')) for f in('watchlists','intraday_lists','brief')]
T='2027-01-01'
isin={x["SYMBOL"]:x["ISIN NUMBER"] for x in rows(get(f"{A}/content/equities/EQUITY_L.csv").text)}
fo=sorted(set(B['fo_names']))
S10="NATIONALUM APARINDS POWERINDIA VEDL DIXON ANGELONE LODHA HINDALCO ADANIENSOL BSE".split()
av=sorted({s for v in W['avoid'].values() for s in v})
extra=set(W['dip'])|set(W['leaders'])|set(av)
def norm(raw):
    out={}
    for x in sorted(raw):
        k=(int(x[0][11:13])*60+int(x[0][14:16])-555)//5
        if 0<=k<75: out.setdefault(x[0][:10],[]).append((k,*x[1:6]))
    return out
def one(s,i=0):
    time.sleep(.3)
    k=isin.get(s)
    if not k:return s,None
    x=I.candles(k,'2026-12-04',T) or {}
    if T not in x:
        r=get(f"https://api.upstox.com/v3/historical-candle/intraday/NSE_EQ%7C{k}/minutes/5")
        if r is not None: x.update({d:v for d,v in norm(r.json()['data']['candles']).items() if d==T})
    return s,x or None
with ThreadPoolExecutor(2) as p: D={s:x for s,x in p.map(one,sorted(set(fo)|extra)) if x}
print('have',len(D),'with',T,sum(T in x for x in D.values()))
F={s:D[s] for s in fo if s in D}
names=next(r['names'] for r in L['lists'] if r['day']==T)
chg=dict(L['market_chg'])
g=get("https://api.upstox.com/v3/historical-candle/NSE_INDEX%7CNifty%2050/minutes/5/2027-01-01/2026-12-31")
N=norm(g.json()['data']['candles']) if g is not None else {}
prev='2026-12-31'
if T in N: 
    q=N[T]; ng=(q[0][1]/25309.9-1)*100; print('NIFTY open',q[0][1],'gap',round(ng,2),'hi',max(b[2] for b in q),'lo',min(b[3] for b in q),'last',q[-1][4],'gap vs last trade',round((q[0][1]/N[prev][-1][4]-1)*100,2))
else: ng=None; print('no nifty')
C=lambda s:(B['stocks'].get(s) or {}).get('close') or D[s][prev][-1][4]
def rv(s):
    x=F.get(s) or D[s]; ds=[d for d in sorted(x) if d<T][-14:]
    v=[sum(b[5] for b in x[d] if b[0]<3) for d in ds]; return sum(b[5] for b in x[T] if b[0]<3)/(sum(v)/len(v))
def gap(s): return (D[s][T][0][1]/D[s][prev][-1][4]-1)*100
def ret(s): return (D[s][T][-1][4]/C(s)-1)*100
G={s:gap(s) for s in F if T in F[s] and prev in F[s]}; avg=sum(G.values())/len(G); print('avg gap F&O',round(avg,2),'n',len(G))
def best(s):
    q={b[0]:b for b in D[s][T]};e=q[2][4];w=[b for k,b in q.items() if 3<=k<=70]
    return e,(max(b[2] for b in w)/e-1)*100,(1-min(b[3] for b in w)/e)*100,(q[70][4]/e-1)*100
print('MOVERS name gap-avg volx up dn to1510 dayret')
for i,s in enumerate(names):
    if s in D and T in D[s]:
        e,u,d,c=best(s);print(i+1,s,round(G.get(s,0)-avg,2),round(rv(s),1),e,'up%.1f dn%.1f close%+.1f day%+.1f'%(u,d,c,ret(s)))
for lab,ns in(('first15',names[:15]),('30',names),('allFO',list(G))):
    m=[max(best(s)[1:3]) for s in ns if s in D and T in D[s] and len(D[s][T])>=70]; print(lab,len(m),'moved2',sum(a>=2 for a in m),'avg',round(sum(m)/len(m),2))
days,done,new=I.record(F,chg,{T:names}); print('RECORD days',days[-2:],done)
for r in new: print('PAPER',r)
print('NEAR', [(s,round(G[s]-avg,2),round(rv(s),1)) for s in G if G[s]-avg>.5 and rv(s)>2])
def short(s,a,b,low=False):
    pv=vol=0;hi=0;orl=None;e=None
    for k,o,h,l,c,v in D[s][T]:
        if e:
            if k>70:break
            if h>=st:return at,e,round(st,2),round(max(st,o),2),round((1-max(st,o)/e)*100-.12,2),'STOP'
            last=c;continue
        pv+=(h+l+c)/3*v;vol+=v;hi=max(hi,h)
        if k<3: orl=min(orl or 1e12,l)
        if a<=k<=b and c<pv/vol and (not low or c<orl):
            e=last=c;st=max(hi,c*1.003);at="%02d:%02d"%divmod(555+(k+1)*5,60)
    return (at,e,round(st,2),last,round((1-last/e)*100-.12,2),'15:10') if e else None
for s in S10:
    d=G[s]-(ng or 0); print('S',s,'gap vs nifty',round(d,2),'qualifies',.5<=d and G[s]<5,'S',short(s,0,3),'S2',short(s,5,32,True))
for s in('KEI','PATANJALI'): print('XSHORT',s,round(G[s],2),short(s,0,22))
def R(s):
    q={b[0]:b for b in D[s][T]};e=q[0][4]
    for k in range(1,71):
        if q[k][2]>=e*1.03:return e,-3.12
    return e,round((1-q[70][4]/e)*100-.12,2)
for s in('CUPID','YESBANK','NAVINFLUOR'):print('R',s,R(s))
print('avg F&O day ret',round(sum(ret(s) for s in G)/len(G),2))
for s in W['dip']:
    q=D.get(s,{}).get(T); print('DIP',s,q and (q[0][1],q[-1][4],round((q[-1][4]/q[0][1]-1)*100,2)))
al=[(D[s][T][-1][4]/D[s][T][0][1]-1)*100 for s in G]; print('avg F&O open to close',round(sum(al)/len(al),2))
for lab,ns in [('leaders',W['leaders'])]+list(W['avoid'].items()):
    v=[ret(s) for s in ns if s in D and T in D[s] and prev in D[s]]; 
    if v:print('LIST',lab,len(v),'avg day',round(sum(v)/len(v),2),'down',sum(a<0 for a in v))
