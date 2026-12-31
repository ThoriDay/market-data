"""Build data/watchlists.json: which NSE stocks are on which list at the last close, for the morning brief.

Lists and rules are the ones tested on 2011-2026 data. Reads about 290 of NSE's daily price files, adjusts them for
splits, bonuses and demergers, and works out the lists. Runs once per session: later runs the same day stop at once.
data/dip_paper.csv is the paper record of the "dip in uptrend" list: bought at the next open, sold at the 10th close.
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import numpy as np
import pandas as pd

from build_brief import A, bhav, clock, get, holidays, rows, step

OUT, LOG, NAMES = "data/watchlists.json", "data/dip_paper.csv", "data/nse_companies.txt"
SESSIONS, NEED, HOLD = 290, 275, 10
START = "2026-12-31"       # first signal date of the paper record
# How far a stock is likely to move tomorrow, either way. Average, spread and weight of each fact, fitted on 2017-18 5-minute candles only.
MOVE = {"range10": (0.030702, 0.011493, 0.35957), "range1": (0.030771, 0.01865, 0.20768), "turnover": (1.3891, 1.2625, -0.034198), "ret1": (0.014381, 0.014807, 0.071224), "ret5": (0.033736, 0.033304, 0.088917), "off_high": (-0.13477, 0.11771, -0.039985), "market1": (0.0085457, 0.0070383, 0.052537)}
problems = []


def actions(a, b):
    """{symbol: [(ex-date, factor or None)]}. None = price falls for another reason (demerger, rights)."""
    j = get(f"https://www.nseindia.com/api/corporates-corporateActions?index=equities&from_date={a:%d-%m-%Y}&to_date={b:%d-%m-%Y}").json()
    out = {}
    for x in j:
        s, t = x.get("subject") or "", pd.to_datetime(x.get("exDate"), format="%d-%b-%Y", errors="coerce")
        if pd.isna(t):
            continue
        n = [float(z) for z in re.findall(r"(?:Rs?\.?|Re\.?)\s*(\d+(?:\.\d+)?)", s)]
        m = re.search(r"bonus\D*(\d+)\s*:\s*(\d+)", s, re.I)
        if m:
            f = (int(m[1]) + int(m[2])) / int(m[2])
        elif re.search(r"split|sub-?division", s, re.I) and len(n) >= 2 and n[0] > n[1] > 0:
            f = n[0] / n[1]
        elif re.search(r"demerger|rights|arrangement|reduction|consolidation|spin", s, re.I):
            f = None
        else:
            continue
        out.setdefault(x["symbol"], []).append((t, f))
    return out


def load(prev):
    days = [prev - timedelta(k) for k in range(int(SESSIONS * 1.48))]     # weekends too: NSE holds a few special sessions
    with ThreadPoolExecutor(6) as p:
        got = [(d, x) for d, x in zip(days, p.map(bhav, days)) if x]
    got = got[:SESSIONS]
    if not got or got[0][0] != prev:
        raise ValueError(f"no price file for {prev}")
    if len(got) < NEED:
        raise ValueError(f"only {len(got)} price files")
    d = pd.DataFrame([(pd.Timestamp(t), s, r[0], r[1], r[2], r[3], r[5], r[6] / 100) for t, x in got for s, r in x.items()],
                     columns="t s pc o h l c cr".split())
    return d[(d.o > 0) & (d.pc > 0)].sort_values(["s", "t"])


def renames(d):
    """A symbol that vanished and one that appeared days later with exactly its last close as previous close are one company."""
    first, last = d.groupby("s").head(1).set_index("s"), d.groupby("s").tail(1).set_index("s")
    gone = last[last.t < d.t.max() - pd.Timedelta(days=5)]
    ren = {}
    for s, r in first[first.t > d.t.min() + pd.Timedelta(days=5)].iterrows():
        k = gone[(gone.t < r.t) & (gone.t >= r.t - pd.Timedelta(days=6)) & ((gone.c - r.pc).abs() < .0051) & (gone.c > 5)]
        if len(k) == 1:
            ren[k.index[0]] = s

    def root(s, n=0):
        return root(ren[s], n + 1) if s in ren and n < 9 else s
    return {s: root(s) for s in ren}


def adjust(d, ev):
    d["p"], d["tp"] = d.groupby("s").c.shift(), d.groupby("s").t.shift()
    gap, f = (d.o / d.p).values, np.ones(len(d))
    S, T, P = d.s.values, d.t.tolist(), d.tp.tolist()
    day = pd.Timedelta(days=1)
    for i in np.where((gap < .93) | (gap > 1.6))[0]:
        e = [k for t, k in ev.get(S[i], []) if P[i] - day < t <= T[i] + day]
        known = [k for k in e if k]
        opts = known + [a * b for a in known for b in known if a != b]
        if opts:
            k = min(opts, key=lambda z: abs(np.log(gap[i] * z)))
            if abs(np.log(gap[i] * k)) < .25:
                f[i] = 1 / k
                continue
        if e and gap[i] < .92:
            f[i] = gap[i]
        elif gap[i] < .65 or gap[i] > 1.6:      # beyond any price band: a corporate action nobody listed
            k = min((2, 3, 4, 5, 6, 10), key=lambda z: abs(np.log(gap[i] * z)))
            f[i] = 1 / k if abs(np.log(gap[i] * k)) < .06 else gap[i]
    d["f"] = f
    cum = d.groupby("s").f.transform(lambda x: x[::-1].cumprod()[::-1].shift(-1).fillna(1)).values
    d["raw"] = d.c
    for k in "ohlc":
        d[k] = d[k] * cum
    return d


def lists(d):
    W = {k: d.pivot(index="t", columns="s", values=k) for k in ("o", "h", "l", "c", "cr", "raw")}
    c, C = W["c"], W["c"].ffill(limit=5)
    O, H, L, cr = W["o"].fillna(C), W["h"].fillna(C), W["l"].fillna(C), W["cr"]
    med = cr.rolling(60, min_periods=40).median()
    U = (med > 5) & (W["raw"].ffill(limit=5) > 20) & c.notna() & (c.notna().cumsum() >= 250)
    ma = lambda k: C.rolling(k, min_periods=int(k * .9)).mean()
    m20, m50, m150, m200 = ma(20), ma(50), ma(150), ma(200)
    hi, lo = C.rolling(250, min_periods=225).max(), C.rolling(250, min_periods=225).min()
    rk = (C / C.shift(250) - 1).where(U).rank(axis=1, pct=True)
    mom, ret, five = C.shift(21) / C.shift(250) - 1, C / C.shift() - 1, C / C.shift(5) - 1
    vol = ret.rolling(120, min_periods=100).std()
    pc = C.shift()
    atr = (np.maximum(H, pc) - np.minimum(L, pc)).rolling(14, min_periods=10).mean()
    x = C.diff()
    up, dn = x.clip(lower=0).ewm(alpha=.5, adjust=False).mean(), (-x.clip(upper=0)).ewm(alpha=.5, adjust=False).mean()
    rsi = 100 * up / (up + dn)
    vr = cr / cr.rolling(50, min_periods=40).median().shift()
    loc = (C - L) / (H - L).replace(0, np.nan)
    fresh = lambda b: b & (b.astype(float).shift().rolling(20, min_periods=1).max() == 0)
    X = {}
    X["uptrend"] = U & (C > m50) & (m50 > m150) & (m150 > m200) & (m200 > m200.shift(22)) & (C >= .75 * hi) & (C >= 1.3 * lo) & (rk >= .7)
    X["downtrend"] = U & (C < m50) & (m50 < m150) & (m150 < m200) & (m200 < m200.shift(22)) & (C <= 1.25 * lo) & (C <= .75 * hi) & (rk <= .3)
    X["dip"] = X["uptrend"] & (rsi < 10)
    X["high52"], X["low52"] = U & fresh((C >= hi) & c.notna()), U & fresh((C <= lo) & c.notna())
    X["worst30"] = mom.where(U).rank(axis=1) <= 30
    X["good_news"] = U & (ret >= .04) & (vr >= 3) & (loc >= .7)
    X["bad_news"] = U & (ret <= -.04) & (vr >= 3) & (loc <= .3)
    X["stretched"] = U & (C / C.shift(3) - 1 >= .10) & (C - m20 >= 2 * atr)
    X["washed_out"] = U & (five <= -.15)
    score = (mom / vol).where(U)
    lead = score.where((C > m200) & (C >= .75 * hi) & (five > -.15))
    size = (H - L) / C
    return X, score, lead, dict(C=C, O=O, ret=ret, r12=C / C.shift(250) - 1, off=C / hi - 1, med=med, U=U, H=H, L=L, vr=vr, size=size, five=five)


def moves(V):
    """{symbol: [move score, 10-day average range %, high, low, close, change %]} for stocks trading Rs 25 crore+ a day, and the average stock's change."""
    i = V["C"].index[-1]
    mk = float(V["ret"].loc[i][V["U"].loc[i]].mean())
    r10 = V["size"].rolling(10).mean().loc[i]
    f = dict(range10=r10, range1=V["size"].loc[i], turnover=V["vr"].loc[i], ret1=V["ret"].loc[i].abs(), ret5=V["five"].loc[i].abs(), off_high=V["off"].loc[i])
    t = sum((x.clip(-1, 8).fillna(0) - MOVE[k][0]) / MOVE[k][1] * MOVE[k][2] for k, x in f.items()) + (abs(mk) - MOVE["market1"][0]) / MOVE["market1"][1] * MOVE["market1"][2]
    on = V["med"].loc[i][V["U"].loc[i] & (V["med"].loc[i] >= 25)].index
    return {s: [round(float(t[s]), 3), round(float(r10[s]) * 100, 2)] + [round(float(V[k].at[i, s]), 2) for k in "HLC"] + [round(float(V["ret"].at[i, s]) * 100, 1)] for s in on}, round(mk * 100, 2)


