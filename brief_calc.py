"""Turn data/brief.json into the numbers the brief prints. Standard library only.

  python3 brief_calc.py brief.json --gift 25394 --balance 14124            Nifty block, options, sectors, shortlist
  python3 brief_calc.py brief.json --balance 14124 --pick SBIN:SHORT ...   pass / fail gate and size for each stock pick
"""
import argparse
import json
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
print("Not read:", "; ".join(B["problems"]) or "nothing missing")
risk = a.balance / 100
N, O, ST = B.get("nifty"), B.get("options"), B.get("stocks") or {}


def odds(dist, adr):
    t = [(0, 95), (.1, 80), (.25, 60), (.5, 35), (.75, 20), (1, 10), (1.5, 3)]
    x = abs(dist) / adr
    for (x0, y0), (x1, y1) in zip(t, t[1:]):
        if x <= x1:
            return round(y0 + (y1 - y0) * (x - x0) / (x1 - x0))
    return 2


def nifty():
    # GIFT is a futures price: take off the futures premium to get the expected Nifty open
    basis = O["future"]["basis"] if O else 0
    op = a.gift - basis if a.gift else N["official_close"]
    gap = (op / N["official_close"] - 1) * 100
    print(f"\nNIFTY {N['date']}: official close {N['official_close']} ({N['chg']:+}%), last trade {N['last_trade']}, traded {N['traded_low']}-{N['traded_high']}, closed {N['close_loc']}% up its range, 5 days {N['chg5']:+}%")
    print(f"Expected open {op:.0f} ({gap:+.2f}%)" + ("" if a.gift else "  <- GIFT not given: flat open assumed, say so"), f"| futures premium {basis:+} removed" if a.gift and O else "")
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
    for side, i, strike in (("CALL", 0, int((op - 100) // 50) * 50), ("PUT", 1, -int(-(op + 100) // 50) * 50)):
        pr = t["prices"].get(str(strike))
        if not pr:
            print(f"{side}: {strike} price not read"); continue
        cost = pr[i] * t["lot"]
        lo, hi = 0.155 * N["adr10"] * .65 * t["lot"], 0.21 * N["adr10"] * .65 * t["lot"]
        print(f"{side}: {t['expiry']} {strike}, closed at {pr[i]} (yesterday's price, not today's), one lot of {t['lot']} = Rs {cost:,.0f}{'' if cost <= a.balance else '  DOES NOT FIT THE BALANCE'}; usual stop costs Rs {lo:,.0f}-{hi:,.0f} = {100 * lo / a.balance:.0f}-{100 * hi / a.balance:.0f}% of the balance")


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
    if abs(x["chg"]) >= 8: bad.append(f"moved {x['chg']}% yesterday")
    if x["move10"] < 2: bad.append(f"moves only {x['move10']}% a day")
    if sec and sd * sec["chg"] < 0: bad.append(f"sector went the other way yesterday ({sec['sector']} {sec['chg']:+}%)")
    if sd * x["chg"] < 0: bad.append(f"stock went the other way yesterday ({x['chg']:+}%)")
    if sd > 0 and x["last"] < x["sma20"]: bad.append("below its 20-day average")
    stop = x["last"] * .005 if side == "SHORT" else x["last"] * .01
    n = int(risk // stop)
    if n < 3: bad.append(f"only {n} shares fit the risk")
    if not x["fo"]: warn.append(f"not in F&O: price limit {x.get('band', '?')}%, check it can be shorted")
    if (B.get("results") or {}).get(s) == "tomorrow": warn.append("results tomorrow")
    if not B.get("ban"): bad.append("ban list not read")
    if not B.get("results"): bad.append("results list not read")
    return bad, warn, (x, sec, n, stop)


op = nifty() if N else print("\nNIFTY: not read, no levels")
if N:
    option_block(op)
if ST:
    print(f"\nCASH: {B['cash'] or 'not read'} | stocks up/down yesterday {B['breadth']['up']}/{B['breadth']['down']}")
    print("SECTORS, median stock (1 day / 5 days / share up):", " · ".join(f"{z['sector']} {z['chg']:+}/{z['chg5']:+}/{z['up']}%" for z in B["sectors"]))
    print("INDICES:", " · ".join(f"{k} {z['chg']:+}%" for k, z in (B.get("indices") or {}).items()))
    print("Ban:", ", ".join(B.get("ban") or ["NOT READ"]), "| entering F&O:", ", ".join(B.get("fo_entering") or ["none"]), "| results today:", ", ".join(k for k, v in (B.get("results") or {}).items() if v == "today" and k in ST) or "none of the liquid names")
    print("Setup R:", B.get("setup_r") or "none")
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
