from build_brief import *
for t in ["^GSPC","^IXIC","ES=F","^N225","^KS11","^HSI","INR=X","^TNX","BZH27.NYM"]:
    a=get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?interval=1d&range=1d").json()["chart"]["result"][0]["meta"]
    j=get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?interval=30m&range=5d").json()["chart"]["result"][0]
    off=j["meta"].get("gmtoffset",0); L={}
    for ts,c in zip(j["timestamp"],j["indicators"]["quote"][0]["close"]):
        if c: L[str((datetime.fromtimestamp(ts,timezone.utc)+timedelta(seconds=off)).date())]=round(c,2)
    print("PB",t,a["regularMarketPrice"],"chartPrev",a.get("chartPreviousClose"),"prev",a.get("previousClose"),L)
