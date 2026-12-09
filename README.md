# TailScout — a Solana long-tail research agent that grades its own calls

TailScout scans Solana's long tail with the CoinGecko API, scores every
candidate with a fully transparent model, flags the traps — and then does
the part most "AI research tools" never do: **it freezes every call it
makes into a snapshot archive, re-prices those exact pools 24h and 72h
later, and publishes a report card grading itself.** No cherry-picking is
possible: the calls are written down before the outcomes exist.

**Live dashboard:** `docs/index.html` in this repo (GitHub Pages-ready),
regenerated on every scan cycle from real runtime data.

Built for the **Long Tail Hackathon** (CoinGecko × Superteam, AI Agents
track). Pure Python 3 standard library — zero dependencies.

---

## Why this is not just another scoring script

| | Typical scoring script | TailScout |
|---|---|---|
| Runs | once, when you remember | continuously (30-min cycle) |
| Memory | none — yesterday's calls evaporate | every scan frozen to a JSONL snapshot archive |
| Track record | claimed, screenshotted, unverifiable | computed: snapshots re-priced at 24h/72h, graded in public |
| Backtest bias | backtests on today's trending list (survivorship-biased) | live report card is forward-looking — no survivorship possible; the OHLCV replay is included *with its biases labelled* |
| Failures | silent | a pool the API stops returning is recorded as **vanished**, counted separately, never quietly dropped or booked as an invented −100% |
| Benchmark | none | every cohort is compared with simply holding SOL over the same window |

## Architecture

```
CoinGecko Pro API
  ├─ /onchain/networks/solana/trending_pools     ┐
  ├─ /onchain/networks/solana/new_pools          ├─► normalize ─► score + risk flags
  ├─ /coins/markets (solana-ecosystem)           ┘        │
  └─ /simple/price (SOL benchmark)                        ├─► Markdown brief
                                                          ├─► watch-mode alerts (material changes only)
                                                          ├─► SNAPSHOT ARCHIVE (JSONL, frozen calls)
                                                          │        │
                                                          │        ▼ 24h / 72h later
                                                          │   batched re-pricing (pools/multi, /simple/price)
                                                          │        │
                                                          │        ▼
                                                          └─► REPORT CARD (flag hit rate, cohort returns,
                                                              high-score excess vs SOL, vanished count)
  OHLCV history ─► REPLAY BACKTEST (engine re-run at -72h/-96h/-120h, biases labelled)
  runtime data ─► DASHBOARD (docs/index.html)
```

Run data (snapshots, evaluations, report cards) lives **outside** the
repo in `~/workspace/longtail-scout-runtime/` — the repo holds code and
the rendered dashboard; the evidence accumulates on the machine that
runs the agent.

## Scoring model (100 points, every point explainable)

| Component | Max | Basis |
|---|---|---|
| Momentum | 30 | h24 move (hard-capped) + h1 move (hard-capped) — a +1,600% spike cannot max this alone |
| Volume strength | 25 | 24h volume relative to the pool's own liquidity (or turnover vs market cap for listed coins) |
| Liquidity / depth | 25 | log scale on pool reserve (or market cap, stricter scale) |
| Pool age | 20 | survival sweet spot: brand-new is riskiest, a few days old is best |

**Safety rule:** any risk flag caps the total score at **59**, no matter
how exciting the raw numbers are.

## Risk flags (9, all thresholds published in `tailscout/scoring.py`)

| Flag | Trigger |
|---|---|
| THIN_LIQUIDITY | reserve < $100K |
| OVERHEATED | +500% in 24h |
| CRASH | −50% in 24h |
| HIGH_CHURN | 24h volume > 10× liquidity |
| BRAND_NEW | pool < 24h old |
| MOMENTUM_DIVERGENCE *(v2)* | h1 ≥ +25% on a flat day (≤ ±5% h24), or h1 ≤ −20% while h24 ≥ +20% (rollover) |
| HOURLY_CHURN *(v2)* | last hour's volume > the pool's *entire* liquidity |
| SELL_PRESSURE *(v2)* | sells ≥ 65% of ≥ 100 transactions in 24h |
| TX_FRENZY *(v2)* | ≥ 3,000 transactions in a pool < 2h old |

Every flag carries a plain-English reason with the exact numbers that
triggered it.

## Report card methodology

- A snapshot entry matures at +24h and +72h. Evaluation re-prices the
  exact pool (batched: ≤ 30 pools per `pools/multi` request) and the
  exact coin (batched `/simple/price`), and records the price-to-price
  return plus SOL's return over the same window (SOL price is frozen
  into every snapshot).
