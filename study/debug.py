import sys,json;sys.path.insert(0,'study')
from nse import *
c=C();c.cookies()
B=A+'/corporate/xbrl/'
for f in sys.argv[1:]:
    t=c.get(f).content.decode('utf8','replace');i=t.find('OneD');j=t.find('RevenueFromOperations')
    print('##',f.split('/')[-1],len(t));print(t[max(0,i-200):i+500]);print('----');print(t[j-60:j+400])
for s in ('HEG','MCX','SPICEJET','CENTURYTEX','ABREL','ZOMATO','ETERNAL','AKZOINDIA','LTI','HBLPOWER'):
    for u,p in((W+'/api/corporates-financial-results',dict(period='Quarterly')),(W+'/api/integrated-filing-results',dict(type='Integrated Filing- Financials',size=500))):
        r=c.get(u,params=dict(index='equities',symbol=s,**p))
        try:
            x=r.json();x=x if isinstance(x,list) else x['data'];print(s,len(x),sorted({(y['symbol'],y.get('toDate') or y.get('qe_Date')) for y in x},key=str)[:3])
        except Exception as e: print(s,'ERR',r.status_code,r.text[:100])
