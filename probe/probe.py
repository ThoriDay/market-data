"""Report which public market data sources this runner can read. Reads only; prints status and the first bytes."""
import requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
      "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9", "Referer": "https://www.nseindia.com/"}
s = requests.Session(); s.headers.update(UA)
A = "https://nsearchives.nseindia.com"
U = [A + "/products/content/sec_bhavdata_full_28122026.csv", A + "/products/content/sec_bhavdata_full_29122026.csv",
     A + "/content/indices/ind_close_all_28122026.csv",
     A + "/content/fo/BhavCopy_NSE_FO_0_0_0_20261228_F_0000.csv.zip",
     A + "/content/nsccl/fao_participant_oi_28122026.csv", A + "/content/fo/fo_secban.csv",
     A + "/content/equities/sec_list.csv", A + "/content/fo/fo_mktlots.csv",
     "https://www.nseindia.com/api/fiidiiTradeReact", "https://www.nseindia.com/api/event-calendar?index=equities",
     "https://api.upstox.com/v2/historical-candle/NSE_INDEX%7CNifty%2050/day/2026-12-29/2026-12-15",
     "https://api.upstox.com/v3/historical-candle/NSE_INDEX%7CNifty%2050/minutes/5/2026-12-29/2026-12-28",
     "https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI?interval=1d&range=5d",
     "https://www.niftytrader.in/gift-nifty-live-chart"]
for u in U:
    try:
        r = s.get(u, timeout=20); b = r.content
        print("##", r.status_code, len(b), u, "\n   ", b[:500] if r.status_code == 200 and b[:2] not in (b"PK", b"\x1f\x8b") else b[:60], flush=True)
    except Exception as e:
        print("##ERR", u, repr(e)[:150], flush=True)
