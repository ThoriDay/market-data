import pandas as pd,numpy as np,sys,warnings;warnings.filterwarnings('ignore')
import g
d=pd.read_pickle('t.pkl').sort_values('k',kind='stable').reset_index(drop=True);P=sorted(d.p.unique());gx=d.gapx*d.sd;rs=d.rs*d.sd
def rep(n,q,ex='r2',top=3,cost=.0012,by=None):
    x=d[q.values];x=x[~x.duplicated(['day','s'])]
    if by:x=x.sort_values(by,ascending=False,kind='stable')
    x=x[x.groupby('day').cumcount()<top];y=x[ex]-cost
    if len(x)<30:print(n,'few',len(x));return
    print(f'{n:46s} {ex} n{len(x):5d} days{x.day.nunique():5d}',{p:float(round(y[x.p==p].mean()*100,2)) for p in P},'all',round(y.mean()*100,2),'t',round(g.tt(y,x.day),1),'win',round((y>0).mean()*100),'R',round((y/x.risk2).mean(),2),'stop%',round(x.risk2.median()*100,1))
s=d.sd<0;b=~s
for v in(3,4,5,7,10):
    rep(f'SHORT rvol>{v} gap>.5',s&(d.rvol>v)&(gx>.005))
rep('SHORT rvol>5 gap>.5 cost .28',s&(d.rvol>5)&(gx>.005),cost=.0028);rep('SHORT rvol>5 gap>.5 cost .16',s&(d.rvol>5)&(gx>.005),cost=.0016)
for ex in('r1','r3'):rep('SHORT rvol>5 gap>.5',s&(d.rvol>5)&(gx>.005),ex)
rep('SHORT rvol>5 gap>.5 first 1',s&(d.rvol>5)&(gx>.005),top=1);rep('SHORT rvol>5 gap>.5 all',s&(d.rvol>5)&(gx>.005),top=99)
rep('SHORT rvol>5 gap>1.5',s&(d.rvol>5)&(gx>.015));rep('SHORT rvol>5 gap .5-1.5',s&(d.rvol>5)&(gx>.005)&(gx<=.015));rep('SHORT rvol>5 gap>3',s&(d.rvol>5)&(gx>.03))
rep('SHORT rvol>5 any gap',s&(d.rvol>5));rep('SHORT rvol>5 gap down',s&(d.rvol>5)&(gx<-.005));rep('SHORT rvol>5 gap flat',s&(d.rvol>5)&(abs(gx)<=.005))
for u in'AVPBN':rep('SHORT rvol>5 gap>.5 '+u,s&(d.rvol>5)&(gx>.005)&(d.setup==u))
rep('SHORT rvol>5 up from open',s&(d.rvol>5)&(gx>.005)&(rs>0));rep('SHORT rvol>5 below open',s&(d.rvol>5)&(gx>.005)&(rs<=0))
for ex in('r2','r3'):
    rep('BUY rvol>5 gap>.5',b&(d.rvol>5)&(gx>.005),ex);rep('BUY rvol>5 gap down',b&(d.rvol>5)&(gx<-.005),ex);rep('BUY rvol>5 gap dn 2+',b&(d.rvol>5)&(gx<-.02),ex);rep('BUY rvol>5 gap flat',b&(d.rvol>5)&(abs(gx)<=.005),ex);rep('BUY rvol>5 A gap flat',b&(d.rvol>5)&(abs(gx)<=.005)&(d.setup=='A'),ex)
