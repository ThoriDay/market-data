import sys,io,zipfile,datetime as D,pandas as pd;sys.path.insert(0,'study')
from nse import *; from emit import emit
a,b=map(D.date.fromisoformat,sys.argv[1:3]);c=C(0.9);L=[];miss=[]
d=a
while d<=b:
    if d.weekday()<5:
        new=d>=D.date(2024,7,8)
        u=A+(f'/content/fo/BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv.zip' if new else f'/content/historical/DERIVATIVES/{d:%Y}/{d:%b}'.upper().replace('/CONTENT/HISTORICAL','/content/historical')+f'/fo{f"{d:%d%b%Y}".upper()}bhav.csv.zip')
        r=c.get(u,tries=3)
        try:
            z=zipfile.ZipFile(io.BytesIO(r.content));x=pd.read_csv(z.open(z.namelist()[0]))
            if new:
                x=x[x.FinInstrmTp=='STF'];x=pd.DataFrame(dict(s=x.TckrSymb,e=x.XpryDt,o=x.OpnPric,h=x.HghPric,l=x.LwPric,c=x.ClsPric,st=x.SttlmPric,oi=x.OpnIntrst,n=x.TtlTradgVol,lot=x.NewBrdLotQty))
            else:
                x=x[x.INSTRUMENT=='FUTSTK'];x=pd.DataFrame(dict(s=x.SYMBOL,e=pd.to_datetime(x.EXPIRY_DT,format='%d-%b-%Y').dt.strftime('%Y-%m-%d'),o=x.OPEN,h=x.HIGH,l=x.LOW,c=x.CLOSE,st=x.SETTLE_PR,oi=x.OPEN_INT,n=x.CONTRACTS,lot=0))
            x=x.sort_values(['s','e']).groupby('s').head(2);x.insert(0,'d',f'{d:%Y%m%d}');L.append(x)
        except Exception as e: miss.append((str(d),None if r is None else r.status_code))
    d+=D.timedelta(days=1)
x=pd.concat(L).sort_values(['s','e','d']);print(len(x),x.d.nunique(),'missing',miss)
emit('fut'+sys.argv[1],x.to_csv(index=False).encode())
