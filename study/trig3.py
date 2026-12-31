import pandas as pd,numpy as np,warnings;warnings.filterwarnings('ignore')
from multiprocessing import Pool
m=pd.read_pickle('m2.pkl');Z=np.load('Z.npy');n=len(m)
O,H,L,C,V=[Z[:,:,i].astype('f8') for i in range(5)];tp=(H+L+C)/3;VW=np.cumsum(tp*V,1)/np.maximum(np.cumsum(V,1),1)
op=O[:,0];pc=op/(1+m.gap.values);RS=C/op[:,None]-1
key=pd.factorize(m.p+m.day)[0];nk=key.max()+1;cnt=np.bincount(key)
MK=np.array([np.bincount(key,RS[:,k])/cnt for k in range(72)]).T;BR=np.array([np.bincount(key,(RS[:,k]>0)*1.)/cnt for k in range(72)]).T;MG=np.bincount(key,m.gap.values)/cnt
mv=m.mv10.values
def f(i):
    o,h,l,c,v=Z[i].T.astype('f8');vw=VW[i];ohi,olo=h[:3].max(),l[:3].min();mid=(ohi+olo)/2;out=[];mk=MK[key[i]]
    vb=v.mean()
    def add(nm,sd,k):
        e=c[k];far=l[k] if sd>0 else h[k];st=min(far,mid) if sd>0 else max(far,mid)
        if sd*(e-st)<.005*e:st=e*(1-sd*.005)
        if sd*(e-st)>.03*e:return
        dh=l[:k+1].min() if sd>0 else h[:k+1].max()
        def sim(s):
            for q in range(k+1,71):
                if (l[q]<=s if sd>0 else h[q]>=s):
                    x=min(s,o[q]) if sd>0 else max(s,o[q]);return sd*(x/e-1)
            return sd*(c[70]/e-1)
        s2=dh if sd*(e-dh)>=.003*e else e*(1-sd*.003);r1=sim(e*(1-sd*.03));r2=sim(s2);risk=abs(e-st)/e
        out.append((i,nm,sd,k,r1,r2,sd*(c[70]/e-1),risk,abs(e-s2)/e,sd*(c[k]/o[0]-1),sd*(c[k]/o[0]-1-mk[k]),sd*(e/vw[k]-1),(h[:k+1].max()-l[:k+1].min())/e/max(mv[i],.005),(ohi-olo)/e/max(mv[i],.005),v[k]/max(v[:k].mean(),1),sd*mk[k],(BR[key[i],k]-.5)*sd,sd*(c[k]-o[k])/max(h[k]-l[k],1e-9)))
    for sd in(1,-1):
        ab=[k for k in range(3,33) if (c[k]>ohi and c[k]>vw[k] if sd>0 else c[k]<olo and c[k]<vw[k])]
        if ab:add('A',sd,ab[0])
        cr=[k for k in range(2,33) if (sd*(c[k]-vw[k])>0 and sd*(c[k-1]-vw[k-1])<=0)]
        if cr:add('V',sd,cr[0])
        if sd*(c[2]-vw[2])>0:add('N',sd,2)
        # pullback: moved 0.35x normal range from open in our direction, then touches VWAP, then closes back beyond previous candle
        ext=0;touch=False
        for k in range(3,45):
            ext=max(ext,sd*(c[k-1]/o[0]-1))
            if ext>.35*mv[i]:
                if (l[k]<=vw[k]*1.001 if sd>0 else h[k]>=vw[k]*.999):touch=True
                if touch and (c[k]>h[k-1] and c[k]>vw[k] if sd>0 else c[k]<l[k-1] and c[k]<vw[k]):add('P',sd,k);break
        p=pc[i]
        if sd*(o[0]-p)<=0:
            b=[k for k in range(3,33) if sd*(c[k]-p)>0 and sd*(c[k]-vw[k])>0]
            if b and sd*(o[0]/p-1)<-.002:add('B',sd,b[0])
    return out
if __name__=='__main__':
    with Pool(4) as p:R=[x for r in p.imap(f,range(n),chunksize=2000) for x in r]
    d=pd.DataFrame(R,columns='i setup sd k r1 r2 r3 risk risk2 rs rsx vwd used orw vx mkt br body'.split())
    b=m.iloc[d.i.values].reset_index(drop=True)
    for c in('p','day','s','rk','rk930','rkrv','rkmv','rvol','mv10','vr','loc','lval','L1','L2','L9','L10','L11','L12','score','score930','liq'):d[c]=b[c].values
    d['yr']=b.r1.values*d.sd.values
    d['r3d']=b.r3.values*d.sd.values
    for c in('gap','r5','r20','mom','off','d20','d200','mk1'):d[c]=b[c].values*d.sd.values if c!='off' else b[c].values
    d['gapx']=(b.gap.values-MG[key[d.i.values]])*d.sd.values;d.to_pickle('t.pkl');print(len(d))
