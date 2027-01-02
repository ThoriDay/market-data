"""Turn data/brief.json into the numbers the brief prints. Standard library only.

  python3 brief_calc.py brief.json --gift 25394 --balance 14124            Nifty block, options, sectors, shortlist
  python3 brief_calc.py brief.json --balance 14124 --pick SBIN:SHORT ...   pass / fail gate and size for each stock pick
"""
import argparse
import json
import os
from datetime import datetime, timedelta, timezone

p = argparse.ArgumentParser()
p.add_argument("file"); p.add_argument("--gift", type=float); p.add_argument("--balance", type=float, required=True)
p.add_argument("--pick", nargs="*", default=[]); p.add_argument("--today")
a = p.parse_args()
B = json.load(open(a.file))
now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
today = a.today or str(now.date())
if B["for_day"] != today:
    print(f"STALE: this file is for {B['for_day']}, today is {today}. Do not use it as today's data."); raise SystemExit(2)
print(f"FRESH: built {B['built_ist']} for {B['for_day']}, previous session {B['prev_session']}")
if not B.get("nifty"):
    print("BUT NIFTY IS MISSING: rebuild yesterday from data/intraday/NIFTY50.csv (5-minute candles) before writing any level")
print("Not read:", "; ".join(B["problems"]) or "nothing missing")
risk = a.balance / 100
try:       # stock lists built from the last close; anything older than the previous session is not used
    WL = json.load(open(os.path.join(os.path.dirname(a.file), "watchlists.json")))
    WL_WHY = None if WL["date"] == B["prev_session"] else f"STALE, built from {WL['date']}: not used"
except (OSError, ValueError, KeyError):
    WL_WHY = "not read"
if WL_WHY:
    WL = None
try:
    IL = json.load(open(os.path.join(os.path.dirname(a.file), "intraday_lists.json")))
    IL_WHY = None if IL["date"] == B["prev_session"] and IL["for_day"] == today else f"STALE, built for {IL['for_day']}: not used"
except (OSError, ValueError, KeyError):
    IL_WHY = "not read"
if IL_WHY:
    IL = None
AVOID = {"downtrend": "downtrend", "worst30": "worst 30 of 12 months", "low52": "fresh 52-week low", "bad_news": "bad-news drop", "washed_out": "washed out"}
N, O, ST = B.get("nifty"), B.get("options"), B.get("stocks") or {}


def odds(dist, adr):
    t = [(0, 95), (.1, 80), (.25, 60), (.5, 35), (.75, 20), (1, 10), (1.5, 3)]
    x = abs(dist) / adr
    for (x0, y0), (x1, y1) in zip(t, t[1:]):
        if x <= x1:
            return round(y0 + (y1 - y0) * (x - x0) / (x1 - x0))
    return 2


