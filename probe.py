from build_brief import *
hol=holidays(); d=date(2026,12,29); H={}
for c in candles(NK,"minutes/5",d-timedelta(28),d):
    if c[0][11:16]=="15:25": H[c[0][:10]]=c[4]
D={c[0][:10]:c[4] for c in candles(NK,"days/1",d-timedelta(35),d)}
D[str(d)]=25274.85; H[str(d)]=25223.85
for k in sorted(H):
    y=date.fromisoformat(k)
    try: f=fo_file(y)
    except Exception as e: continue
    for x in [x for x in f if x["TckrSymb"]=="NIFTY" and x["FinInstrmTp"]=="IDF"][:3]:
        e=(date.fromisoformat(x["XpryDt"])-y).days
        if 8<e<45: print("PB",k,e,x["ClsPric"],D.get(k),H[k],"off %.0f last %.0f carry %.0f"%(num(x["ClsPric"])-D[k],num(x["ClsPric"])-H[k],D[k]*.065*e/365))
