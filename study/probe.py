import sys,json;sys.path.insert(0,'study')
from nse import *
c=C();c.cookies()
def j(u,**p):
    r=c.get(u,params=p)
    try:x=r.json()
    except Exception:print('BAD',p,None if r is None else (r.status_code,r.text[:200]));return []
    x=x if isinstance(x,list) else x.get('data',x);print(u.split('/')[-1],p,'n=',len(x));print(json.dumps(x[0] if x else None)[:1500]);return x
F=W+'/api/corporates-financial-results'
a=j(F,index='equities',period='Quarterly',from_date='01-02-2022',to_date='15-02-2022')
b=j(F,index='equities',period='Quarterly',from_date='01-08-2019',to_date='31-08-2019')
j(F,index='equities',period='Quarterly',from_date='01-01-2021',to_date='31-12-2021')
g=j(W+'/api/integrated-filing-results',index='equities',type='Integrated Filing- Financials',from_date='01-08-2025',to_date='15-08-2025',size=5000)
j(W+'/api/corporates-corporateActions',index='equities',from_date='01-01-2022',to_date='31-12-2022')
for L in (a,b,g):
    for x in [x for x in L if str(x.get('xbrl','')).endswith('xml')][:2]:
        r=c.get(x['xbrl']);print('XBRL',x['xbrl'],r.status_code,len(r.content));open('out_'+x['xbrl'].split('/')[-1],'wb').write(r.content)
for u in ('/content/historical/DERIVATIVES/2020/JAN/fo03JAN2020bhav.csv.zip','/content/historical/DERIVATIVES/2024/MAR/fo04MAR2024bhav.csv.zip','/content/fo/BhavCopy_NSE_FO_0_0_0_20250303_F_0000.csv.zip'):
    r=c.get(A+u);print(u,r.status_code,len(r.content))
