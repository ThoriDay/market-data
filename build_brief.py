"""Build data/brief.json: every number the morning brief needs, each with its date checked.

Sources: NSE's own daily files (prices, indices, F&O open interest, participant positions, ban list, price bands),
NSE's results calendar and announcements, Upstox public candles (Nifty 5-minute), Yahoo (US, Asia, Brent, USD/INR).
A number whose date is not the previous session is dropped and listed under "problems", never passed on as fresh.
"""
import csv
import io
import json
import os
import re
import sys
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from statistics import mean, median

import requests

IST = timezone(timedelta(hours=5, minutes=30))
A = "https://nsearchives.nseindia.com"
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
                  "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9", "Referer": "https://www.nseindia.com/"})
problems = []


def clock():
    """Now in IST. BRIEF_NOW=2026-12-29T07:02 replays an earlier morning for a test."""
    t = os.environ.get("BRIEF_NOW")
    return datetime.fromisoformat(t).replace(tzinfo=IST) if t else datetime.now(IST)


def get(url, tries=3, **kw):
    for i in range(tries):
        try:
            r = S.get(url, timeout=25, **kw)
            if r.status_code == 200:
                return r
            if r.status_code == 404:
                return None
        except requests.RequestException:
            pass
        time.sleep(2 * (i + 1))
    return None


def num(x):
    try:
        return float(str(x).strip().replace(",", ""))
    except ValueError:
        return None


def section(name, fn, *a):
    """Run one part; a failure is recorded and the rest carries on."""
    try:
        out = fn(*a)
        if not out:
            raise ValueError("no data")
        return out
    except Exception as e:
        problems.append(f"{name}: {type(e).__name__} {str(e)[:120]}")
        return None


def rows(text):
    r = csv.DictReader(io.StringIO(text), skipinitialspace=True)
    r.fieldnames = [f.strip() for f in r.fieldnames]
    return [{k: (v or "").strip() for k, v in x.items() if k} for x in r]


# ---------- which session is "yesterday"
def holidays():
    j = get("https://www.nseindia.com/api/holiday-master?type=trading").json()
    return {datetime.strptime(x["tradingDate"], "%d-%b-%Y").date() for x in j["CM"]}


def step(d, n, hol):
    d += timedelta(n)
    while d.weekday() > 4 or d in hol:
        d += timedelta(n)
    return d


# ---------- stocks
RATIOS = [1 / n for n in (2, 3, 4, 5, 6, 10, 20)] + [2 / 3, 3 / 4, 2 / 5, 4 / 5, 5 / 6]


def bhav(d):
    r = get(f"{A}/products/content/sec_bhavdata_full_{d:%d%m%Y}.csv")
    if r is None:
        return None
    out = {}
    for x in rows(r.text):
        if x["SERIES"] == "EQ" and x["DATE1"] == f"{d:%d-%b-%Y}":
            v = [num(x[k]) for k in ("PREV_CLOSE", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "LAST_PRICE", "CLOSE_PRICE", "TURNOVER_LACS")]
            if None not in v and v[5] > 0:
                out[x["SYMBOL"]] = v
    return out or None


def stocks(sessions, fo, sect):
    """sessions: list of (date, {sym: row}) oldest first; the last one is the previous session."""
    last = sessions[-1][1]
    nf = {}
    for s, r in last.items():
        turn = r[6] / 100
        if turn < 40 or r[5] < 20:
            continue
        h = [(d, x[s]) for d, x in sessions if s in x]
        if len(h) < 12:
            continue
        f, split = 1.0, None      # walk back; a split or bonus shows as open / previous close near a simple ratio
        bars = []
        for i in range(len(h) - 1, -1, -1):
            d, (pc, o, hi, lo, lt, c, tv) = h[i]
            bars.append((o * f, hi * f, lo * f, lt * f, c * f, tv / 100))
            q = o / pc if pc else 1
            near = min(RATIOS, key=lambda z: abs(z - q))
            if q < 0.86 and abs(near / q - 1) < 0.06:
                f *= near
                split = split or str(d)
        bars.reverse()
        c = [b[4] for b in bars]
        o, hi, lo, lt, cl, tv = bars[-1]
        n10 = bars[-10:]
        nf[s] = dict(
            sector=sect.get(s, "?"), fo=s in fo, close=round(cl, 2), last=round(lt, 2), high=hi, low=lo,
            chg=round((cl / c[-2] - 1) * 100, 2), chg5=round((cl / c[-6] - 1) * 100, 2),
            close_loc=round((lt - lo) / (hi - lo) * 100) if hi > lo else None,
            move10=round(mean((b[1] - b[2]) / b[4] for b in n10) * 100, 2),
            sma20=round(mean(c[-20:]), 2), turnover_cr=round(tv),
            turn_x=round(tv / max(median(b[5] for b in n10), 1), 1), split=split)
    return nf


