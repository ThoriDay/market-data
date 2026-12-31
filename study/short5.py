import numpy as np,pandas as pd,glob,os,sys
from multiprocessing import Pool
def one(f):
    a=np.load(f)['a'];s=os.path.basename(f)[:-4];a=a[np.lexsort((a[:,1],a[:,0]))];R=[]
    if not len(a):return R
    d,st=np.unique(a[:,0],return_index=True);st=np.r_[st,len(a)]
    for t,x,y in zip(d,st[:-1],st[1:]):
        q=a[x:y];k=q[:,1];m=(k>=1)&(k<=69)
        if len(q)<60 or k[0]!=0 or not (k==1).any():continue
        z=q[m];e=z[0,2]
        if z[:,3].max()/z[:,4].min()>1.6 or e<=0:continue
        r=lambda stop:(lambda h:max(stop*e,z[h[0],2]) if len(h) else z[-1,5])(np.nonzero(z[:,3]>=stop*e)[0])
        o=q[0,2];R.append((s,int(t),100*(1-r(1.03)/e),100*(1-z[-1,5]/e),100*(1-e/o)))
    return R
if __name__=='__main__':
    with Pool(4) as p:M=pd.DataFrame([x for r in p.map(one,sorted(glob.glob(sys.argv[1]+'/**/*.npz',recursive=True))) for x in r],columns=['s','d','x','nostop','first5'])
    L=pd.read_csv('study/days4.csv.xz').drop_duplicates(['s','d']);M=M.merge(L,on=['s','d'],how='left');b=M.b==1;bad=M.z<=-1.5;new=M.age<=10
    print('stock-days',len(M),'matched list days',M.z.notna().sum(),'weak+falling',b.sum())
    G={'1 MAIN weak+falling, bad surprise, 0-10':b&bad&new,'2 weak+falling, bad surprise, 11-65':b&bad&~new,'3 weak+falling all':b,'4 weak+falling, not bad surprise':b&(M.z>-1.5),'5 any stock, bad surprise, 0-10':bad&new,'6 every stock':M.x==M.x,'today four names, in group 3':b&M.s.isin(['PIIND','KAYNES','SUZLON','UPL'])}
    for n,m in G.items():
        v=M[m];D=v.groupby('d')[['x','nostop','first5']].mean();h=D.index<20250101;t=lambda c:(D.x.mean()-c)/D.x.std()*len(D)**.5
        yr=(D.x-.28).groupby(D.index//10000).mean().round(2).to_dict()
        print(f"@@R {n}: trades {len(v)} stocks {v.s.nunique()} days {len(D)} | net.12 {D.x.mean()-.12:+.3f} t {t(.12):+.1f} | net.28 {D.x.mean()-.28:+.3f} t {t(.28):+.1f} | half1 {D.x[h].mean()-.28:+.2f} half2 {D.x[~h].mean()-.28:+.2f} | per trade net.28 {v.x.mean()-.28:+.3f} win {(v.x>.28).mean():.2f} | nostop net.28 {D.nostop.mean()-.28:+.3f} | 9:15-9:20 part {D.first5.mean():+.3f} | {yr}")