def nifty():
    # GIFT is a futures price: take off the futures premium (against the last trade, not the auction close)
    fut = sorted(O["futures"], key=lambda f: abs(f["close"] - (a.gift or 0))) if O else []  # near an expiry, GIFT may follow either month
    basis = round(fut[0]["close"] - N["last_trade"], 1) if fut else 0
    op = a.gift - basis if a.gift else N["official_close"]
    gap = (op / N["official_close"] - 1) * 100
    print(f"\nNIFTY {N['date']}: official close {N['official_close']} ({N['chg']:+}%), last trade {N['last_trade']}, traded {N['traded_low']}-{N['traded_high']}, closed {N['close_loc']}% up its range, 5 days {N['chg5']:+}%")
    print(f"Expected open {op:.0f} ({gap:+.2f}%)" + ("" if a.gift else "  <- GIFT not given: flat open assumed, say so"), f"| {fut[0]['expiry']} futures premium {basis:+} removed; good to about 40 pts" if a.gift and fut else "")
    print(f"Trend: 20-day avg {N['sma20']} ({'rising' if N['sma20'] > N['sma20_5ago'] else 'falling'}), 50-day {N['sma50']}; last trade is {'above' if N['last_trade'] > N['sma20'] else 'below'} the 20-day")
    print(f"Size: 10-day range {N['adr10']} pts high to low | 9:15-9:45 range usually {N['or45_avg']} ({N['or45_min']}-{N['or45_max']}) | 5-min candle {N['atr5']} pts | yesterday's average price {N['vwap_time']}")
    v = N.get("vix")
    if v:
        print(f"VIX {v['close']} ({v['chg']:+}%), 20-day average {v['avg20']}, implies {v['day_move_pts']} pts for a day")
    L = {}
    for n, x in (("yesterday's high", N["traded_high"]), ("yesterday's low", N["traded_low"]), ("yesterday's average price", N["vwap_time"]), ("5-day high", N["high5"]), ("5-day low", N["low5"]),
                 ("20-day high", N["high20"]), ("20-day low", N["low20"]), ("20-day average", N["sma20"]), ("50-day average", N["sma50"])):
        L.setdefault(round(x, 1), []).append(n)
    for k in range(int(op // 100) - 3, int(op // 100) + 5):
        L.setdefault(float(k * 100), []).append("round")
    if O and O["chains"]:
        for w, s in (("call_walls", "call wall"), ("put_walls", "put wall")):
            for i, x in enumerate(O["chains"][0][w]):
                L.setdefault(float(x["strike"]), []).append(f"{s} {i + 1} ({x['oi_lakh']} lakh, {x['chg_lakh']:+})")
    near = sorted((k, n) for k, n in L.items() if abs(k - op) <= 1.25 * N["adr10"])
    print("Map (chance it trades today):")
    for k, n in reversed(near):
        print(f"  {k:>9.1f}  {odds(k - op, N['adr10']):>2}%  {k - op:+.0f}  {', '.join(n)}")
    g = "down" if gap < -0.25 else "up" if gap > 0.25 else "flat"
    s = N["similar"].get(g)
    if s:
        print(f"Similar days since 2019 (same close location, {g} open), {s['days']} days: broke yesterday's high {s['broke_yday_high']}%, low {s['broke_yday_low']}% | ended above the 9:15-9:45 range {s['ends_above_945']}%, "
              f"inside {100 - s['ends_above_945'] - s['ends_below_945']}%, below {s['ends_below_945']}% | rose from the open {s['up_from_open']}% | range {s['range_vs_avg']}x the 10-day average")
    print("Usual move from the open (no side inside it):", " · ".join(f"{k} ±{x}" for k, x in N["usual_move"].items()))
    return op


def option_block(op):
    if not O:
        print("\nOPTIONS: not read, so no contract, wall or premium may be quoted"); return
    c = O["chains"][0]
    exp_today = c["expiry"] == today
    print(f"\nOPTIONS, expiry {c['expiry']}{' = TODAY' if exp_today else ''}: PCR {c['pcr']} (day before {c['pcr_before']}) | max pain {c['max_pain']} | {c['atm']} straddle closed at {c['straddle']}")
    f = B.get("positions")
    if f:
        print(f"FII index futures {f['FII']['index_fut_long_pct']}% long | retail {f['Client']['index_fut_long_pct']}% long")
    t = O["chains"][1] if exp_today and len(O["chains"]) > 1 else c
    print(f"YB long: 5-min close at or above {N['yb_long']} | YB short: at or below {N['yb_short']} (valid only if the open is on the other side of it)")
    if exp_today:
        print("EXPIRY DAY: no real option buys (expiry trades averaged about zero or worse in both setups)")
    elif c["expiry"] == B["next_session"]:
        print("Day before expiry: premium stop must be at least 10-15 points")
    base = round(op / 50) * 50
    for side, i, sg in (("CALL", 0, -1), ("PUT", 1, 1)):
        for itm in (100, 50, 0):
            strike = base + sg * itm
            pr = t["prices"].get(str(strike))
            if pr and pr[i] and pr[i] * t["lot"] <= 0.95 * a.balance:
                break
        else:
            print(f"{side}: no strike from 100 in the money to at the money fits Rs {a.balance:,.0f}: watch only"); continue
        d = {100: .68, 50: .6, 0: .52}[itm] * t["lot"] * N["adr10"]
        print(f"{side}: {t['expiry']} {strike} ({f'{itm} in the money' if itm else 'at the money'}), closed at {pr[i]} yesterday (not today's price), one lot of {t['lot']} = Rs {pr[i] * t['lot']:,.0f}; "
              f"a normal stop loses about Rs {.155 * d:,.0f}-{.21 * d:,.0f} = {15.5 * d / a.balance:.0f}-{21 * d / a.balance:.0f}% of the balance")


def gate(s, side):
    x, bad, warn = ST.get(s), [], []
    if not x:
        return ["not in the list of stocks with Rs 100 cr+ turnover yesterday"], [], None
    sec = next((z for z in B["sectors"] if z["sector"] == x["sector"]), None)
    sd = 1 if side == "BUY" else -1
    if s in (B.get("ban") or []): bad.append("F&O ban")
    if (B.get("results") or {}).get(s) == "today": bad.append("results today")
    if s in (B.get("fo_entering") or []): bad.append("about to enter F&O")
    if x["split"]: bad.append(f"split or bonus on {x['split']}: averages unreliable")
    if x.get("remark"): bad.append(f"surveillance: {x['remark']}")
    if abs(x["chg"]) >= 6: bad.append(f"moved {x['chg']}% yesterday")
    if x["move10"] < 2: bad.append(f"moves only {x['move10']}% a day")
    if sec and sd * sec["chg"] < 0: bad.append(f"sector went the other way yesterday ({sec['sector']} {sec['chg']:+}%)")
    if sd * x["chg"] < 0: bad.append(f"stock went the other way yesterday ({x['chg']:+}%)")
    if sd > 0 and x["last"] < x["sma20"]: bad.append("below its 20-day average")
    stop = x["last"] * .005 if side == "SHORT" else x["last"] * .01
    n = int(risk // stop)
    if n < 3: bad.append(f"only {n} shares fit the risk")
    if not x["fo"]:
        (bad if sd < 0 else warn).append(f"not in F&O (price limit {x.get('band', '?')}%)")
    if (B.get("results") or {}).get(s) == "tomorrow": warn.append("results tomorrow")
    if WL and sd > 0:
        w = [t for k, t in AVOID.items() if s in WL["avoid"][k]]
        if w: warn.append(f"on an avoid list ({', '.join(w)}): day trade only, never hold overnight")
    if not B.get("ban"): bad.append("ban list not read")
    if not B.get("results"): bad.append("results list not read")
    return bad, warn, (x, sec, n, stop)


def watchlists():
    print("\nWATCHLISTS:", WL_WHY or f"{WL['stocks']} stocks sorted at the {WL['date']} close" + (f" | gaps: {'; '.join(WL['problems'])}" if WL["problems"] else ""))
    if not WL:
        return
    d = list(WL["dip"].items())
    print(f"Dip in uptrend, PAPER: buy at today's open, sell at the close on {WL['dip_exit']}, no stop. {len(d)} names, first 5:",
          " · ".join(f"{s} {x['close']} ({x['chg']:+}%, 12 months {x['year']:+}%)" for s, x in d[:5]) or "none")
    q = WL["paper"]
    print(f"  Paper score before charges: {q['closed']} closed" + (f", {q['won']}% won, average {q['avg_gross']:+}%" if q["closed"] else "")
          + (f"; first-5 names {q['top5_closed']} closed, average {q['top5_avg_gross']:+}%" if q["top5_closed"] else "") + f" | {q['open']} open")
    n = [(s, k) for k in ("good_news", "stretched") for s in WL[k] if (ST.get(s) or {}).get("fo") and s not in (B.get("ban") or [])]
    print("Extra day shorts, PAPER (good-news jump or stretched, F&O only):", " · ".join(f"{s} ({k.replace('_', ' ')})" for s, k in n) or "none")
    big = lambda k: [s for s in WL["avoid"][k] if s in ST]
    print("AVOID buying to hold overnight (Rs 100 cr+ names):", " | ".join(f"{t}: {', '.join(big(k)) or 'none'}" for k, t in AVOID.items()))
    if today[5:7] in ("01", "04", "07", "10") and today[:7] != B["prev_session"][:7]:
        print("LEADERS, quarterly refresh day (investing, equal amounts of all 15):", ", ".join(WL["leaders"]))


def intraday():
    print("\nINTRADAY LIST:", IL_WHY or f"the F&O stocks most likely to move today, up OR down (not a direction), biggest first" + (f" | gaps: {'; '.join(IL['problems'])}" if IL["problems"] else ""))
    if not IL:
        return
    out = [s for s in IL["movers"] if s in (B.get("ban") or []) or (B.get("results") or {}).get(s) == "today"]
    on = [z for z in IL["movers"].items() if z[0] not in out]
    need = lambda x: f"{x['vol15'] * 5 / 1e5:.1f} lakh" if x["vol15"] else "not read"
    for s, x in on[:15]:
        print(f"  {s} [{x['sector']}] {x['close']} ({x['chg']:+}%) | moves {x['range']}% a day | yesterday {x['low']}-{x['high']} | TRAP needs {need(x)} shares by 9:30")
    print("  Next, for TRAP only:", " · ".join(f"{s} {need(x)}" for s, x in on[15:]))
    if out:
        print("  Left out (ban or results today):", ", ".join(out))
    m, q = IL["movers_score"], IL["paper"]
    print("List record since 1 Jan 2027:", f"{m['moved']} of {m['names']} names moved 2%+ after 9:30 ({100 * m['moved'] / m['names']:.0f}%)" if m else "no days yet", "| tested 2022-26: 65% of the first 15, against 33% for all F&O stocks")
    say = lambda k: f"{q[k]['trades']} trades" + (f", {q[k]['won']}% won, average {q[k]['avg_net']:+}% after 0.12% charges" if q[k]["trades"] else "")
    print(f"TRAP short on list names, PAPER: {say('TRAP')} | on other F&O names: {say('TRAP-OTHER')}")
    print(f"WASHOUT buy, PAPER, {'ON today' if IL['washout_on'] else 'off today (the average stock did not fall 1% yesterday)'}: {say('WASHOUT')}")
    if "EXTRA" in q:
        print(f"Other PAPER scores: extra day shorts {say('EXTRA')} | S {say('S')} | S2 {say('S2')} | reclaim buy (first 15 names) {say('RECLAIM')}")
    pos = a.balance / 100 / .023
    print(f"TRAP size: 1% risk with its usual 2.3% stop = Rs {pos:,.0f} position, charges about 0.28% (Rs {pos * .0028:,.0f}). Rs 40,000 on margin: charges about 0.16% (Rs 64), a stop costs about Rs 920 = {92000 / a.balance:.0f}% of the balance")


op = nifty() if N else print("\nNIFTY: not read, no levels")
if N:
    option_block(op)
if ST:
    print(f"\nCASH: {B['cash'] or 'not read'} | stocks up/down yesterday {B['breadth']['up']}/{B['breadth']['down']}")
    print("SECTORS, median stock (1 day / 5 days / share up):", " · ".join(f"{z['sector']} {z['chg']:+}/{z['chg5']:+}/{z['up']}%" for z in B["sectors"]))
    print("INDICES:", " · ".join(f"{k} {z['chg']:+}%" for k, z in (B.get("indices") or {}).items()))
    print("Ban:", ", ".join(B.get("ban") or ["NOT READ"]), "| entering F&O:", ", ".join(B.get("fo_entering") or ["none"]), "| results today:", ", ".join(k for k, v in (B.get("results") or {}).items() if v == "today" and k in ST) or "none of the liquid names")
    KEY = ("order", "contract", "acqui", "approv", "usfda", "stake", "result", "raising", "cyber", "penalty", "fire", "rating", "merger", "demerger", "buyback", "resign", "agreement", "award", "search", "default", "business update")
    nw = [(s, t) for s, v in (B.get("news") or {}).items() if s in ST and ST[s]["fo"] for t in v[:1] if any(k in t.lower() for k in KEY)]
    print(f"FILINGS since the last session ({len(nw)} F&O names; read before picking):")
    for s, t in sorted(nw, key=lambda z: -ST[z[0]]["turnover_cr"])[:15]:
        print(f"  {s} [{ST[s]['sector']}] {t[:190]}")
    print("Setup R:", B.get("setup_r") or "none")
intraday()
watchlists()
print("WORLD:", " · ".join(f"{k} {z['value']} ({z['chg']:+}%, {z['at']}{', ' + z['contract'] if k == 'Brent' else ''})" for k, z in (B.get("world") or {}).items()) or "not read")
if ST and not a.pick:
    for side, secs in (("SHORT", B["sectors"][:3]), ("BUY", B["sectors"][::-1][:3])):
        print(f"\n{side} shortlist (3 {'weakest' if side == 'SHORT' else 'strongest'} sectors, passes every gate; no order of merit was proven, so news decides):")
        c = []
        for s, x in ST.items():
            if x["sector"] in [z["sector"] for z in secs]:
                bad, warn, m = gate(s, side)
                if not bad:
                    c.append((x["move10"], s, x, warn, m))
        for mv, s, x, warn, m in sorted(c, key=lambda z: -z[0])[:8]:
            nw = (B.get("news") or {}).get(s)
            print(f"  {s} [{x['sector']}] {x['last']} {x['chg']:+}% (5 days {x['chg5']:+}%), moves {mv}% a day, turnover {x['turn_x']}x, closed {x['close_loc']}% up its range, {m[2]} shares | {'; '.join(warn) or 'ok'} | news: {(nw[0][:150] if nw else 'no filing since the last session')}")
        if not c:
            print("  none passes")
for q in a.pick:
    s, side = q.upper().split(":")
    bad, warn, m = gate(s, side)
    print(f"\n{s} {side}: {'REJECT: ' + '; '.join(bad) if bad else 'PASS'}" + (f" | note: {'; '.join(warn)}" if warn else ""))
    if m:
        x, sec, n, stop = m
        pos = n * x["last"]
        ch = 2 * min(20, max(5, pos * .001)) * 1.18 + pos * .00034
        print(f"  last {x['last']}, {x['chg']:+}%, 20-day avg {x['sma20']}, range {x['low']}-{x['high']}; assumed stop {stop:.2f} -> {n} shares = Rs {pos:,.0f}, charges Rs {ch:.0f} = {ch / max(n * stop, 1):.2f}R; for any other stop: shares = {risk:.0f} / stop")
        for t in (B.get("news") or {}).get(s, ["no exchange filing since the last session: still search the news"]):
            print("  news:", t)
