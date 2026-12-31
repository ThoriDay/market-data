import sys,json,re,time,collections;sys.path.insert(0,'study')
from nse import *; from emit import emit
i,n=int(sys.argv[1]),int(sys.argv[2]);sel=json.load(open('sel.json'))[i::n];lim=int(sys.argv[3]) if len(sys.argv)>3 else 10**9
T0=time.time();c=C(0.9);out=[];cnt=collections.Counter();st=collections.Counter()
K=re.compile(r'Revenue|InterestEarned|^Income|TotalIncome|OtherIncome|FinanceCost|InterestExpended|Depreciation|BeforeTax|BeforeExceptional|Exceptional|ProfitLoss|ProfitOrLoss|OperatingProfit|Provisions|BasicEarn|PaidUpEquity|FaceValue|Borrowings|^Equity|OtherEquity|^Assets$|TotalAssets|DebtEquity|CoverageRatio|OperatingActiv|NonPerforming|Npa|NPA|CapitalAdequacy|^ReturnOn|Inventories|TradeReceivables|NetWorth|CurrentRatio|EmployeeBenefitExp|^Expenses')
f=re.compile(r'<[\w-]+:(\w+)\s([^<>]*?contextRef="([^"]+)"[^<>]*)>\s*(-?[\d.]+(?:[eE][+-]?\d+)?)\s*<')
def ctx(t):
    o={}
    for m in re.finditer(r'<(?:\w+:)?context id="([^"]+)">(.*?)</(?:\w+:)?context>',t,re.S):
        if 'explicitMember' in m[2] or 'typedMember' in m[2]: continue
        o[m[1]]=re.findall(r'\d{4}-\d\d-\d\d',m[2])
    return o
import signal
def late(*a): raise TimeoutError
signal.signal(signal.SIGALRM,late)
for x in sel[:lim]:
    if time.time()-T0>5.3*3600: st['timeout']+=1;continue
    r=c.get(x[4]);code=None if r is None else r.status_code;st[code]+=1
    if code!=200: out.append([x[4].split('/')[-1],code]);continue
    signal.alarm(8)
    try:
        t=r.content.decode('utf8','replace');cx=ctx(t);F={}
        for tag,at,cr,v in f.findall(t):
            if (cr in cx or re.fullmatch(r'(One|Two|Three|Four|Five)[DI]',cr)) and K.search(tag): F.setdefault(cr,{}).setdefault(tag,v);cnt[tag]+=1
        out.append([x[4].split('/')[-1],200,{k:cx.get(k,[]) for k in F},F,re.findall(r'<[\w-]+:(DateOf(?:Start|End)OfReportingPeriod|NatureOfReportStandaloneConsolidated|LevelOfRounding\w*)\s[^<>]*contextRef="([^"]+)"[^<>]*>([^<]+)<',t)])
    except TimeoutError: st['parse too slow']+=1;print('SLOW',x[4],len(r.content),flush=True)
    signal.alarm(0)
print(st,round(time.time()-T0));print(cnt.most_common(150))
if lim<100: print(json.dumps(out)[:6000])
emit(f'resB{i}',json.dumps(out,separators=(',',':')).encode())
