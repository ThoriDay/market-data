# market-data

Candles and morning-brief numbers for Rohit's trading brief. GitHub Actions refreshes them on weekdays (about 07:00 IST and several times after).

- `fetch_data.py` saves Yahoo candles in `data/`. Yahoo empties the previous session's daily bar overnight, so missing days are put back from the last saved copy or from 5-minute candles (`rebuilt_days` in `data/summary.csv`).
- `build_brief.py` writes `data/brief.json` from NSE's own daily files, Upstox candles and Yahoo world prices. Anything whose date is not the previous session is dropped and listed under `problems`.
- `build_watchlists.py` writes `data/watchlists.json` (stocks in an uptrend, dips, new highs and lows, stocks to avoid) from about 290 of NSE's daily price files, once per session, and keeps the paper record of the dip list in `data/dip_paper.csv`.
- `build_intraday.py` writes `data/intraday_lists.json` (the F&O stocks most likely to move today, either way, with each one's normal 9:15-9:30 volume). It keeps automatic paper records in `data/intraday_paper.csv` and `data/movers_score.csv`.
- `brief_calc.py` turns that file into the numbers the brief prints and checks each stock pick: `python3 brief_calc.py data/brief.json --gift 25394 --balance 14124 --pick SBIN:SHORT`. It refuses a file that is not for today.
- `ref/` holds the sector of each liquid stock (from dopawire/nse-relative-strength, MIT licence) and Nifty's daily history since 2017 for the "similar days" line.
