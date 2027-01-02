"""Build data/intraday_lists.json: the F&O stocks most likely to move today, and each stock's normal volume for 9:15-9:30.

Runs after build_watchlists.py, once per session. Also keeps paper records, filled from 5-minute candles without anyone's help:
  data/intraday_paper.csv   TRAP shorts and WASHOUT buys, every trigger, taken or not
                            TRAP = the stock was on that morning's list, TRAP-OTHER = it was not
                            EXTRA, S, S2 and RECLAIM come from that morning's saved plan (see extra_trades)
  data/paper_plans.json     what the lists said before each open; never changed after 9:15 of that day
  data/movers_daily.csv     what every stock on the list did, one line a day for each
  data/movers_score.csv     how many of each day's first 15 listed movers really moved 2%+ after 9:30
Rules tested on 2017-20 and 2022-26 candles. TRAP: opened 0.5+ points above the average F&O stock, first 15 minutes on over 5x normal volume;
short the first 5-minute close under the average price (VWAP) from 9:30 to 12:00, stop the day's high, out 15:10.
WASHOUT: the average stock fell 1%+ yesterday, this one opens 1.5+ points below the average; buy the first close over VWAP, stop the day's low.
"""
import csv
import json
import os
import sys
import time
from datetime import timedelta

import pandas as pd

from build_brief import A, clock, get, holidays, rows, step

LISTS, BRIEF, OUT = "data/watchlists.json", "data/brief.json", "data/intraday_lists.json"
PAPER, SCORE, DAILY, PLANS = "data/intraday_paper.csv", "data/movers_score.csv", "data/movers_daily.csv", "data/paper_plans.json"
RULES = ("TRAP", "TRAP-OTHER", "WASHOUT", "EXTRA", "S", "S2", "RECLAIM")
START = "2027-01-01"       # first day of the paper record
SHOW, COST = 30, 0.12      # names on the list; charges in % for a position of about Rs 50,000 or more
problems = []


def candles(isin, a, b, seg="NSE_EQ"):
    """{day: [(slot, o, h, l, c, v)]}, slot 0 = 9:15. None if Upstox does not answer."""
    r = get(f"https://api.upstox.com/v3/historical-candle/{seg}%7C{isin}/minutes/5/{b}/{a}")
    if r is None:
        return None
    out = {}
    for x in sorted(r.json()["data"]["candles"]):
        k = (int(x[0][11:13]) * 60 + int(x[0][14:16]) - 555) // 5
        if 0 <= k < 75:
            out.setdefault(x[0][:10], []).append((k, *x[1:6]))
    return out


def trade(bars, side, first=2, last_slot=32, level=None, wide=False):
    """First 5-minute close on the right side of VWAP (from 9:30 to 12:00 unless told otherwise), stop at the day's extreme so far, out at the 15:10 close.
    level = the close must also be beyond this price. wide = the stop is the far side of the trigger candle or the middle of 9:15-9:30, whichever is farther, at least 0.5% away."""
    pv = vol = 0
    hi, lo, e = 0, 1e12, None
    for k, o, h, l, c, v in bars:
        if e:
            if k > 70:
                break
            if side * (l if side > 0 else h) <= side * stop:
                x = side * min(side * stop, side * o)
                return at, e, stop, x, side * (x / e - 1) * 100
            last = c
            continue
        pv, vol, hi, lo = pv + (h + l + c) / 3 * v, vol + v, max(hi, h), min(lo, l)
        if first <= k <= last_slot and vol and side * (c - pv / vol) > 0 and (level is None or side * (c - level) > 0):
            e, last = c, c
            if wide:
                r = [b for b in bars if b[0] < 3]
                mid = (max(b[2] for b in r) + min(b[3] for b in r)) / 2
                stop = min(l, mid, c * .995) if side > 0 else max(h, mid, c * 1.005)
            else:
                stop = min(lo, c * .997) if side > 0 else max(hi, c * 1.003)
            at = "%02d:%02d" % divmod(555 + (k + 1) * 5, 60)
    return (at, e, round(stop, 2), last, side * (last / e - 1) * 100) if e else None


