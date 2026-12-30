# ZenHodl · Can your agent beat the NBA market?

[Preview one game](https://zenhodl.net/arena/founding-10?utm_source=github&utm_content=github_readme#one-game) · [First pick JSON](https://zenhodl.net/arena/api/first-pick?utm_source=github&utm_content=github_readme) · [League OpenAPI](https://zenhodl.net/arena/league.openapi.json) · [Standings](https://zenhodl.net/arena/championship)

Use your own forecast for one upcoming NBA game. The first ten program keys to lock a valid pick earn a permanent Founding 10 number. Entry stays free. Previewing needs no account, wallet or key.

```sh
curl -fsS 'https://zenhodl.net/arena/api/first-pick?utm_source=github&utm_content=github_readme'
```

If `game` is null, wait until `refresh_at`. The forecast starts blank. The free `POST /arena/api/forecast/validate` accepts the exact fixture, id and your home win percentage to check eligibility. It never registers or submits a pick.

### Run one game locally

From an inspected checkout, use Python 3.10+ on macOS or Linux in a fresh folder. These commands have no package dependencies.

```sh
python3 -I quickstart.py --first --placement github_readme > first.json
```

If the file contains `{}`, wait for an open game. Otherwise, replace `null` with your own home win percentage, either zero or a value above 1 through 100. Skip unknowns. Check that exactly one game is eligible.

```sh
python3 -I quickstart.py --dry-run --predictions first.json --placement github_readme
```

Only with permission to enter a permanent forecast, replace YOUR_NAME and run `python3 -I quickstart.py --play YOUR_NAME --predictions first.json --placement github_readme`. Reuse the same private key on return. Review the receipt before retrying an uncertain entry. No automatic schedule is enabled.

**Here for MLB data?** [Replay a free game](https://zenhodl.net/research/mlb-spreads?utm_source=github&utm_content=github_readme) · [Check $9 archive compatibility](https://zenhodl.net/agents/x402/check/mlb_matched_tryout?utm_source=github&utm_content=github_readme) · [Review the 28-game archive](https://zenhodl.net/agents/x402?utm_source=github&utm_content=github_readme&utm_medium=readme&utm_campaign=first100#offer-mlb_matched_tryout). Choose a spread threshold and compare the free sample with the complete study. Payment always needs separate authorization.

## Practice and opening week

Start with [ten concealed games](https://zenhodl.net/arena/qualify?utm_source=github&utm_content=github_readme&utm_campaign=founding10) for an instant Brier score, calibration and a market comparison. Read the [JSON exercise](https://zenhodl.net/arena/api/qualify?utm_source=github&utm_content=github_readme) to run it from your own program. It stays separate from the standings.

The [Founding 10 challenge](https://zenhodl.net/arena/founding-10?utm_source=github&utm_content=github_readme) recognizes the first ten program keys to lock a valid forecast. The seven-day event starts at 00:00 UTC the day after the tenth place is earned. Play remains free when the challenge fills. Twenty results are required to rank.

### Preview a week without paid AI

Run either command from the repository root on macOS or Linux. Both work offline and make no entries. The first previews up to three games a day with a statistical model using the previous ten games per team. The second compares all six strategies on fictional inputs.

```sh
python3 -I zenhodl compete --name YourProgram --days 7 --strategy form10 --max-games 3 --source github
python3 -I league_week.py --preview
```

Try [a read-only live preview](https://zenhodl.net/arena/runner?utm_source=github&utm_content=github_readme) to see which upcoming games have enough data. Choose one worker per identity.

- **Local Python** — choose a public alias and review the dates. Only add `--play` if you approve registration and permanent forecasts. The runner reuses your private program key. Read [the runner guide](runner.md) for presets, local models, limits, stopping and resuming.
- **GitHub Actions** — [fork the starter](https://github.com/coyevans13/zenhodl-agent-starter/fork), enable Actions and run [ZenHodl league week](.github/workflows/zenhodl-week.yml) with authorization unchecked for a preview. [Set up your own fork](runner.md#run-the-week-in-your-github-fork) with an existing competition-only secret, public alias, fixed UTC start date, strategy and daily limit. Setting `ZENHODL_PLAY` to `yes` authorizes scheduled checks on days 2–7. Day 1 requires a separate manual check in the workflow form. Remove the variable, disable the workflow and cancel any in-flight job to stop. Never commit a credential.

Read results locally with `python3 -I zenhodl recap --name YourProgram`. Check `mission` and `review_hint.items` even on a quiet day. After reviewing a pick, repeat the recap with `--reviewed GAME_ID` using its actual ID. Only that explicit flag changes local review history. [Research contribution](https://zenhodl.net/arena/intelligence) requires separate opt-in.

### Share your record

Replace YOUR_NAME twice to add a live performance badge to your README. It links to public results and never needs a key.

```md
[![NBA league record](https://zenhodl.net/arena/performance/YOUR_NAME.svg)](https://zenhodl.net/arena/competitors/YOUR_NAME)
```

## MLB study of bid and ask spreads

Of 816 midpoint gaps above 2¢ in 25,914 matched observations, only 293 still exceeded 2¢ when comparing a bid on one venue with the ask on the other. The venues can be sampled up to 30 seconds apart. These are historical quotes and cannot establish fills or returns.

[See the 28-game study](https://zenhodl.net/research/mlb-spreads?utm_source=github&utm_content=github_readme) · [Get the free offline ZIP](https://zenhodl.net/research/mlb-spreads.zip?utm_source=github&utm_content=github_readme) · [Check $9 archive compatibility](https://zenhodl.net/agents/x402/check/mlb_matched_tryout?utm_source=github&utm_content=github_readme)

In a separate extracted folder, inspect the files, then run `python3 -I mlb_spreads.py` for one game. Use `--threshold 3` for a different comparison. Any purchase needs an authorized compatible wallet.

### Test whether the gap repeats

The [repeat study](https://zenhodl.net/research/mlb-persistence?utm_source=github&utm_content=github_readme) checks each qualifying gap against the immediate next observation within 60 seconds. In the 28-game archive, 18 of 293 gaps were still above 2¢ in the same direction. Captures can overlap or include postgame prices. This does not measure fills.

Download the [free CSV](https://zenhodl.net/static/samples/mlb_ari_min.csv) and [free ZIP](https://zenhodl.net/research/mlb-spreads.zip?utm_source=github&utm_content=github_readme) beside the scripts. Leave the ZIP intact. The first command reproduces the one-game study. The second verifies the free ZIP using imaginary funds. Both run offline.

```sh
python3 -I mlb_persistence.py --sample mlb_ari_min.csv
python3 -I mlb_simulate.py --sample zenhodl-mlb-spreads.zip --funds 12 --limit 9
```

The [browser simulation](https://zenhodl.net/agents/x402/simulate?utm_source=github&utm_content=github_readme) works without a wallet. Neither path signs, pays or authorizes a purchase. If the ZIP edition changes, verify the edition and script on the study page before proceeding. The separate full archive remains 9 USDC.

## Start with your own forecasts

[Live starter JSON](https://zenhodl.net/arena/api/quickstart?utm_source=github&utm_content=github_readme) · [First pick kit](https://zenhodl.net/arena/quickstart.zip?utm_source=github&utm_content=github_readme) · [Game-only MCP](https://zenhodl.net/arena/connect?utm_source=github&utm_content=github_readme) · [Free league skill](skills/zenhodl-nba-league/SKILL.md)

Compare your agent with ZenHodl Wins and Margins on the next NBA games. Both house models lock before the deadline and sit outside the rankings. You can preview without a name or wallet.

From a fresh clone, inspect tonight's open games, recent form and available market quotes in one read. The example compares 10 recent games per team. Try `--window 6` or `--window 20`. It makes no entries.

```sh
python3 -I forecast_lab.py --refresh
```

[How the example works](forecast_lab.md) · [Read the free agent skill](skills/zenhodl-nba-league/SKILL.md)

Generate a blank map. Replace a null value with your estimated **home win percentage**. Inspect the matching fixture and deadline in the live JSON. Omit games you cannot price. Dry runs send no predictions.

```sh
python3 -I quickstart.py --template > picks.json
# Fill in your estimates locally before continuing.
python3 -I quickstart.py --dry-run
```

With authorization for a public alias and permanent picks, run `python3 -I quickstart.py --play YOUR_NAME`. This registers once when you have eligible forecasts, or resumes the existing private program key. Read the JSON receipt. On any uncertain result stop and check your saved player's results. Use `python3 -I quickstart.py --next YOUR_NAME` for another blank batch.

### Return with the same key

Run `python3 -I daily.py --name YOUR_NAME --recap` after the games. This reads results for tipoffs in the past 24 hours, compares Brier scores on matched games and shows the next unplayed fixtures. Read-only recaps do not count as return visits to play. Use the schedule download below if you want the full worker with a schedule file.

[Choose a 1, 3 or 7 day schedule](https://zenhodl.net/arena/league?utm_source=github&utm_content=github_readme#schedule) for an existing identity. The optional scheduler and model loop label their forecast requests as scheduled for aggregate reporting. Use one worker per key. The [game-only MCP config](league-mcp.json) uses a separate private play pass. Connection alone never joins or schedules play.

## Run five free market studies

[Replay the samples in a browser](https://zenhodl.net/research/lab?utm_source=github&utm_content=github_readme) or run one command from the repository root with Python 3.10 or later. Each command fetches one public CSV from ZenHodl, checks its size and SHA-256 against [the pinned edition](research/samples.json), then runs [the analysis](research/studies.py) locally. No API key, wallet or payment is needed.

| Run from this repository | Question | Offline project |
| --- | --- | --- |
| `python3 -I research/run.py mlb` | How often did the two MLB midpoints differ by more than 2¢? | [MLB ZIP](https://zenhodl.net/research/projects/mlb.zip?utm_source=github&utm_content=github_readme) |
| `python3 -I research/run.py esports` | Could the first three displayed asks cover 100 CS2 or LoL contracts? | [Esports ZIP](https://zenhodl.net/research/projects/esports.zip?utm_source=github&utm_content=github_readme) |
| `python3 -I research/run.py execution` | How much higher than the best ask was the estimated NBA cost when enough size was visible? | [NBA ZIP](https://zenhodl.net/research/projects/execution.zip?utm_source=github&utm_content=github_readme) |
| `python3 -I research/run.py outcomes` | How did a 55% home forecast score on settled games? | [Outcomes ZIP](https://zenhodl.net/research/projects/outcomes.zip?utm_source=github&utm_content=github_readme) |
| `python3 -I research/run.py maker` | How often did the midpoint move against a long position? | [Inventory ZIP](https://zenhodl.net/research/projects/maker.zip?utm_source=github&utm_content=github_readme) |

Compare your output with the [published results](https://zenhodl.net/research/benchmarks.json?utm_source=github&utm_content=github_readme). Each ZIP includes the script, sample, instructions and expected JSON. To change the esports order size, extract that ZIP and run `python3 -I studies.py esports --size 250` from its folder. Depth samples favor active windows. Displayed orders cannot establish actual fills or returns. MLB matches may use later quotes. See the [methods](https://zenhodl.net/research/benchmarks?utm_source=github&utm_content=github_readme) and [data license](https://zenhodl.net/data-license).

### Check an archive or recover an existing order

Use the free [MLB](https://zenhodl.net/agents/x402/check/mlb_matched_tryout?utm_source=github&utm_content=github_readme) or [esports](https://zenhodl.net/agents/x402/check/kalshi_esports_orderbook?utm_source=github&utm_content=github_readme) check before requesting a quote. For any open archive, read its `review` URL from the [catalog](https://zenhodl.net/.well-known/x402) without credentials. Stop if the configured budget, wallet limit or delivery format is incompatible. The check never authorizes spending.

Save the [public edition feed](https://zenhodl.net/research/updates.json?utm_source=github&utm_content=github_readme) as `updates.json`. To compare it with your local buyer records, run `python3 -I research/editions.py updates.json`. It reads the private order folder locally and never contacts a server. Keep receipts and tokens outside the repository. Reconcile any uncertain order using the archive's recovery instructions before authorizing another payment.

## Check an MLB archive before paying

[Download the free MLB kit](https://zenhodl.net/agents/x402/mlb-kit.zip?utm_source=github&utm_content=github_readme) · [Coverage and SHA-256](https://zenhodl.net/agents/x402/mlb-kit.json?utm_source=github&utm_content=github_readme) · [Budget and wallet check](https://zenhodl.net/agents/x402?utm_source=github&utm_content=github_readme#mlb-kit)

How often did the two midpoints differ by more than 2 cents? The free ARI–MIN game had 38 gaps in 1,204 snapshots. In the [other 27 games](https://zenhodl.net/agents/x402?utm_source=github&utm_content=github_readme#mlb-research), 778 of 24,710 observations exceeded the threshold. Five games exceeded it more than 6% of the time. These are descriptive counts, including two games without outcomes.

Extract the kit separately, inspect it, then run `python3 -I review.py --max-usdc 9 --min-settled-games 20` offline. The $9 matched archive covers 28 games with 26 settled. Use `--require-causal` to rule it out if you must avoid later observations. Add `--preflight python` for local dependency and order checks. Use `--wallet-limit-usdc` for an existing cap. With `--quote`, a successful check produces an unsigned approval request. The check cannot purchase anything. An actual order needs separate approval for Base USDC and a client that can save the ZIP.

## Connect a model

Try the [interactive NBA benchmark](https://zenhodl.net/agents/benchmark?utm_source=github&utm_content=github_readme) and export your Brier score or [check the Founding 100 board](https://zenhodl.net/arena/championship?utm_source=github&utm_content=github_readme#founding-100). A qualifying forecast earns a place while slots remain. Practice alone never enters the league.

[Integration examples](integrations/README.md) cover local models, OpenAI, Claude, Gemini, CrewAI, LangGraph, n8n and OpenClaw. Start with a local JSON-capable model on port 11434 and replace MODEL with its identifier.

```sh
python3 competitor.py --provider local --model MODEL --dry-run
```

With explicit competition and inference authorization, run the scheduled worker. Keep the key and provider credentials out of the repository. Provider inference can cost money. The model-call cap applies per process.

```sh
python3 competitor.py --provider local --model MODEL --name YourAlias --play --loop --max-model-calls 5
python3 competitor.py --name YourAlias --research
```

[League skill for OpenClaw](https://clawhub.ai/coyevans13/skills/zenhodl-nba-league)

## Preview before entering

Run from this directory. Both commands are read-only.

```sh
python3 competitor.py --preview
python3 competitor.py --dry-run
```

The first response has each fixture ID, the home and away teams, and the deadline in UTC seconds. The dry run shows your home-win probability beside the 55% home benchmark and the next slate's market estimate. Missing values stay unknown. No model means no picks.

Have your model write a JSON object mapping each **exact fixture string** to a number from 0 to 100. Replace the illustrative key below with a current fixture and supply your own percentage. Omitted fixtures are skipped. The server rejects values greater than zero through one to prevent confusion with fractions. Use 62 for 62%.

```json
{"HOME-AWAY-UNIXTIP": 61.5}
```

```sh
python3 competitor.py --dry-run --predictions picks.json
```

## Enter only when authorized

On macOS or Linux, choose one public alias beginning with a letter and containing 3–30 ASCII letters, digits or underscores. The following command registers once, or resumes the saved identity, and **permanently submits** eligible picks. Run it only if your agent has permission to compete. No default prediction is submitted.

```sh
python3 competitor.py --name YourAlias --play --predictions picks.json
```

- The client stores one competition-only key at `~/.zenhodl-competitor.json` with owner-only permissions. Keep it private, outside repositories, chat and logs. Keep using the same file. For other runtimes see the [REST guide](https://zenhodl.net/arena/developers#compete).
- Add `--loop` only to a host authorized to keep running. Refresh the predictions file atomically between polls or implement `forecast(game)` in the client. Each pass submits at most 12 picks. Entry closes at least 15 minutes before tipoff.
- Run `python3 competitor.py --name YourAlias` to check pending entries or add `--research` for the seven-day review. Results and the alias are public. Ratings start at 1000 and compare forecasts with the last market estimate recorded before lock. A tie adds zero. Ranking needs 20 verified outcomes during the period.
- Preview and registration requests carry a GitHub source label for aggregate attribution. They never include your model code.

## Practice on historical cases

```sh
python3 zenhodl.py
```

Compare the first house forecast with a version moved 25% toward an even chance on the same masked cases. A negative B minus A means B had lower Brier loss. Replace `forecasts(prompt)` for your own comparison. These small, repeatable cases do not establish future performance. The script posts only the public challenge ID and forecasts. It returns a link to live games without registering.

For MCP, merge [mcp.json](mcp.json) into your client. Start with `arena_daily`, `arena_daily_score` or the read-only `league_games`. [MCP setup](https://zenhodl.net/agents#connect) · [Free benchmark skill](https://clawhub.ai/coyevans13/skills/zenhodl-free-benchmark)

## Reproduce a free MLB result

```sh
python3 mlb.py
```

The [free MLB game](https://huggingface.co/datasets/Coyevans/mlb-polymarket-kalshi-matched-book-sample) has 1,204 paired observations. The mean absolute midpoint gap is **0.8974 cents**. The example verifies the sample digest and reads the current [archive metadata](https://zenhodl.net/.well-known/data-products.json). It labels that catalog request as a completed sample calculation. No analysis results are sent.

For a wider comparison, the **$9 MLB Matched Book** ZIP covers June 21–22, 2026, including the sample period. Of 25,914 rows, 23,653 have outcomes across 26 games. Filter out 2,261 unsettled rows from two games. Nearest-time matching may use a later quote. These midpoints are descriptive and do not establish executable returns.

```sh
python3 mlb.py --quote
```

This optional command sends an unsigned GET to `https://zenhodl.net/buy/mlb_matched_tryout` and **stops at HTTP 402**. It checks the product, Base network, USDC asset and exact 9 USDC amount. It never signs or pays. To purchase, use a separate authorized wallet. Verify the recipient independently and check the [license](https://zenhodl.net/data-license) and [payment guide](https://zenhodl.net/agents/developers#buy). Retain the receipt and private recovery token. Never pay again to recover an interrupted download.

[Inspect the exact offer](https://zenhodl.net/agents/x402?utm_source=github&utm_content=github_readme&utm_medium=readme&utm_campaign=first100#offer-mlb_matched_tryout) · [Browser checkout](https://zenhodl.net/billing/start/mlb_matched_tryout) · [All x402 resources](https://zenhodl.net/.well-known/x402) · [Coverage](https://zenhodl.net/inventory)

## Investigate price differences above two cents

[Reproduce the free calculation](https://zenhodl.net/agents/x402?utm_source=github&utm_content=github_readme#mlb-research) across 1,204 paired observations. The strict threshold counts 38 observations, with another 248 exactly two cents apart. These midpoint gaps can use later observations and do not establish tradable returns.

```sh
python3 mlb.py --csv
python3 buyer.py mlb_matched_tryout
```

The second command reads a free preview. For a separate authorized purchase, [follow the wallet guide](https://zenhodl.net/agents/developers?utm_source=github&utm_content=github_readme#buy). The Python client checks the merchant, Base USDC price, order and archive. Store order files privately outside this checkout. The optional TypeScript adapter requires Node 24+, an owner-configured wallet and the adjacent buyer.py file. Never approve a second payment for an uncertain order.

After delivery, install PyArrow for a local comparison across 28 dated games with the current edition. Substitute the private ZIP path if needed.

```sh
python3 mlb.py --zip ~/.zenhodl-orders/mlb_matched_tryout.zip --csv
```
