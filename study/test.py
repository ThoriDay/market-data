import pandas as pd,numpy as np,itertools,sys,warnings;warnings.filterwarnings('ignore')
import g
import multiprocessing as mp;Pool=mp.get_context('fork').Pool
d=pd.read_pickle('t.pkl').sort_values('k',kind='stable').reset_index(drop=True);P=sorted(d.p.unique());pd.set_option('display.width',250);pd.set_option('display.max_colwidth',90)
raw={c:d[c]*d.sd for c in('gapx','rs','mk1','yr')}
def rep(n,q,ex='r2',top=3,cost=.0012):
    x=g.pick(d,q.values,top);y=x[ex]-cost
    if len(x)<5:print(n,'too few',len(x));return x
    w=(y<=0).astype(int).values;run=mx=0
    for v in w:run=run+1 if v else 0;mx=max(mx,run)
    print(f'{n:52s} {ex} n{len(x):6d}',{p:float(round(y[x.p==p].mean()*100,2)) for p in P if (x.p==p).any()},'all',round(y.mean()*100,2),'t',round(g.tt(y,x.day),1),'win',round((y>0).mean()*100),'R',round((y/x.risk2).mean(),2),'stop%',round(x.risk2.median()*100,1),'losing run',mx);return x
s=d.sd<0;b=~s
print('--- LOCKED RULES');T1=s&(d.rvol>2)&(raw['gapx']>.005);T2=s&(raw['rs']>.01)&(d.rk930<=20)
rep('SHORT T1 trap',T1);rep('SHORT T2',T2)
W={'W1':b&(raw['gapx']<-.015)&(raw['mk1']<-.01),'W2':b&(raw['gapx']<-.015)&(raw['yr']<-.03),'W3':b&(raw['gapx']<-.015)&(d['loc']<.2)}
for k,q in W.items():rep('BUY '+k,q,'r3');rep('BUY '+k,q,'r2')
print('--- T1 checks (not locked)')
rep('T1, top 200 by turnover that day',T1&d.liq);rep('T1 cost 0.28',T1,cost=.0028);rep('T1 cost 0.16',T1,cost=.0016);rep('T1 all names',T1,top=99);rep('T1 r1',T1,'r1');rep('T1 r3',T1,'r3')
for u in'AVPBN':rep('T1 setup '+u,T1&(d.setup==u))
for n,q in(('gap 1.5+',raw['gapx']>.015),('gap 0.5-1.5',raw['gapx']<=.015),('rvol 2-3',d.rvol<=3),('rvol 3-5',(d.rvol>3)&(d.rvol<=5)),('rvol>5',d.rvol>5),('in evening top 20',d.rk<=20),('in evening top 40',d.rk<=40),('uptrend',d.L1==1),('not uptrend',d.L1!=1),('before 10:00',d.k<=8),('10:00 on',d.k>8)):rep('T1 '+n,T1&q)
rep('gap .5 rvol<1.5',s&(d.rvol<1.5)&(raw['gapx']>.005));rep('any short',s);rep('any buy',b)
print('--- buys: mirror and strong versions')
for n,q in(('mirror: rvol>2 opened .5 below',(d.rvol>2)&(raw['gapx']<-.005)),('mirror 1.5 below',(d.rvol>2)&(raw['gapx']<-.015)),('A rvol>2 opened .5 above',(d.rvol>2)&(raw['gapx']>.005)&(d.setup=='A')),('down 1% from open movers930',(raw['rs']<-.01)&(d.rk930<=20))):rep('BUY '+n,b&q);rep('BUY '+n,b&q,'r3')
if len(P)<5:sys.exit()
print('--- SEARCH on 2022-23, judged 2024-26')
g.PE=P;TRN=['2022','2023'];d=d[['day','s','p','sd','k','r1','r2','r3','risk','risk2']].join(d.drop(columns=['day','s','p','sd','k','r1','r2','r3','risk','risk2']))
g.T={x:d[d.sd==x].reset_index(drop=True) for x in(1,-1)};g.F={x:{k:v.fillna(False).values.astype(bool) for k,v in g.facts(g.T[x]).items()} for x in g.T}
g.TR={x:g.T[x].p.isin(TRN).values for x in g.T};g.T={x:g.T[x][['day','s','p','r1','r2','r3','risk','risk2']] for x in g.T}
def one(a):
    sd,c=a;q=np.logical_and.reduce([g.F[sd][x] for x in c]);o=[]
    if q[g.TR[sd]].sum()<300:return o
    x=g.pick(g.T[sd],q);tr=x.p.isin(TRN);te=~tr
    if tr.sum()<200:return o
    for ex in('r1','r2','r3'):
        y=x[ex]-.0012;o.append(dict(sd=sd,c='+'.join(c),ex=ex,n=len(x),t=g.tt(y[tr],x.day[tr]),t_after=g.tt(y[te],x.day[te]),after=y[te].mean()*100,win=(y>0).mean()*100,**{p:y[x.p==p].mean()*100 for p in P}))
    return o
su=['any','A','V','P','B','N'];K=[k for k in g.F[1] if k not in su];J=[(x,(u,)+c) for x in(1,-1) for u in su for n in(0,1,2) for c in itertools.combinations(K,n)]
with Pool(4) as p:R=pd.DataFrame([r for x in p.imap_unordered(one,J,chunksize=40) for r in x])
for x in(1,-1):
    z=R[(R.sd==x)];top=z.sort_values('t',ascending=False);print('BUY' if x>0 else 'SHORT',len(z),'tested; of the best 100 on 2022-23, share positive after:',(top.head(100).after>0).mean(),'mean after',round(top.head(100).after.mean(),3));print(top.head(15).round(2).to_string());print('positive all years:',(z[P]>0).all(axis=1).sum());print(z[(z[P]>0).all(axis=1)].sort_values('t_after',ascending=False).head(12).round(2).to_string())