def sectors(st):
    g = {}
    for x in st.values():
        if x["turnover_cr"] >= 40 and x["sector"] != "?":
            g.setdefault(x["sector"], []).append(x)
    out = [dict(sector=k, n=len(v), chg=round(median(x["chg"] for x in v), 2), chg5=round(median(x["chg5"] for x in v), 2),
                up=round(100 * sum(x["chg"] > 0 for x in v) / len(v))) for k, v in g.items() if len(v) >= 4]
    return sorted(out, key=lambda z: z["chg"])


# ---------- F&O file: walls, PCR, max pain, futures basis, contract prices
def fo_file(d):
    r = get(f"{A}/content/fo/BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv.zip")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    x = rows(z.read(z.namelist()[0]).decode())
    if x[0]["TradDt"] != str(d):
        raise ValueError(f"file is for {x[0]['TradDt']}")
    return x


def options(fo, for_day):
    ix = [x for x in fo if x["TckrSymb"] == "NIFTY"]
    spot = num(next(x for x in ix if x["UndrlygPric"])["UndrlygPric"])
    fut = sorted((x["XpryDt"], num(x["ClsPric"]), num(x["LastPric"]), num(x["SttlmPric"])) for x in ix if x["FinInstrmTp"] == "IDF" and x["XpryDt"] >= str(for_day))
    out = dict(spot_close=spot, futures=[dict(expiry=e, close=c, last=l, settle=t) for e, c, l, t in fut[:2]], chains=[])
    exps = [e for e in sorted({x["XpryDt"] for x in ix if x["FinInstrmTp"] == "IDO"}) if e >= str(for_day)][:2]
    for e in exps:
        k = {}
        for x in ix:
            if x["FinInstrmTp"] == "IDO" and x["XpryDt"] == e:
                k.setdefault(num(x["StrkPric"]), {})[x["OptnTp"]] = (num(x["OpnIntrst"]) or 0, num(x["ChngInOpnIntrst"]) or 0, num(x["ClsPric"]) or 0, x["NewBrdLotQty"])
        k = {a: b for a, b in k.items() if "CE" in b and "PE" in b}
        lot = int(float(next(iter(k.values()))["CE"][3]))
        co, po = sum(b["CE"][0] for b in k.values()), sum(b["PE"][0] for b in k.values())
        co0, po0 = co - sum(b["CE"][1] for b in k.values()), po - sum(b["PE"][1] for b in k.values())
        pain = min(k, key=lambda p: sum(b["CE"][0] * max(p - a, 0) + b["PE"][0] * max(a - p, 0) for a, b in k.items()))
        atm = min(k, key=lambda a: abs(a - spot))
        near = {a: b for a, b in k.items() if abs(a - spot) <= 700}
        top = lambda t, side: [dict(strike=int(a), oi_lakh=round(b[t][0] / 1e5, 1), chg_lakh=round(b[t][1] / 1e5, 1))
                               for a, b in sorted(near.items(), key=lambda q: -q[1][t][0]) if (a - spot) * side >= 0][:3]
        out["chains"].append(dict(
            expiry=e, lot=lot, pcr=round(po / co, 2) if co else None, pcr_before=round(po0 / co0, 2) if co0 > 0 and po0 > 0 else None,
            max_pain=int(pain), call_walls=top("CE", 1), put_walls=top("PE", -1), atm=int(atm),
            straddle=round(k[atm]["CE"][2] + k[atm]["PE"][2], 1),
            prices={str(int(a)): [b["CE"][2], b["PE"][2]] for a, b in sorted(k.items()) if abs(a - spot) <= 500 and a % 50 == 0}))
    return out


