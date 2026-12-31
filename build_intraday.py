"""Build data/intraday_lists.json: the F&O stocks most likely to move today, and each stock's normal volume for 9:15-9:30.

Runs after build_watchlists.py, once per session. Also keeps two paper records, filled from 5-minute candles without anyone's help:
  data/intraday_paper.csv   TRAP shorts and WASHOUT buys, every trigger, taken or not
                            TRAP = the stock was on that morning's list, TRAP-OTHER = it was not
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
PAPER, SCORE = "data/intraday_paper.csv", "data/movers_score.csv"
START = "2027-01-01"       # first day of the paper record
SHOW, COST = 30, 0.12      # names on the list; charges in % for a position of about Rs 50,000 or more
problems = []


def candles(isin, a, b):
    """{day: [(slot, o, h, l, c, v)]}, slot 0 = 9:15. None if Upstox does not answer."""
    r = get(f"https://api.upstox.com/v3/historical-candle/NSE_EQ%7C{isin}/minutes/5/{b}/{a}")
    if r is None:
        return None
    out = {}
    for x in sorted(r.json()["data"]["candles"]):
        k = (int(x[0][11:13]) * 60 + int(x[0][14:16]) - 555) // 5
        if 0 <= k < 75:
            out.setdefault(x[0][:10], []).append((k, *x[1:6]))
    return out


def trade(bars, side):
    """First 5-minute close on the right side of VWAP from 9:30 to 12:00, stop at the day's extreme so far, out at the 15:10 close."""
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
        if 2 <= k <= 32 and vol and side * (c - pv / vol) > 0:
            e, last = c, c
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

    def score(rule):
        r = P[P.rule == rule].net_pct if len(P) else pd.Series(dtype=float)
        return dict(trades=len(r), won=round((r > 0).mean() * 100) if len(r) else None, avg_net=round(r.mean(), 2) if len(r) else None)
    out = dict(date=prev, for_day=str(for_day), candles_to=days[-1] if days else None, built_ist=now.isoformat(timespec="minutes"),
               movers={s: dict(sector=sect.get(s, "?"), chg=v[5], range=v[1], high=v[2], low=v[3], close=v[4], vol15=vol.get(s)) for _, s, v in mv[:SHOW]},
               vol15=vol, washout_on=W["market_chg"] < -1, market_chg=dict(sorted(chg.items())[-30:]), lists=(hist + [dict(day=str(for_day), names=top)])[-15:],
               paper={r: score(r) for r in ("TRAP", "TRAP-OTHER", "WASHOUT")}, movers_score=dict(names=int(M.names.sum()), moved=int(M.moved_2pct.sum())) if len(M) else None,
               last_trades=P[P.day == P.day.max()].to_dict("records")[:8] if len(P) else [], problems=problems)
    json.dump(out, open(OUT, "w"), separators=(",", ":"))
    print("intraday lists for", for_day, "|", len(top), "movers:", ", ".join(top), "| volumes", len(vol), "| candles to", out["candles_to"], "| no candles:", ", ".join(miss) or "none", "| paper", out["paper"], "| problems:", problems or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
