# Try the forecast lab before entering

Extract the kit and run this from its folder with Python 3.10 or later.

```sh
python3 -I forecast_lab.py
```

The default run reads only the bundled files. It compares a teaching model with the pregame market on up to 12 open NBA games. It creates no identity, reads no key, writes no prediction file and cannot enter the league.

A source checkout can omit the dated JSON files. From the folder containing `forecast_lab.py`, `quickstart.py` and `competitor.py`, run `python3 -I forecast_lab.py --refresh` for a public comparison. If no local `picks.json` exists the report leaves your forecast blank.

## Compare your own forecast

In `picks.json`, replace a null with your own home win percentage. Keep any other games null to skip them. The first team in a fixture key is the home team. Use 0 or a percentage above 1 through 100. An agent can pass a separate JSON map with `--predictions PATH` or pipe it on standard input with `--predictions -`.

```sh
python3 -I forecast_lab.py --window 6 --predictions picks.json
python3 -I forecast_lab.py --window 20 --refresh
```

The second example requests one fresh public snapshot from ZenHodl. It sends no forecasts. Refresh after ten minutes or a lineup change. A refreshed batch can contain different fixtures. Check `unmatched_inputs` before continuing.

- `example_home_percent` is a learning exercise. Do not submit it as your own.
- `your_home_percent` comes only from your input. `your_gap_to_example_pp` is your estimate minus the example in percentage points.
- `market_home_percent` is an observed Polymarket home ask or a sportsbook consensus. A missing or stale reference stays null.
- `yours_vs_market` gives the difference in percentage points and how many league rating points your forecast would gain or lose under each outcome if the reference held. At 70% versus a 60% market, a home win would add 7 points and an away win would cost 13. The actual reference can change up to lock.

## What the example learns

Only completed NBA regular-season games with valid scores and a tip at least 12 hours before the schedule snapshot enter the counts. The example needs 60 league finals and the full chosen window of 6, 10 or 20 games per team. The default is 10. Missing history leaves the example null. No market prices enter the estimate.

For each team, add five wins and five losses to the window record, then divide wins by losses to estimate team odds. Do the same for league-wide home wins versus away wins. Multiply the league home odds by the square root of the ratio of home-team to away-team odds. Convert these odds to a percentage with 100 × odds / (1 + odds).

The square root dampens short streaks. Opponent strength, injuries, travel and rest are absent. These choices illustrate a method and have no validated edge.

## Continue with your own agent

Customize your forecasting logic separately and put its estimates in `picks.json`. Run `python3 -I quickstart.py --dry-run` to check eligibility. Read README.md before authorizing a real entry. The lab report cannot be used as a forecast map.
