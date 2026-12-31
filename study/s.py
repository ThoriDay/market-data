import pandas as pd,numpy as np,csv
m=pd.read_pickle('m2.pkl').reset_index(drop=True);Z=np.load('Z.npy');fo=set(open('fo.txt').read().split());sec={x['symbol']:x['sector'] for x in csv.DictReader(open('../ref/sectors.csv'))}
keep=m.s.isin(fo).values;ix=np.where(keep)[0];m=m[keep].copy();m['z']=ix;m['sec']=m.s.map(sec).fillna('?')
g=m.groupby('day');sm=m.groupby(['day','sec']).r1.transform('mean');n=m.groupby(['day','sec']).r1.transform('size');al=g.r1.transform('mean');m['rel']=m.r1-np.where(n>2,sm,al)
R=lambda c:g[c].rank(pct=True)-.5
m['rel_']=m.rel;g=m.groupby('day');m['T']=-.14*R('r1')-.13*R('rel_')+.18*R('loc')-.21*R('hl1')-.08*R('mv10');m['rs']=m.groupby('day')['T'].rank();m['gx']=m.gap-m.groupby('day').gap.transform('mean')
def run(nm,q,k0,k1,cost=.0012,orlow=False):
    o_=[]
    for r in m[q].itertuples():
        o,h,l,c,v=Z[r.z].T.astype('f8');vw=np.cumsum((h+l+c)/3*v)/np.maximum(np.cumsum(v),1);lo=l[:3].min()
        k=next((k for k in range(k0,k1+1) if c[k]<vw[k] and (not orlow or c[k]<lo)),None)
        if k is None:continue
        e=c[k];s=max(h[:k+1].max(),e*1.003);x=-(c[70]/e-1);hit=np.where(h[k+1:71]>=s)[0]
        if len(hit):j=k+1+hit[0];x=-(max(s,o[j])/e-1)
        o_.append((r.p,r.day,k,x-cost,s/e-1))
    if len(o_)<5:print(nm,'few');return
    d=pd.DataFrame(o_,columns='p day k r risk'.split()).sort_values(['day','k'],kind='stable');d=d[d.groupby('day').cumcount()<3];s=d.groupby('day').r.mean()
    print(f'{nm:38s} n{len(d):5d}',d.groupby('p').r.mean().mul(100).round(2).to_dict(),'all',round(d.r.mean()*100,2),'t',round(s.mean()/s.std()*len(s)**.5,1),'win',round((d.r>0).mean()*100),'stop%',round(d.risk.median()*100,1))
S=(m.rs<=10)&(m.gx>.005)&(m.gap<.05);V=(m.rvol>5)&(m.gx>.005)
print('S CHECK');run('S as in the brief',S,0,3);run('S2 as in the brief',S,5,32,orlow=True);run('S with volume>5x, 9:30-12',S&V,2,32);run('S without volume>5x',S&~V,0,3)
run('TRAP simple entry, F&O',V,2,32);run('TRAP simple, cost .16',V,2,32,.0016);run('TRAP simple, cost .28',V,2,32,.0028);m['rf']=m.groupby('day').score.rank(ascending=False);run('TRAP simple, on F&O movers 30',V&(m.rf<=30),2,32);run('TRAP simple, not on movers 30',V&(m.rf>30),2,32);run('TRAP simple, stretched top 40',V&(m.rs<=40),2,32)
