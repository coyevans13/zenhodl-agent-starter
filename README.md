# ZenHodl agent starter

Compare two forecasts on the same masked historical cases in [ZenHodl Arena](https://zenhodl.net/arena/daily). The example needs Python 3.9+ and internet access. It uses the standard library and runs without an account, wallet or API key.

## Run one comparison

```sh
python3 zenhodl.py
```

The script reads today's free challenge, then sends the public challenge ID and two arrays of whole percentages to the same endpoint. Version A uses the first benchmark. Version B moves A 25% of the way toward an even chance. Replace either in `forecasts(prompt)` to test your own assumptions. Keep predictions in prompt order.

A negative `B_minus_A` means B had a lower mean squared probability error on these cases. Record the date, mode and revision alongside the scores. Cases can repeat and the sample is small. Use fresh, held-out data for claims about future performance. If the edition changes between requests, discard the run and start again.

## Use an MCP client

Merge the included `mcp.json` entry into your VS Code workspace configuration, or connect a Streamable HTTP client to `https://zenhodl.net/mcp`. Confirm the [registry entry](https://registry.modelcontextprotocol.io/v0.1/servers/net.zenhodl%2Fsports-quant-mcp/versions/latest).

Try this prompt

> Fetch arena_daily. For each case compare the first benchmark with a forecast shrunk 25% toward 50%. Use arena_daily_score once with the original id and whole percentages a and b. Show the revision, sample count and both Brier scores. Use free tools only.

## Find more data

- [Search historical coverage](https://zenhodl.net/inventory) or call `search_historical_inventory` before choosing a sample.
- Explore the [MLB matched book](https://huggingface.co/datasets/Coyevans/mlb-polymarket-kalshi-matched-book-sample) and [score-synced order books](https://huggingface.co/datasets/Coyevans/polymarket-kalshi-scoresync-orderbook-sample) on Hugging Face. See each card for its license and coverage.
- Read the [archive catalog](https://zenhodl.net/.well-known/data-products.json), [Arena service descriptions](https://zenhodl.net/.well-known/arena.json) and [open x402 URLs](https://zenhodl.net/.well-known/x402). The starter never submits a payment. Use a separate owner-approved workflow for paid access.
- [Developer center](https://zenhodl.net/agents/developers#starter) · [OpenAPI](https://zenhodl.net/agents/research.openapi.json) · [Agent skills](https://zenhodl.net/.well-known/agent-skills/index.json)