def record(D, chg, lists):
    """Paper trades for every day that has at least 12 earlier days in the candles, and those days. chg = the average stock's change in %, by day. lists = names on the list, by day."""
    days = sorted({d for x in D.values() for d in x})
    out, done = [], []
    for n, d in enumerate(days):
        if n < 12 or d < START:
            continue
        gap, rv = {}, {}
        for s, x in D.items():
            q, p = x.get(d), x.get(days[n - 1])
            if not q or not p or q[0][0] != 0 or len(q) < 70:
                continue
            g = q[0][1] / p[-1][4] - 1
            if abs(g) < .2:
                gap[s] = g * 100
            old = [sum(b[5] for b in x[k] if b[0] < 3) for k in days[max(0, n - 14):n] if k in x]
            if len(old) >= 7 and sum(old):
                rv[s] = sum(b[5] for b in q if b[0] < 3) / (sum(old) / len(old))
        if len(gap) < 100:
            continue
        done.append(d)
        avg = sum(gap.values()) / len(gap)
        for s, g in gap.items():
            rule = "TRAP" if g - avg > .5 and rv.get(s, 0) > 5 else "WASHOUT" if g - avg < -1.5 and chg.get(days[n - 1], 0) < -1 else None
            t = trade(D[s][d], -1 if rule == "TRAP" else 1) if rule else None
            if t:
                if rule == "TRAP" and s not in lists.get(d, []):
                    rule = "TRAP-OTHER"
                out.append(dict(day=d, rule=rule, symbol=s, gap_vs_avg=round(g - avg, 2), volume_x=round(rv.get(s, 0), 1), entry_time=t[0], entry=round(t[1], 2), stop=round(t[2], 2), exit=round(t[3], 2), net_pct=round(t[4] - COST, 2)))
    return days, done, out


def stretched(B):
    """Setup S of the brief (step 5b): the ten F&O stocks that rose most against their sector yesterday with a wide range, most stretched first."""
    U = {s: x for s, x in B["stocks"].items() if x.get("fo") and not x.get("split")}
    if len(U) < 50:
        return []
    by = {}
    for x in U.values():
        by.setdefault(x["sector"], []).append(x["chg"])
    avg = sum(x["chg"] for x in U.values()) / len(U)
    sec = lambda x: sum(by[x["sector"]]) / len(by[x["sector"]]) if len(by[x["sector"]]) > 2 else avg
    T = dict.fromkeys(U, 0)
    for f, w in ((lambda x: x["chg"], -.14), (lambda x: x["chg"] - sec(x), -.13), (lambda x: x["close_loc"], .18), (lambda x: (x["high"] - x["low"]) / x["last"], -.21), (lambda x: x["move10"], -.08)):
        v = {s: f(x) for s, x in U.items()}
        for i, s in enumerate(sorted(v, key=v.get)):
            T[s] += w * ((i + 1) / len(v) - .5)
    bad = set(B.get("ban") or []) | set(B.get("fo_entering") or []) | {s for s, v in (B.get("results") or {}).items() if v == "today"}
    return [s for s in sorted(T, key=T.get) if s not in bad and abs(U[s]["chg"]) < 6 and not U[s].get("remark")][:10]


def plan(W, B, names, fo):
    """What the lists said before the open, with yesterday's official closes, so that every result can be checked later."""
    extra = [s for s in [*W["good_news"], *W["stretched"]] if s in fo]
    S = stretched(B)
    price = lambda s: (B["stocks"].get(s) or {}).get("close") or (W["moves"].get(s) or [None] * 5)[4]
    return dict(movers=names, stretched=S, extra=list(dict.fromkeys(extra)), dips=list(W["dip"])[:5], nifty_close=(B.get("nifty") or {}).get("official_close"),
                close={s: price(s) for s in dict.fromkeys([*names, *S, *extra])})