- Cohorts: **flagged**, **clean**, **high-score (≥ 75)**. Published per
  cohort: n priced, n vanished, mean/median return, share that went
  down (= flag hit rate for the flagged cohort), and high-score excess
  vs SOL.
- If a whole pricing batch fails, its entries are *skipped and retried
  next cycle* — a network error is never recorded as a dead pool.
- Until the first samples mature, the report card says
  "accumulating" and states when they land. No number is ever
  estimated, interpolated, or back-filled.

## Replay backtest — included, with its biases on the label

Method: pools already alive 72–120h ago are re-scored by the production
engine from CoinGecko OHLCV history at three instants (−72h, −96h,
−120h), then graded on the following 24h/72h of real prices.

Latest run (2026-12-09, 36 pool-instant pairs across 12 pools):

| Cohort at replay | n (+24h) | mean +24h | went down | mean +72h |
|---|---|---|---|---|
| 🚩 Flagged | 9 | +50.7% | 22% | +251.1% |
| Clean | 27 | +1.4% | 48% | +10.9% |

SOL over the same windows: −1.4% (+24h), +0.5% (+72h).

**Read that table the way we do — as a warning about backtests, not a
victory lap.** The replay-flagged cohort is almost entirely
THIN_LIQUIDITY flags computed with *today's* reserve as a proxy, drawn
from a universe of pools *still trending today*: pools that were
flagged and then rugged to zero are missing by construction
(survivorship bias), and in a hot meme week the thin pools that
survived mostly ran. In other words, the replay systematically
*understates* the flags — which is precisely why TailScout's primary
evidence is the forward-looking live report card, and why the replay
ships with its limitations printed next to every number. Transaction
flags (SELL_PRESSURE, TX_FRENZY) also cannot fire on OHLCV data at
all. We publish the replay anyway: an agent that shows its unfavourable
evidence is the point of this project.

## Live status (verified, will keep moving)

- Continuous operation started **2026-12-09 10:26 UTC**; a scheduled
  cycle scans + archives + evaluates + refreshes the report card and
  dashboard every 30 minutes.
- As of 2026-12-09 10:31 UTC: 3 scan rounds, 192 snapshot entries;
  latest scan covered **64 candidates, 30 flagged**, and — in the
  current frothy market — nothing cleared the 75-point high-score bar.
  The engine would rather say "nothing is clean enough" than lower it.
- First live 24h evaluations mature **2026-12-10 ~10:26 UTC**; the
  dashboard's report-card section flips from "accumulating" to graded
  numbers as they land.

## Run it

```bash
export COINGECKO_API_KEY=...        # Analyst plan key; never committed

python3 main.py brief               # one scan -> briefs/brief-<ts>.md (+ snapshot)
python3 main.py brief --stdout      # print the brief instead
python3 main.py watch --watch 600 --interval 120   # alerts on material changes
python3 main.py scan                # full cycle: scan + snapshot + evaluate + report + dashboard
python3 main.py report              # evaluate matured snapshots + refresh report card
python3 main.py replay              # OHLCV replay backtest (labelled historical)
python3 main.py dashboard           # re-render docs/index.html from runtime data
python3 -m unittest discover -s tests   # 28 tests, no network, no key needed
```

Options: `--runtime DIR` or `$TAILSCOUT_RUNTIME` for the runtime dir.

## Layout

```
main.py                 CLI: brief / watch / scan / report / replay / dashboard
tailscout/
  client.py             CoinGecko Pro client (throttled, batched re-pricing)
  model.py              candidate model + payload normalization
  scoring.py            transparent scoring + 9 risk flags
  brief.py              Markdown brief renderer
  state.py              watch-mode state + material-change alerts
  archive.py            snapshot archive (the agent's frozen memory)
  reportcard.py         self-grading engine (24h/72h evaluations)
  replay.py             OHLCV replay backtest (biases disclosed)
  dashboard.py          single-file HTML dashboard renderer
tests/                  28 unit tests (scoring, flags, archive, report
                        honesty rules, replay candle math, dashboard)
docs/index.html         generated dashboard (GitHub Pages-ready)
briefs/sample-brief.md  a real brief from a live scan
```

## Data sources

CoinGecko Pro API (Analyst plan): onchain trending/new Solana pools,
Solana-ecosystem markets, SOL spot price, batched pool/coin re-pricing,
pool OHLCV history, SOL `market_chart` range (benchmark history).
Everything else is computed locally — no other data leaves the machine.

---

*Research aid — not financial advice. Scores are a transparent heuristic,
the report card is the record of how that heuristic actually performed.*
