import sys,json;sys.path.insert(0,'study')
from nse import *; from emit import emit
c=C();c.cookies();N={}
def go(u,sy,nm,**p):
    x=c.get(u,params=p).json();x=x if isinstance(x,list) else x['data']
    for r in x: N[r[sy]]=(r.get(nm),r.get('isin'))
for y in range(2018,2025): 
    for a,b in(('01-02','28-02'),('01-08','31-08'),('01-05','31-05')): go(W+'/api/corporates-financial-results','symbol','companyName',index='equities',period='Quarterly',from_date=f'{a}-{y}',to_date=f'{b}-{y}')
for y in (2025,2026):
    for a,b in(('01-05','31-05'),('01-08','31-08'),('20-10','20-11')): go(W+'/api/integrated-filing-results','symbol','cmName',index='equities',type='Integrated Filing- Financials',size=10000,from_date=f'{a}-{y}',to_date=f'{b}-{y}')
t=c.get(sys.argv[1]).content.decode('utf8','replace');i=t.find('context');print(t[i-100:i+900])
i=t.find('ReportingPeriod');print(t[i-100:i+400])
r=c.get(A+'/content/equities/symbolchange.csv');print('chg',r.status_code);emit('chg',r.content)
emit('names',json.dumps(N).encode())
