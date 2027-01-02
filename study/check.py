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
with ThreadPoolExecutor(2) as p: D={s:x for s,x in p.map(one,S10+['KEI','PATANJALI']) if x}
print('have',len(D),'with',T,sum(T in x for x in D.values()))

for s in S10: 
    q=D[s][T];c=B['stocks'][s]['close'];g=(q[0][1]/c-1)*100
    print('OPEN',s,'official',c,'open',q[0][1],'gap%.2f'%g,'vs nifty(-0.41) %+.2f'%(g+.41),'| vs last trades %+.2f'%((q[0][1]/D[s]['2026-12-31'][-1][4]-1)*100+.21),'15:10',q[70][4])
q=one('CUPID')[1][T];pv=vol=0
for k,o,h,l,c,v in q:
    pv+=(h+l+c)/3*v;vol+=v
    print('CUP %02d:%02d'%divmod(555+(k+1)*5,60),o,h,l,c,'vwap%.1f'%(pv/vol))