def participants(d):
    r = get(f"{A}/content/nsccl/fao_participant_oi_{d:%d%m%Y}.csv")
    t = r.text.splitlines()
    if f"{d:%b} {d.day:02d}, {d.year}" not in t[0]:
        raise ValueError(f"file header says {t[0][:90]}")
    out = {}
    for x in rows("\n".join(t[1:])):
        n = x["Client Type"]
        if n in ("FII", "Client", "Pro", "DII"):
            v = {k: num(z) or 0 for k, z in x.items() if k != "Client Type"}
            lo, sh = v["Future Index Long"], v["Future Index Short"]
            out[n] = dict(index_fut_long_pct=round(100 * lo / (lo + sh), 1),
                          index_call_net=int(v["Option Index Call Long"] - v["Option Index Call Short"]),
                          index_put_net=int(v["Option Index Put Long"] - v["Option Index Put Short"]))
    return out


def cash_flows(d):
    j = get("https://www.nseindia.com/api/fiidiiTradeReact").json()
    out = {("FII" if x["category"].startswith("FII") else "DII"): num(x["netValue"]) for x in j if x["date"] == f"{d:%d-%b-%Y}"}
    if len(out) != 2:
        raise ValueError(f"latest is {j[0]['date']}")
    return out


def indices(d, d5):
    out, five = {}, {}
    for day, into in ((d, out), (d5, five)):
        r = get(f"{A}/content/indices/ind_close_all_{day:%d%m%Y}.csv")
        for x in rows(r.text if r else ""):
            if x["Index Date"] == f"{day:%d-%m-%Y}":
                into[x["Index Name"]] = (num(x["Closing Index Value"]), num(x["Change(%)"]))
    want = ["Nifty 50", "Nifty Bank", "Nifty IT", "Nifty Auto", "Nifty Metal", "Nifty Pharma", "Nifty FMCG", "Nifty PSU Bank", "Nifty Private Bank",
            "Nifty Realty", "Nifty Energy", "Nifty Media", "Nifty Financial Services", "Nifty Oil & Gas", "Nifty Consumer Durables", "Nifty Midcap 100", "Nifty Smallcap 100", "India VIX"]
    return {k: dict(close=out[k][0], chg=out[k][1], chg5=round((out[k][0] / five[k][0] - 1) * 100, 2) if k in five and five[k][0] else None) for k in want if k in out}


# ---------- Nifty from Upstox public candles
def candles(key, unit, a, b):
    r = get(f"https://api.upstox.com/v3/historical-candle/{key}/{unit}/{b}/{a}")
    return sorted(r.json()["data"]["candles"])


NK, VK = "NSE_INDEX%7CNifty%2050", "NSE_INDEX%7CIndia%20VIX"


def nse_day(name, d):
    """One index's official candle for the day, from NSE's own closing file. None if it isn't out."""
    r = get(f"{A}/content/indices/ind_close_all_{d:%d%m%Y}.csv")
    for x in rows(r.text if r else ""):
        if x["Index Name"] == name and x["Index Date"] == f"{d:%d-%m-%Y}":
            v = [num(x[k + " Index Value"]) for k in ("Open", "High", "Low", "Closing")]
            return None if None in v else [f"{d}T00:00", *v]


def five_min_backup(d):
    """The day's 5-minute candles when Upstox's history doesn't hold them yet: its same-day feed, then our own saved copy."""
    try:
        q = sorted(get(f"https://api.upstox.com/v3/historical-candle/intraday/{NK}/minutes/5").json()["data"]["candles"])
    except Exception:
        q = []
    q = [c for c in q if c[0][:10] == str(d) and "09:15" <= c[0][11:16] <= "15:25"]
    if len(q) < 70 and os.path.exists("data/intraday/NIFTY50.csv"):
        with open("data/intraday/NIFTY50.csv") as f:
            q = [[r[0], *map(float, r[1:5])] for r in csv.reader(f) if r[0][:10] == str(d) and "09:15" <= r[0][11:16] <= "15:25"]
    return [(c[0][11:16], *c[1:5]) for c in q]