def extra_trades(D, N, plans, days):
    """EXTRA: a good-news or stretched F&O name, short the first close under VWAP 9:20-11:10, stop the day's high.
    S: a stretched name that opens 0.5+ points above Nifty's opening % and under 5%, short the first close under VWAP 9:20-9:35. S2: the same, under the 9:15-9:30 low too, 9:45-12:00.
    RECLAIM: one of the first 15 movers opens at or under yesterday's close, buy the first close back over it and VWAP 9:30-11:00. Not tested on history: a record only."""
    out = []
    for d in days:
        P = plans.get(d)
        if not P:
            continue
        nq = N.get(d)
        ngap = (nq[0][1] / P["nifty_close"] - 1) * 100 if nq and nq[0][0] == 0 and P.get("nifty_close") else None
        jobs = [(s, "EXTRA", -1, 0, 22) for s in P["extra"]] + [(s, r, -1, a, b) for s in P["stretched"] for r, a, b in (("S", 0, 3), ("S2", 5, 32))] + [(s, "RECLAIM", 1, 2, 20) for s in P["movers"][:15]]
        for s, rule, side, a, b in jobs:
            q, pc = D.get(s, {}).get(d), P["close"].get(s)
            if not q or not pc or q[0][0] != 0 or len(q) < 70:
                continue
            g = (q[0][1] / pc - 1) * 100
            if rule in ("S", "S2") and (ngap is None or g - ngap < .5 or g >= 5) or rule == "RECLAIM" and g > 0:
                continue
            level = pc if rule == "RECLAIM" else min(x[3] for x in q if x[0] < 3) if rule == "S2" else None
            t = trade(q, side, a, b, level, rule == "RECLAIM")
            if t:
                out.append(dict(day=d, rule=rule, symbol=s, gap_vs_avg=None if ngap is None else round(g - ngap, 2), volume_x=None, entry_time=t[0], entry=round(t[1], 2), stop=round(t[2], 2), exit=round(t[3], 2), net_pct=round(t[4] - COST, 2)))
    return out


def daily(D, plans, days):
    """One line for every listed mover: how far it went each way after 9:30."""
    out = []
    for d in days:
        for n, s in enumerate((plans.get(d) or {}).get("movers", []), 1):
            q = {b[0]: b for b in D.get(s, {}).get(d, [])}
            if 0 not in q or 2 not in q or len(q) < 70:
                continue
            e, w, pc = q[2][4], [b for k, b in q.items() if 3 <= k <= 70], plans[d]["close"].get(s)
            out.append(dict(day=d, rank=n, symbol=s, open_pct=round((q[0][1] / pc - 1) * 100, 2) if pc else None, price_930=e, best_up=round((max(b[2] for b in w) / e - 1) * 100, 2),
                            best_down=round((1 - min(b[3] for b in w) / e) * 100, 2), to_1510=round((w[-1][4] / e - 1) * 100, 2)))
    return out


def merge(path, new, days, key):
    """Days worked out again this time are written afresh; older days stay as they were saved."""
    old = pd.read_csv(path, dtype={"day": str}) if os.path.exists(path) else pd.DataFrame()
    if len(old):
        old = old[~old.day.isin(days)]
    d = pd.concat([old, pd.DataFrame(new)], ignore_index=True)
    if len(d):
        d = d.sort_values(key, kind="stable")
        d.to_csv(path, index=False)
    return d


