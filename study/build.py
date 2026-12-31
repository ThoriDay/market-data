import numpy as np,pandas as pd,glob,os,json,sys
from multiprocessing import Pool
def one(f):
    a=np.load(f)['a'];s=os.path.basename(f)[:-4];a=a[np.lexsort((a[:,1],a[:,0]))];M=[];Z=[]
    if not len(a):return M,Z
    dd,st=np.unique(a[:,0],return_index=True);st=np.r_[st,len(a)]
    for d,x,y in zip(dd,st[:-1],st[1:]):
        q=a[x:y]
        if len(q)<60 or q[0,1]!=0:continue
        z=np.full((75,5),np.nan,'f8');z[q[:,1]]=np.c_[q[:,2:6]/100,q[:,6]];c=pd.Series(z[:,3]).ffill().values
        for j in range(3):z[:,j]=np.where(np.isnan(z[:,j]),c,z[:,j])
        z[:,3]=c;z[:,4]=np.nan_to_num(z[:,4])
        if z[:,1].max()/z[:,2].min()>1.6:continue
        t=str(d);M.append((s,f'{t[:4]}-{t[4:6]}-{t[6:]}'));Z.append(z[:72].astype('f4'))
    return M,Z
if __name__=='__main__':
    fs=sorted(glob.glob(sys.argv[1]+'/**/*.npz',recursive=True))
    with Pool(4) as p:R=p.map(one,fs)
    m=pd.DataFrame([x for r in R for x in r[0]],columns=['s','day']);Z=np.array([z for r in R for z in r[1]],'f4');m['n']=np.arange(len(m));print(len(fs),'files',len(m),'stock-days')
    e=pd.read_csv('feat.csv.xz');m['v15']=Z[:,:3,4].sum(1);m=m.sort_values(['s','day']);m['rvol']=m.v15/m.groupby('s').v15.transform(lambda x:x.shift().rolling(14,min_periods=7).mean())
    m=m.merge(e,on=['s','day'],how='inner').sort_values('n').reset_index(drop=True);Z=Z[m.n.values];m['w']='D';m['p']=m.day.str[:4];m['i']=0;m['sec']='?'
    P=sorted(m.p.unique());O,H,L,C,V=[Z[:,:,i] for i in range(5)];e30=C[:,2]
    m['best']=np.maximum(H[:,3:71].max(1)/e30-1,1-L[:,3:71].min(1)/e30)*100
    J=json.load(open('weights.json'));m['r1a']=abs(m.r1);m['r5a']=abs(m.r5);m['mk1a']=abs(m.mk1);m['gapa']=abs(m.gap)
    X=m[['mv10','hl1','vr','r1a','r5a','off','mk1a']].clip(-1,8).fillna(0).values
    sc=lambda X,k:np.c_[np.ones(len(X)),(X-np.array(J[k][0]))/np.array(J[k][1])]@np.array(J[k][2])
    m['score']=sc(X,'a');m['score930']=sc(np.c_[X,m.gapa.values,np.log(m.rvol.clip(.1,20).fillna(1)).values,H[:,:3].max(1)/L[:,:3].min(1)-1],'b')
    g=m.groupby('day');m['rk']=g.score.rank(ascending=False);m['rk930']=g.score930.rank(ascending=False);m['rkmv']=g.mv10.rank(ascending=False);m['rkrv']=g.rvol.rank(ascending=False);m['liq']=(g.lval.rank(ascending=False)<=200)
    print(m.groupby('p').agg(days=('day','nunique'),n=('s','size'),names=('s','nunique')).to_string())
    for n,q in(('all',m.rk>0),('evening top 15',m.rk<=15),('evening top 20',m.rk<=20),('9:30 top 5',m.rk930<=5),('9:30 top 15',m.rk930<=15)):
        print(f'{n:16s} best move',m[q].groupby('p').best.mean().round(2).to_dict(),'2%+ on',m[q].groupby('p').best.apply(lambda x:round((x>=2).mean()*100)).to_dict())
    m.to_pickle('m2.pkl');np.save('Z.npy',Z)