def nifty(d, hist):
    day = [c for c in candles(NK, "days/1", d - timedelta(120), d) if c[0][:10] <= str(d)]
    if day[-1][0][:10] != str(d):      # Upstox adds the day late: use NSE's closing file
        x = nse_day("Nifty 50", d)
        day += [x] if x else []
    if day[-1][0][:10] != str(d):
        raise ValueError(f"daily candles end {day[-1][0][:10]}")
    b = {}
    for c in candles(NK, "minutes/5", d - timedelta(28), d):
        t = c[0][11:16]
        if "09:15" <= t <= "15:25":
            b.setdefault(c[0][:10], []).append((t, *c[1:5]))
    if len(b.get(str(d), [])) < 70:
        q = five_min_backup(d)
        if q:
            b[str(d)] = q
    if max(b) != str(d) or len(b[str(d)]) < 70:
        raise ValueError(f"5-minute candles end {max(b)}")
    ds = sorted(b)
    hi, lo = max(x[2] for x in b[ds[-1]]), min(x[3] for x in b[ds[-1]])
    rng = {k: max(x[2] for x in b[k]) - min(x[3] for x in b[k]) for k in ds}
    last = b[ds[-1]][-1][4]
    cl = [c[4] for c in day]
    o45 = [max(x[2] for x in b[k][:6]) - min(x[3] for x in b[k][:6]) for k in ds[-14:]]
    band = {}
    for t, nm in (("09:55", "10:00"), ("10:25", "10:30"), ("10:55", "11:00"), ("11:25", "11:30"), ("11:55", "12:00"), ("12:55", "13:00")):
        v = [abs(x[4] - b[k][0][1]) for k in ds[-14:] for x in b[k] if x[0] == t]
        band[nm] = round(mean(v))
    loc = (last - lo) / (hi - lo)
    out = dict(date=str(d), open=day[-1][1], official_close=cl[-1], prev_close=cl[-2], chg=round((cl[-1] / cl[-2] - 1) * 100, 2), traded_high=hi, traded_low=lo, last_trade=last,
               close_loc=round(loc * 100), range=round(rng[ds[-1]]), adr10=round(mean(rng[k] for k in ds[-10:])), or45_avg=round(mean(o45)), or45_min=round(min(o45)), or45_max=round(max(o45)),
               atr5=round(mean(x[2] - x[3] for k in ds[-5:] for x in b[k]), 1), vwap_time=round(mean((x[2] + x[3] + x[4]) / 3 for x in b[ds[-1]]), 1), usual_move=band,
               sma20=round(mean(cl[-20:]), 1), sma20_5ago=round(mean(cl[-25:-5]), 1), sma50=round(mean(cl[-50:]), 1), chg5=round((cl[-1] / cl[-6] - 1) * 100, 2),
               high5=max(c[2] for c in day[-5:]), low5=min(c[3] for c in day[-5:]), high20=max(c[2] for c in day[-20:]), low20=min(c[3] for c in day[-20:]),
               last5=[[c[0][:10], *c[1:5]] for c in day[-5:]])
    out["yb_long"], out["yb_short"] = round(hi + 12, 1), round(lo - 12, 1)
    # what followed similar days (same close location, by size of gap)
    H = {x["day"]: [num(x[k]) for k in ("o", "h", "l", "c", "h45", "l45", "c1520")] for x in hist}
    for k in ds:
        q = b[k]
        if len(q) >= 70:
            H[k] = [q[0][1], max(x[2] for x in q), min(x[3] for x in q), q[-1][4], max(x[2] for x in q[:6]), min(x[3] for x in q[:6]), q[-2][4]]
    ks = sorted(H)
    bucket = lambda z: 0 if z < 0.2 else 2 if z > 0.8 else 1
    sim = {"down": [], "flat": [], "up": []}
    for i in range(10, len(ks)):
        p, t = H[ks[i - 1]], H[ks[i]]
        if ks[i] < "2019" or p[1] <= p[2] or bucket((p[3] - p[2]) / (p[1] - p[2])) != bucket(loc):
            continue
        ar = mean(H[x][1] - H[x][2] for x in ks[i - 10:i])
        g = (t[0] / p[3] - 1) * 100
        sim["down" if g < -0.25 else "up" if g > 0.25 else "flat"].append(
            (t[1] > p[1], t[2] < p[2], t[6] > t[4], t[6] < t[5], (t[1] - t[2]) / ar, t[6] > t[0]))
    out["similar"] = {k: dict(days=len(v), broke_yday_high=round(100 * mean(x[0] for x in v)), broke_yday_low=round(100 * mean(x[1] for x in v)),
                              ends_above_945=round(100 * mean(x[2] for x in v)), ends_below_945=round(100 * mean(x[3] for x in v)),
                              range_vs_avg=round(median(x[4] for x in v), 2), up_from_open=round(100 * mean(x[5] for x in v))) for k, v in sim.items() if len(v) >= 30}
    v = [c for c in candles(VK, "days/1", d - timedelta(50), d)]
    if v[-1][0][:10] != str(d):
        x = nse_day("India VIX", d)
        v += [x] if x else []
    if v[-1][0][:10] != str(d):
        problems.append(f"VIX: candles end {v[-1][0][:10]}")
    else:
        out["vix"] = dict(close=v[-1][4], chg=round((v[-1][4] / v[-2][4] - 1) * 100, 1), avg20=round(mean(c[4] for c in v[-20:]), 2), day_move_pts=round(v[-1][4] / 1600 * cl[-1]))
    return out


