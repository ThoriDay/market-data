import pandas as pd,numpy as np,itertools,json,warnings;warnings.filterwarnings('ignore')
from multiprocessing import Pool
def facts(d):
    s=d.sd;r=lambda c:d[c]*s # raw (unsigned direction) values
    return {'any':d.k>=0,'rvol>2':d.rvol>2,'rvol>1.5':d.rvol>1.5,'rvol<1':d.rvol<1,'opened .5 above mkt':r('gapx')>.005,'opened .5 below mkt':r('gapx')<-.005,'opened 1.5 below mkt':r('gapx')<-.015,'opened 1.5 above mkt':r('gapx')>.015,'flat open':abs(d.gapx)<.003,
    'up 1% from open':r('rs')>.01,'down 1% from open':r('rs')<-.01,'near open':abs(d.rs)<.004,'mkt up .3':r('mkt')>.003,'mkt down .3':r('mkt')<-.003,'breadth>65':r('br')>.15,'breadth<35':r('br')<-.15,'mkt rose yday 1%':r('mk1')>.01,'mkt fell yday 1%':r('mk1')<-.01,
    'uptrend':d.L1==1,'downtrend':d.L2==1,'yday up 3%':r('yr')>.03,'yday down 3%':r('yr')<-.03,'5d up 8%':r('r5')>.08,'5d down 8%':r('r5')<-.08,'above 200d':r('d200')>0,'below 200d':r('d200')<0,'near 52w high':d.off>-.05,'yday strong close':d['loc']>.8,'yday weak close':d['loc']<.2,'yday vol 2x':d.vr>2,'yday quiet':d.vr<.7,
    'movers20':d.rk<=20,'movers930':d.rk930<=20,'big candle':d.vx>2,'range used<40%':d.used<.4,'range used>80%':d.used>.8,'tight open':d.orw<.25,'wide open':d.orw>.6,'before 10':d.k<=8,'after 11':d.k>20,
    'A':d.setup=='A','V':d.setup=='V','P':d.setup=='P','B':d.setup=='B','N':d.setup=='N'}
def pick(z,q,top=3):
    x=z[q];x=x[~x.duplicated(['day','s'])];return x[x.groupby('day').cumcount()<top]
def tt(y,day):
    s=y.groupby(day).mean();return s.mean()/s.std()*len(s)**.5 if len(s)>9 and s.std()>0 else 0
def row(z,q,ex,per):
    x=pick(z,q);y=x[ex]-.0012;return dict(n=len(x),t=tt(y,x.day),win=(y>0).mean()*100,**{p:y[x.p==p].mean()*100 for p in per})
def one(a):
    sd,c=a;q=np.logical_and.reduce([F[sd][x] for x in c]);o=[]
    if q[TR[sd]].sum()<400:return o
    z=T[sd];x=pick(z,q);old=x.p.isin(['17-18','19-20'])
    if old.sum()<300:return o
    for ex in('r1','r2','r3'):
        y=x[ex]-.0012;o.append(dict(sd=sd,c=c,ex=ex,n=len(x),nold=old.sum(),t=tt(y[old],x.day[old]),win=(y>0).mean()*100,**{p:y[x.p==p].mean()*100 for p in PE}))
    return o
PE=['17-18','19-20','23-24','26']
if __name__=='__main__':
    d=pd.read_pickle('t.pkl');d=d.sort_values('k',kind='stable');T={s:d[d.sd==s].reset_index(drop=True) for s in(1,-1)};F={s:{k:v.fillna(False).values.astype(bool) for k,v in facts(T[s]).items()} for s in T};TR={s:T[s].p.isin(['17-18','19-20']).values for s in T}
    T={s:T[s][['day','s','p','r1','r2','r3','risk','risk2']] for s in T}
    K=[k for k in F[1] if k!='any'];su=['any','A','V','P','B','N'];K=[k for k in K if k not in su]
    J=[(s,(u,)+c) for s in(1,-1) for u in su for n in(0,1,2) for c in itertools.combinations(K,n)]
    print(len(J))
    with Pool(4) as p:R=pd.DataFrame([r for x in p.imap_unordered(one,J,chunksize=50) for r in x])
    R.to_pickle('grid.pkl');pd.set_option('display.width',220);pd.set_option('display.max_colwidth',80)
    for s in(1,-1):
        x=R[(R.sd==s)&(R['17-18']>0)&(R['19-20']>0)];print('BUY' if s>0 else 'SHORT',(R.sd==s).sum(),'tested',len(x),'pos both');print(x.sort_values('t',ascending=False).head(30).round(2).to_string())