def paper(X, score, V):
    """Refresh the paper record. Prices are re-read each time, so a split in the middle of a trade does no harm."""
    ix = V["C"].index
    old = pd.read_csv(LOG, dtype=str) if os.path.exists(LOG) else pd.DataFrame()
    new = []
    for i in range(len(ix)):
        if str(ix[i])[:10] < START or i + 1 >= len(ix):
            continue
        on = X["dip"].iloc[i]
        names = score.iloc[i][on[on].index].sort_values(ascending=False).index
        for r, s in enumerate(names, 1):
            e, done = V["O"][s].iloc[i + 1], i + HOLD < len(ix)
            out = V["C"][s].iloc[i + HOLD] if done else np.nan
            new.append(dict(signal=str(ix[i])[:10], symbol=s, rank=r, entry_date=str(ix[i + 1])[:10], entry=round(e, 2),
                            exit_date=str(ix[i + HOLD])[:10] if done else "", exit=round(out, 2) if done else "", gross_pct=round((out / e - 1) * 100, 2) if done else ""))
    new = pd.DataFrame(new)
    if len(old) and len(new):          # keep signals older than the price window as they were saved
        old = old[old.signal < new.signal.min()]
    allp = pd.concat([old, new], ignore_index=True)
    if len(allp):
        allp.to_csv(LOG, index=False)
        g = pd.to_numeric(allp.gross_pct, errors="coerce").dropna()
        top = pd.to_numeric(allp[pd.to_numeric(allp["rank"]) <= 5].gross_pct, errors="coerce").dropna()
        return dict(open=int(len(allp) - len(g)), closed=len(g), avg_gross=round(g.mean(), 2) if len(g) else None, won=round((g > 0).mean() * 100) if len(g) else None,
                    top5_closed=len(top), top5_avg_gross=round(top.mean(), 2) if len(top) else None)
    return dict(open=0, closed=0, avg_gross=None, won=None, top5_closed=0, top5_avg_gross=None)


