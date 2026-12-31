"""One-time study download: 5-minute candles since Jan 2022 from Upstox's public history. Stays under its published limit."""
import csv, io, sys, time, os
from datetime import date, timedelta
import numpy as np, requests
part, parts = int(sys.argv[1]), int(sys.argv[2])
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"; S.headers["Accept"] = "application/json"
t = S.get("https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv", timeout=30).text
isin = {r["SYMBOL"].strip(): r[" ISIN NUMBER"].strip() for r in csv.DictReader(io.StringIO(t))}
syms = [s for s in open("study/syms.txt").read().split()][part::parts]
os.makedirs("out", exist_ok=True); miss = []; bad = 0; last = 0; t0 = time.time()
for s in syms:
    if s not in isin: miss.append(s); continue
    days, rows = [], []
    y, m = 2022, 1; empty = 0
    while (y, m) <= (2026, 12):
        a = date(y, m, 1); b = (a + timedelta(32)).replace(day=1) - timedelta(1)
        u = f"https://api.upstox.com/v3/historical-candle/NSE_EQ%7C{isin[s]}/minutes/5/{b}/{a}"
        for k in range(5):
            time.sleep(max(0, last + 0.95 - time.time())); last = time.time()
            try:
                r = S.get(u, timeout=25)
                if r.status_code == 200: break
                if r.status_code == 429: time.sleep(60 * (k + 1))
                elif r.status_code == 400: break
            except requests.RequestException: time.sleep(5)
        c = r.json()["data"]["candles"] if r.status_code == 200 else []
        if r.status_code != 200: bad += 1; print(s, a, r.status_code, r.text[:120], flush=True)
        for x in c:
            h = int(x[0][11:13]) * 60 + int(x[0][14:16]) - 555
            if 0 <= h < 375: rows.append((int(x[0][:10].replace("-", "")), h // 5, *[round(v * 100) for v in x[1:5]], x[5]))
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    if rows: np.savez_compressed(f"out/{s}.npz", a=np.array(rows, "i8"))
    print(s, len(rows), round(time.time() - t0), flush=True)
print("not listed now:", miss, "| failed calls:", bad)