def main():
    W, B = json.load(open(LISTS)), json.load(open(BRIEF))
    now = clock()
    try:
        hol = holidays()
    except Exception:
        hol = set()
    today = now.date()
    for_day = today if today.weekday() < 5 and today not in hol and now.hour < 16 else step(today, 1, hol)
    prev = str(step(for_day, -1, hol))
    if W["date"] != prev or "moves" not in W:
        raise ValueError(f"watchlists.json is from {W['date']}, not {prev}")
    old = json.load(open(OUT)) if os.path.exists(OUT) else {}
    if old.get("date") == prev and not old.get("problems") and old.get("candles_to") == prev and not os.environ.get("WL_FORCE"):
        print("intraday lists for", prev, "are already built")
        return 0
    fo = set(B.get("fo_names") or []) - {s for s, x in B["stocks"].items() if x.get("split")}
    if len(fo) < 100:
        raise ValueError(f"only {len(fo)} F&O stocks")
    sect = {x["symbol"]: x["sector"] for x in csv.DictReader(open("ref/sectors.csv"))}
    isin = {x["SYMBOL"]: x["ISIN NUMBER"] for x in rows(get(f"{A}/content/equities/EQUITY_L.csv").text)}
    D, miss, last = {}, [], 0
    for s in sorted(fo):
        time.sleep(max(0, last + .3 - time.time()))      # under Upstox's published 500 calls a minute
        last = time.time()
        x = candles(isin[s], step(for_day, -1, hol) - timedelta(28), prev) if s in isin else None
        if x:
            D[s] = x
        else:
            miss.append(s)
    if len(miss) > 10:
        problems.append(f"no 5-minute candles for {len(miss)} stocks")
    chg = dict(old.get("market_chg") or {})
    chg[prev] = W["market_chg"]
    days, done, new = record(D, chg, {r["day"]: r["names"] for r in old.get("lists", [])})
    plans = json.load(open(PLANS)) if os.path.exists(PLANS) else {}
    seen = [d for d in done if d in plans]
    N = candles("Nifty%2050", step(for_day, -1, hol) - timedelta(28), prev, "NSE_INDEX") or {}
    if seen and not all(d in N for d in seen):
        problems.append("no Nifty candles: S and S2 not scored")
    new += extra_trades(D, N, plans, seen)
    dd = daily(D, plans, seen)
    if dd:
        merge(DAILY, dd, seen, ["day", "rank"])
    P = merge(PAPER, new, done, ["day", "entry_time"]) if new or os.path.exists(PAPER) else pd.DataFrame()
    vol = {}
    for s, x in D.items():
        v = [sum(b[5] for b in x[d] if b[0] < 3) for d in days[-14:] if d in x]
        if len(v) >= 7:
            vol[s] = round(sum(v) / len(v))
    # yesterday's list against what happened
    hist = [r for r in old.get("lists", []) if r["day"] != str(for_day)]
    sc = []
    for r in hist:
        got = []
        for s in r["names"][:15]:
            q = {b[0]: b for b in D.get(s, {}).get(r["day"], [])}
            if 2 in q and len(q) >= 70:
                e = q[2][4]
                w = [b for k, b in q.items() if 3 <= k <= 70]
                got.append(max(max(b[2] for b in w) / e - 1, 1 - min(b[3] for b in w) / e) * 100)
        if got:
            sc.append(dict(day=r["day"], names=len(got), moved_2pct=sum(g >= 2 for g in got), avg_best_move=round(sum(got) / len(got), 2)))
    M = merge(SCORE, sc, [r["day"] for r in sc], ["day"]) if sc or os.path.exists(SCORE) else pd.DataFrame()
    mv = sorted(((v[0], s, v) for s, v in W["moves"].items() if s in fo), reverse=True)
    top = [s for _, s, _ in mv[:SHOW]]
    if str(for_day) not in plans or now.isoformat()[:16] < f"{for_day}T09:15":
        plans[str(for_day)] = plan(W, B, top, fo)
        json.dump(dict(sorted(plans.items())), open(PLANS, "w"), separators=(",", ":"))

    def score(rule):
        r = P[P.rule == rule].net_pct if len(P) else pd.Series(dtype=float)
        return dict(trades=len(r), won=round((r > 0).mean() * 100) if len(r) else None, avg_net=round(r.mean(), 2) if len(r) else None)
    out = dict(date=prev, for_day=str(for_day), candles_to=days[-1] if days else None, built_ist=now.isoformat(timespec="minutes"),
               movers={s: dict(sector=sect.get(s, "?"), chg=v[5], range=v[1], high=v[2], low=v[3], close=v[4], vol15=vol.get(s)) for _, s, v in mv[:SHOW]},
               vol15=vol, washout_on=W["market_chg"] < -1, market_chg=dict(sorted(chg.items())[-30:]), lists=(hist + [dict(day=str(for_day), names=top)])[-15:],
               paper={r: score(r) for r in RULES}, movers_score=dict(names=int(M.names.sum()), moved=int(M.moved_2pct.sum())) if len(M) else None,
               last_trades=P[P.day == P.day.max()].astype(object).where(lambda x: x.notna(), None).to_dict("records")[:8] if len(P) else [], problems=problems)
    json.dump(out, open(OUT, "w"), separators=(",", ":"))
    print("intraday lists for", for_day, "|", len(top), "movers:", ", ".join(top), "| volumes", len(vol), "| candles to", out["candles_to"], "| no candles:", ", ".join(miss) or "none", "| paper", out["paper"], "| problems:", problems or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