def main():
    try:
        hol = holidays()
    except Exception:
        hol = set()
        problems.append("holiday list not read: the exit date may be off")
    now = clock()
    today = now.date()
    for_day = today if today.weekday() < 5 and today not in hol and now.hour < 16 else step(today, 1, hol)
    prev = step(for_day, -1, hol)
    if os.path.exists(OUT) and not os.environ.get("WL_FORCE"):
        z = json.load(open(OUT))
        if z["date"] == str(prev) and not z["problems"] and "moves" in z:
            print("lists for", prev, "are already built")
            return 0
    d = load(prev)
    ren = renames(d)
    d["s"] = d.s.map(lambda s: ren.get(s, s))
    d = d.sort_values(["s", "t"]).drop_duplicates(["s", "t"], keep="last").reset_index(drop=True)
    try:
        real = {x["SYMBOL"] for x in rows(get(f"{A}/content/equities/EQUITY_L.csv").text)}
        if len(real) < 1500:
            raise ValueError(len(real))
        with open(NAMES, "w") as f:
            f.write("\n".join(sorted(real)) + "\n")
    except Exception:
        problems.append("NSE's company list not read: used the last saved one")
        real = set(open(NAMES).read().split())      # no saved list either: stop, or funds would fill the lists
    d = d[d.s.isin(real)].reset_index(drop=True)
    try:
        ev = {}
        for s, v in actions(d.t.min(), d.t.max()).items():
            ev.setdefault(ren.get(s, s), []).extend(v)
    except Exception as e:
        ev = {}
        problems.append(f"splits and bonuses not read ({type(e).__name__}): guessed from prices")
    d = adjust(d, ev)
    X, score, lead, V = lists(d)
    i = V["C"].index[-1]

    def table(names):
        return {s: dict(close=round(float(V["C"].at[i, s]), 2), chg=round(float(V["ret"].at[i, s]) * 100, 1), year=round(float(V["r12"].at[i, s]) * 100),
                        off_high=round(float(V["off"].at[i, s]) * 100), cr=round(float(V["med"].at[i, s]))) for s in names}
    on = lambda k: list(X[k].loc[i][X[k].loc[i]].index)
    exit_day = for_day
    for _ in range(HOLD - 1):
        exit_day = step(exit_day, 1, hol)
    dips = score.loc[i, on("dip")].sort_values(ascending=False).index
    by_size = lambda k: V["med"].loc[i, on(k)].sort_values(ascending=False).index
    out = dict(date=str(prev), for_day=str(for_day), built_ist=now.isoformat(timespec="minutes"), sessions=len(V["C"]), stocks=int(V["U"].loc[i].sum()), dip_exit=str(exit_day),
               leaders=table(lead.loc[i].dropna().sort_values(ascending=False).index[:15]), dip=table(dips),
               good_news=table(by_size("good_news")), stretched=table(by_size("stretched")), high52=table(by_size("high52")),
               avoid={k: sorted(on(k)) for k in ("downtrend", "worst30", "low52", "bad_news", "washed_out")}, uptrend=sorted(on("uptrend")),
               paper=paper(X, score, V), problems=problems)
    out["moves"], out["market_chg"] = moves(V)
    json.dump(out, open(OUT, "w"), separators=(",", ":"))
    print("lists for", prev, "|", len(V["C"]), "sessions |", out["stocks"], "stocks |", {k: len(out[k]) for k in ("uptrend", "dip", "good_news", "stretched", "high52")},
          {k: len(v) for k, v in out["avoid"].items()}, "| renamed", len(ren), "| splits read", len(ev), "| problems:", problems or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
