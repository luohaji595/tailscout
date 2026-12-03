# TailScout 🔭

**A Solana long-tail token research agent.** TailScout continuously scans
Solana's long tail — trending pools, brand-new pools, and the wider
Solana-ecosystem market — scores every candidate with a transparent,
explainable model, flags the dangerous ones in plain English, and writes
a Markdown research brief. In watch mode it remembers what it has seen
and only speaks up when something changes materially.

Built during the **Long Tail hackathon (Dec 2026)** — CoinGecko API ×
Superteam, **AI Agents track**. Pure Python 3 standard library: no pip
installs, no build step, judges can run it as-is.

## Quickstart

```bash
export COINGECKO_API_KEY="your-coingecko-pro-key"   # never commit this

python3 main.py brief            # one scan -> briefs/brief-<timestamp>.md
python3 main.py brief --stdout   # one scan -> print the brief
python3 main.py watch --watch 600 --interval 120
                                 # re-scan every 120s for 10 min; material
                                 # changes are appended to ALERTS.md
python3 -m unittest discover -s tests -v   # tests need no key, no network
```

## The role of the CoinGecko API

All data comes from the CoinGecko Pro API
(`https://pro-api.coingecko.com/api/v3`, key sent as the
`x-cg-pro-api-key` header, read from the `COINGECKO_API_KEY` environment
variable — see `.env.example`). Exact endpoints used:

| Endpoint | What TailScout takes from it |
|---|---|
| `GET /ping` | connectivity check |
| `GET /onchain/networks/solana/trending_pools` | trending Solana pools: price, % changes (m5–h24), volume, reserve, creation time, buy/sell counts |
| `GET /onchain/networks/solana/new_pools` | the newest Solana pools — where both opportunity and rugs are born |
| `GET /coins/markets?vs_currency=usd&category=solana-ecosystem&order=volume_desc&price_change_percentage=24h` | top Solana-ecosystem coins for market context (stablecoins excluded by design) |
| `GET /simple/price?ids=solana&vs_currencies=usd&include_24hr_change=true` | the SOL snapshot that heads every brief |

Requests are throttled and retried on 429/5xx. If a source fails, the
scan degrades gracefully: the brief notes the degraded source instead of
crashing.

## How Solana is used

The core dataset is **Solana onchain data**: DEX pools that live on the
Solana network (Raydium, Orca, Pump.fun, …) — their reserves
(liquidity), transaction-driven volume, price action, and creation
timestamps, served by CoinGecko's onchain API. Candidates are identified
by their Solana pool and token addresses, and watch mode tracks those
addresses across scans.

## Scoring model (0–100, every point explainable)

| Component | Max | How it is earned |
|---|---|---|
| Momentum | 30 | h24 change (capped at +100%) worth 20, h1 change (capped at ±20%) worth 10 — absurd moves cannot max it |
| Volume | 25 | pools: 24h volume ÷ liquidity (full marks at 2×); market coins: turnover = volume ÷ market cap |
| Liquidity | 25 | log scale — pools: reserve $10k → 0, $10M → 25; market coins: cap $100k → 0, $1B → 25 |
| Age | 20 | sweet spot 1–7 days (20); <1h old earns 4; established market coins are neutral (12) |

**Risk flags** — each comes with a plain-English reason in the brief:

| Flag | Trigger |
|---|---|
| `THIN_LIQUIDITY` | pool reserve < $100k |
| `OVERHEATED` | +500% or more in 24h |
| `CRASH` | −50% or worse in 24h |
| `HIGH_CHURN` | 24h volume > 10× liquidity |
| `BRAND_NEW` | pool younger than 24h |

**Safety rule:** a candidate with *any* flag is capped at **59/100**, no
matter how exciting its raw numbers are — and the brief always says why.

## Agent behavior

TailScout is an agent, not a one-off report. `state.json` (gitignored)
remembers every pool it has scored. In watch mode each re-scan is diffed
against that memory, and an entry is appended to `ALERTS.md` **only** for
material changes: a pool entering the top 5, a pool gaining a new risk
flag, or a score move of ≥ 15 points. Quiet markets produce no noise.

## Sample output (real brief, 2026-12-03 — full brief in `briefs/sample-brief.md`)

> **SOL snapshot:** $64.51 (−10.8% in 24h) · **Candidates scanned:** 64
>
> **#1 PQC / SOL — score 59/100** — Price $0.000513 · 24h **+1472.2%** ·
> volume $2.0M · liquidity $78K · momentum 30/30 · volume 25/25 ·
> liquidity 7/25 · age 12/20 — *score capped at 59: THIN_LIQUIDITY,
> OVERHEATED, HIGH_CHURN*
>
> - **THIN_LIQUIDITY:** only $78,237 of liquidity — even a modest sell can move the price violently or fail to exit
> - **OVERHEATED:** up +1,472% in 24h — parabolic moves like this usually retrace hard; late entries fund early exits
> - **HIGH_CHURN:** 24h volume is 26x the pool's liquidity — churn this extreme often means wash trading or a crowd rushing the exit

That is the product in one glance: the most exciting pool of the hour,
correctly identified — and correctly *not* recommended.

## Project layout

```
main.py               CLI: brief / watch
tailscout/
  client.py           CoinGecko Pro client (retry + throttle, key from env)
  model.py            candidate model + payload normalization/dedupe
  scoring.py          the scoring model + risk flags (pure, tested)
  brief.py            Markdown brief renderer
  state.py            watch-mode memory + material-change diffing
tests/test_scoring.py stdlib unittest fixtures (healthy / moonshot / crash)
briefs/sample-brief.md  a real brief generated against the live API
```

## License

MIT — see `LICENSE`.

---

*TailScout is a research aid. Scores are a transparent heuristic, not a
prediction, and nothing in its output is financial advice. Long-tail
tokens can go to zero; verify contracts and liquidity yourself before
any decision.*