# ---------- world
def rupee():
    """Last Indian session's 15:30 price, the one before it, and the time. Yahoo's daily rupee bars close at the wrong hour."""
    j = get("https://query1.finance.yahoo.com/v8/finance/chart/INR=X?interval=5m&range=5d").json()["chart"]["result"][0]
    b = {}
    for ts, c in zip(j["timestamp"], j["indicators"]["quote"][0]["close"]):
        t = datetime.fromtimestamp(ts, IST)
        if c and "09:00" <= f"{t:%H:%M}" <= "15:30":
            b.setdefault(t.date(), []).append((t, c))
    full = [b[d] for d in sorted(b) if len(b[d]) >= 30 and (d < clock().date() or clock().hour >= 16)]
    return full[-1][-1][1], full[-2][-1][1], full[-1][-1][0]


def world():
    now = datetime.now(IST)
    code = "FGHJKMNQUVXZ"
    y, m = now.year, now.month
    br = [f"BZ{code[(m + k) % 12]}{str(y + (m + k) // 12)[2:]}.NYM" for k in (1, 2)]
    out = {}
    for name, t in [("S&P 500", "^GSPC"), ("Nasdaq", "^IXIC"), ("Dow", "^DJI"), ("S&P futures", "ES=F"), ("Nikkei", "^N225"), ("KOSPI", "^KS11"), ("Hang Seng", "^HSI"),
                    ("USD/INR", "INR=X"), ("US 10-year", "^TNX")] + [("Brent", b) for b in br]:
        r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?interval=1d&range=1d", tries=2)
        try:
            j = r.json()["chart"]["result"][0]
            me = j["meta"]
            when = datetime.fromtimestamp(me["regularMarketTime"], IST)
            # Yahoo blanks yesterday's daily bar for hours, so never take the change from its daily bars
            price, before = me["regularMarketPrice"], me["chartPreviousClose"]
            if name == "USD/INR":
                price, before, when = rupee()
            x = dict(value=round(price, 2), chg=round((price / before - 1) * 100, 2), at=f"{when:%d %b %H:%M} IST", contract=t, vol=me.get("regularMarketVolume") or 0)
            if (now - when).days > 4:
                raise ValueError("old")
            if name != "Brent" or "Brent" not in out or x["vol"] > out["Brent"]["vol"]:
                out[name] = x
        except Exception:
            if name != "Brent":
                problems.append(f"{name}: not read")
    if "Brent" not in out:
        problems.append("Brent: not read")
    for x in out.values():
        x.pop("vol")
    return out


# ---------- what can't or shouldn't be traded
def ban(for_day):
    t = get(f"{A}/content/fo/fo_secban.csv").text.splitlines()
    if f"{for_day:%d-%b-%Y}".upper() not in t[0].upper():
        raise ValueError(f"list is for {t[0][-13:]}")
    return [x.split(",")[1].strip() for x in t[1:] if "," in x] or ["none"]


def results(for_day):
    j = get("https://www.nseindia.com/api/event-calendar?index=equities").json()
    nxt = {f"{for_day + timedelta(k):%d-%b-%Y}": k for k in (0, 1)}
    return {x["symbol"]: ("today" if nxt[x["date"]] == 0 else "tomorrow") for x in j if x["date"] in nxt and "result" in (x["purpose"] + x["bm_desc"]).lower()} or {"none": "today"}


