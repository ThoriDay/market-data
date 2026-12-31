"""Polite NSE client: one session, paced, backs off when refused."""
import time, requests
W="https://www.nseindia.com"; A="https://nsearchives.nseindia.com"
P=W+"/companies-listing/corporate-filings-financial-results"
class C:
    def __init__(s, gap=1.0):
        s.gap=gap; s.t=0; s.new()
    def new(s):
        s.s=requests.Session(); s.s.headers.update({"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36","Accept":"*/*","Accept-Language":"en-US,en;q=0.9","Referer":P})
    def cookies(s):
        try: s.s.get(P,timeout=30)
        except Exception: pass
    def get(s,u,tries=4,**k):
        r=None
        for i in range(tries):
            w=s.gap-(time.time()-s.t)
            if w>0: time.sleep(w)
            s.t=time.time()
            try:
                r=s.s.get(u,timeout=40,**k)
                if r.status_code in (200,404): return r
            except Exception: pass
            time.sleep(5*(i+1)**2); s.new()
            if u.startswith(W): s.cookies()
        return r