def news(d, for_day, keep):
    j = get(f"https://www.nseindia.com/api/corporate-announcements?index=equities&from_date={d:%d-%m-%Y}&to_date={for_day:%d-%m-%Y}").json()
    out = {}
    skip = ("trading window", "analyst", "investor meet", "allotment of", "postal ballot", "newspaper", "loss of share", "certificate", "esop", "duplicate")
    for x in j:
        s, t = x.get("symbol"), f"{x.get('desc', '')}: {x.get('attchmntText', '')}"
        if s in keep and not any(w in t.lower() for w in skip) and len(out.get(s, [])) < 3:
            out.setdefault(s, []).append(f"{x.get('an_dt', '')[:17]} {t[:220]}")
    return out


def main():
    now = clock()
    hol = section("Holiday list", holidays) or set()
    today = now.date()
    trading = today.weekday() < 5 and today not in hol
    for_day = today if trading and now.hour < 16 else step(today, 1, hol)
    prev = step(for_day, -1, hol)
    out = dict(built_ist=now.isoformat(timespec="minutes"), for_day=str(for_day), prev_session=str(prev), next_session=str(step(for_day, 1, hol)))
    try:
        sect = {x["symbol"]: x["sector"] for x in csv.DictReader(open("ref/sectors.csv"))}
        hist = list(csv.DictReader(open("ref/nifty_days.csv")))
    except OSError as e:
        sect, hist = {}, []
        problems.append(f"reference files: {e}")
    ses, d = [], prev
    b = section("NSE prices", bhav, prev)
    if b:
        ses = [(prev, b)]
        while len(ses) < 25 and (prev - d).days < 45:
            d = step(d, -1, hol)
            x = bhav(d)
            if x:
                ses.append((d, x))
        ses.reverse()
    fo = section("F&O file", fo_file, prev)
    ref = fo                           # which stocks have futures: the day before's file will do if today's is late
    if not ref:
        try:
            ref = fo_file(step(prev, -1, hol))
        except Exception:
            ref = []
    names = {x["TckrSymb"] for x in ref if x["FinInstrmTp"] == "STF"}
    out["fo_names"] = sorted(names)
    st = section("Stock table", stocks, ses, names, sect) if ses else None
    out["nifty"] = section("Nifty", nifty, prev, hist)
    out["indices"] = section("Sector indices", indices, prev, ses[-6][0] if len(ses) > 6 else prev)
    out["options"] = section("Nifty options", options, fo, for_day) if fo else None
    out["positions"] = section("FII positions", participants, prev)
    out["cash"] = section("FII/DII cash", cash_flows, prev)
    out["world"] = section("World", world)
    out["ban"] = section("Ban list", ban, for_day)
    out["results"] = section("Results calendar", results, for_day)
    if st:
        out["sectors"] = sectors(st)
        bands = get(f"{A}/content/equities/sec_list.csv")
        if bands:
            for x in rows(bands.text):
                if x["Series"] == "EQ" and x["Symbol"] in st:
                    st[x["Symbol"]]["band"] = x["Band"]
                    if x["Remarks"].strip('"- '):
                        st[x["Symbol"]]["remark"] = x["Remarks"].strip('"')
            if names:      # NSE lifts the price limit when a stock joins F&O: no limit but no futures yet = joining now
                fund = re.compile("BEES|ETF|GOLD|SILVER|LIQUID|NIFTY")
                out["fo_entering"] = sorted(s for s, x in st.items() if x.get("band") == "No Band" and not x["fo"] and not fund.search(s))
        else:
            problems.append("Price bands: not read")
        out["news"] = section("Announcements", news, prev, for_day, {s for s, x in st.items() if x["turnover_cr"] >= 100})
        out["breadth"] = dict(up=sum(x["chg"] > 0 for x in st.values()), down=sum(x["chg"] < 0 for x in st.values()))
        if out["nifty"] and out["nifty"]["chg"] > 0.5:
            out["setup_r"] = sorted(([s, x["chg"]] for s, x in st.items() if x["fo"] and x["chg"] < -3), key=lambda z: z[1])[:3]
        else:
            out["setup_r"] = []
        out["stocks"] = {s: x for s, x in st.items() if x["turnover_cr"] >= 100}
    out["problems"] = problems
    json.dump(out, open("data/brief.json", "w"), separators=(",", ":"))
    print("for", for_day, "| previous session", prev, "| stocks", len(out.get("stocks") or {}), "| problems:", problems or "none")
    return 0 if out["nifty"] and st else 1


if __name__ == "__main__":
    sys.exit(main())
