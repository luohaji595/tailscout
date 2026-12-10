# TailScout — a Solana long-tail research agent that grades its own calls

TailScout scans Solana's long tail, scores every candidate with a fully
transparent model, verifies the finalists **on-chain**, flags the traps —
and then does the part most "AI research tools" never do: **it freezes
every call it makes into a snapshot archive, re-prices those exact pools
24h and 72h later, and publishes a report card grading itself.** No
cherry-picking is possible: the calls are written down before the
outcomes exist.

**Live dashboard:** `docs/index.html` in this repo (GitHub Pages-ready),
regenerated on every scan cycle from real runtime data.
**No key? No problem:** `python3 main.py brief --demo` replays the full
pipeline — scan, scoring, on-chain checks, brief — on data recorded
from the live API, offline, with no CoinGecko key at all.

Built for the **Long Tail Hackathon** (CoinGecko × Superteam, AI Agents
track). Pure Python 3 standard library — zero dependencies.

**Screenshots:** [dashboard & brief renders](docs/screenshots.html) — real output from the live run, 2026-12-09.

---

## How CoinGecko API is used

All market and on-chain-indexed data comes from the CoinGecko API
(Analyst plan), via the Pro base URL:

| Endpoint | What TailScout does with it |
|---|---|
| `/onchain/networks/solana/trending_pools` | candidate universe: pools the market is rotating into |
| `/onchain/networks/solana/new_pools` | candidate universe: pools in their first hours (highest rug density) |
| `/coins/markets` (category `solana-ecosystem`) | listed-coin universe — fetched wide (250) and cut down to the true long tail by published rules (rank > 100, stable/blue-chip screens) |
| `/simple/price` | SOL benchmark spot price, frozen into every snapshot |
| `/onchain/networks/solana/pools/multi/{addresses}` | batched re-pricing (≤30/request, chunked) for the report card |
| `/onchain/networks/solana/tokens/{address}/info` | second source for chain checks: mint/freeze authority, holder distribution, GT score, honeypot marker |
| `/onchain/networks/solana/tokens/{address}/top_holders` | holder-concentration corroboration |
| `/onchain/networks/solana/pools/{address}/ohlcv/hour` | replay backtest: rebuild past market states candle by candle |
| `/coins/solana/market_chart/range` | SOL benchmark history for replay windows |
| `/onchain/networks/solana/pools/megafilter` | **probed 2026-12-09: returns 404 on the Analyst plan** — the client keeps the call wired and the engine proceeds without it; nothing is silently assumed |

The scoring model is built directly on CoinGecko fields
(`price_change_percentage` windows, `volume_usd` windows,
`reserve_in_usd`, `pool_created_at`, transaction counts). **Scores and
flags are TailScout's own model output — they are not CoinGecko fields
or ratings.** Attribution: market data by [CoinGecko](https://www.coingecko.com),
pool data via [GeckoTerminal](https://www.geckoterminal.com).

## How Solana is used

TailScout analyzes Solana on-chain DEX data (Raydium/Orca and other
Solana DEXs, via CoinGecko's on-chain endpoints) and verifies finalists
directly against the chain:

- **Solana JSON-RPC** (`getAccountInfo`, `getTokenLargestAccounts`,
  public mainnet endpoint or `$SOLANA_RPC_URL`): the SPL Token mint
  account is parsed byte-by-byte — mint authority and freeze authority
  COption tags, raw supply, decimals — and Token-2022 mints get their
  TLV extension list decoded (PermanentDelegate, NonTransferable, …).
  The 10 largest token accounts are summed against supply for a
  holder-concentration share.
- **CoinGecko token info** serves as an independent second source for
  the same facts (authority addresses, holder distribution, GT score).
  Whichever source answered is recorded on every candidate
  (`authority_source`) — a check is never silently "passed" because a
  source was down.
- Pool creation time, reserves, transaction-driven volume and price
  action across Solana DEX pools are the scoring engine's core inputs,
  and every brief/dashboard entry links its exact pool and mint
  addresses (GeckoTerminal) for one-click verification.

Deployment note, stated plainly: JSON-RPC needs outbound POST; the
sandbox this agent currently runs in blocks it, so live cycles here
are served by the CoinGecko source while the RPC path activates
automatically wherever POST is reachable. Both paths are unit-tested
against fixtures; neither is simulated in production output.

---

## Why this is not just another scoring script

| | Typical scoring script | TailScout |
|---|---|---|
| Runs | once, when you remember | continuously (30-min cycle) |
| Judgement | a formula | deterministic engine → on-chain verification → analyst layer (LLM tool-calling when configured, injectable external notes, or a clearly-labelled deterministic template) |
| Memory | none — yesterday's calls evaporate | every scan frozen to a JSONL snapshot archive |
| Track record | claimed, screenshotted, unverifiable | computed: snapshots re-priced at 24h/72h, graded in public |
| Backtest bias | backtests on today's trending list (survivorship-biased) | live report card is forward-looking — no survivorship possible; the OHLCV replay is included *with its biases labelled* |
| Failures | silent | a flagged pool that vanishes is booked as a hit at −100% **and** disclosed; a failed pricing batch is retried, never misread as a dead pool |
| Benchmark | none | every cohort is compared with simply holding SOL over the same window, on the same sample |

## Architecture

```
CoinGecko Pro API
  ├─ /onchain/networks/solana/trending_pools     ┐
  ├─ /onchain/networks/solana/new_pools          ├─► long-tail filter ─► score + market flags
  ├─ /coins/markets (solana-ecosystem, wide)     ┘        │
  ├─ /simple/price (SOL benchmark)                        ▼
  │                                              ON-CHAIN CHECKS (top candidates)
  │                                              Solana RPC: mint bytes, largest accounts
  │                                              CoinGecko: token info, top holders
  │                                                       │  chain flags merged, cap re-applied
  │                                                       ▼
  │                                              ANALYST LAYER (3 tiers, one note format)
  │                                              external analyst_notes.json › LLM tool-calling › template
  │                                                       │
  │        ┌──────────────────────────────────────────────┤
  │        ▼                    ▼                          ▼
  │   Markdown brief      SNAPSHOT ARCHIVE (JSONL)     DASHBOARD
  │                              │ 24h / 72h later
  │                              ▼
  │                     batched re-pricing ─► REPORT CARD
  └─ OHLCV history ─► REPLAY BACKTEST (biases labelled)
```

Run data (snapshots, evaluations, report cards) lives **outside** the
repo in `~/workspace/longtail-scout-runtime/` — the repo holds code and
the rendered dashboard; the evidence accumulates on the machine that
runs the agent.

## Scoring model (100 points, every point explainable)

| Component | Max | Basis |
|---|---|---|
| Momentum | 30 | h24 move (hard-capped) + h1 move (hard-capped) — a +1,600% spike cannot max this alone |
| Volume strength | 25 | 24h volume relative to the pool's own liquidity (or turnover vs market cap for listed coins); **decays past 6× turnover** — wash-grade churn is penalized, not maxed; zero liquidity = zero volume points |
| Liquidity / depth | 25 | log scale on pool reserve (or market cap, stricter scale) |
| Pool age | 20 | survival sweet spot: brand-new is riskiest, a few days old is best |

**Safety rule:** any risk flag caps the total score at **49** — strictly
below the high-score bar, so a flagged trap can never outrank the best
clean candidates — and the
"capped" label is only printed when the cap actually bit (raw > 49).
**High-score bar: 58**, recalibrated from measured live data — across
the first 384 archived snapshots, unflagged candidates (n=206) scored
at most 60 and the top ~5% scored ≥ 58. The original bar of 75 was
unreachable by construction; we publish the calibration instead of
quietly keeping a decorative threshold.
**Leaderboards:** "Top opportunities" (brief + dashboard) list
**unflagged candidates only**; flagged pools live on the risk board.

## Risk flags (thresholds published in `tailscout/scoring.py` / `checks.py`)

Market-data flags:

| Flag | Trigger |
|---|---|
| THIN_LIQUIDITY | reserve < $100K |
| OVERHEATED | +500% in 24h |
| CRASH | −50% in 24h |
| HIGH_CHURN | 24h volume > 10× liquidity |
| BRAND_NEW | pool < 24h old |
| MOMENTUM_DIVERGENCE | h1 ≥ +25% on a flat day (≤ ±5% h24), or h1 ≤ −20% while h24 ≥ +20% (rollover) |
| HOURLY_CHURN | last hour's volume > the pool's *entire* liquidity |
| SELL_PRESSURE | sells ≥ 65% of ≥ 100 transactions in 24h |
| TX_FRENZY | ≥ 3,000 transactions in a pool < 2h old |

On-chain flags (v3 — from Solana RPC mint parsing and/or CoinGecko token info):

| Flag | Trigger |
|---|---|
| MINT_AUTHORITY_ACTIVE | mint authority still set on-chain — creator can print supply |
| FREEZE_AUTHORITY_ACTIVE | freeze authority still set — creator can freeze wallets |
| HOLDER_CONCENTRATION | 10 largest wallets hold ≥ 50% of supply |
| PERMANENT_DELEGATE | Token-2022 extension: a delegate can move/burn any holder's tokens |
| NON_TRANSFERABLE | Token-2022 extension: tokens cannot change wallets — no normal exit |
| HONEYPOT_SUSPECT | CoinGecko token info marks the token as a suspected honeypot |

Every flag carries a plain-English reason with the exact numbers that
triggered it. Unavailable checks produce **no** flag and **no**
all-clear — the brief says "unavailable" and moves on.

## Analyst layer

Deterministic engines don't write verdicts; analysts do. TailScout's
analyst layer has three tiers producing one note format (each note
carries its data citations):

1. **External notes** — if `analyst_notes.json` exists in the runtime
   dir, those verdicts are used verbatim. Analysis is an injectable
   input: any analyst process (human or a scheduled LLM research run)
   can publish into the pipeline.
2. **LLM tool-calling** — with `LLM_BASE_URL` / `LLM_API_KEY` /
   `LLM_MODEL` set (any OpenAI-compatible endpoint), a model reviews
   the shortlist through local tools (`get_pool_metrics`,
   `get_token_info`, `get_holders`, `get_solana_checks`) and must cite
   a source for every claim. Any failure degrades to tier 3.
3. **Deterministic template** — no LLM configured (or `--no-llm`):
   notes are generated from the engine's own published numbers and
   are **labelled as template output** wherever they appear.

## Report card methodology

- A snapshot entry matures at +24h and +72h. Evaluation re-prices the
  exact pool (batched: ≤ 30 pools per `pools/multi` request, chunked)
  and the exact coin (batched `/simple/price`), and records the
  price-to-price return plus SOL's return over the same window (SOL
  price is frozen into every snapshot).
- **Deduplication:** one call per pool per UTC day per horizon — the
  30-minute scan cycle freezes the same call dozens of times, and
  grading every copy would be pseudo-replication, not evidence.
- Cohorts: **flagged**, **clean**, **high-score (clean, ≥ 58)**.
  Published per cohort: n priced, n vanished, mean/median return,
  share that went down (= flag hit rate for the flagged cohort), and
  high-score excess vs SOL — with the SOL mean computed over exactly
  the same priced sample.
- **Vanished pools:** in the flagged cohort a vanished pool counts as
  a hit at −100% (disappearing is the outcome the flag predicted) and
  is *also* disclosed as its own count; in clean cohorts vanished
  pools are disclosed and excluded from averages. If a whole pricing
  batch fails, its entries are *skipped and retried next cycle* — a
  network error is never recorded as a dead pool.
- Until the first samples mature, the report card says
  "accumulating" and states when they land. No number is ever
  estimated, interpolated, or back-filled.

## Replay backtest — included, with its biases on the label

Method: pools already alive 72–120h ago are re-scored by the production
engine from CoinGecko OHLCV history at three instants (−72h, −96h,
−120h), then graded on the following 24h/72h of real prices. The 1h
momentum reading rejects window starts more than 2h stale (sparse
candles must not stretch a "1h change" across 13 hours).

<!-- AUTO:NUMBERS -->
**Live record:** 8098 snapshot entries archived since 2026-12-09T10:26:01.382485+00:00 · 0 matured evaluations graded so far.

**Replay backtest (latest run):** 36 (pool, instant) pairs across 12 pools · SOL same windows: +24h -1.4% · +72h +0.5%

| Cohort at replay | n (+24h) | mean +24h | went down | mean +72h |
|---|---|---|---|---|
| 🚩 Flagged | 9 | +50.7% | 22% | +251.2% |
| Clean | 27 | +1.4% | 48% | +11.0% |
<!-- /AUTO:NUMBERS -->

**Read replay numbers the way we do — as a warning about backtests,
not a victory lap.** The replay universe is pools *still trending
today*: pools that were flagged and then rugged to zero are missing
by construction (survivorship bias), and the replay's liquidity input
is today's reserve as a proxy, so its flagged cohort is dominated by
THIN_LIQUIDITY and is *not* the cohort the live engine flags.
Transaction flags (SELL_PRESSURE, TX_FRENZY) cannot fire on OHLCV at
all. We publish the replay anyway: an agent that shows its
unfavourable evidence is the point of this project. The forward-looking
live report card above is the primary evidence; the numbers in the
marked block are regenerated from the same data the dashboard renders
on every cycle — they cannot drift apart.

## Run it

```bash
# key via environment or a repo-root .env file (auto-loaded, never committed)
export COINGECKO_API_KEY=...        # Analyst plan key

python3 main.py brief               # one scan -> briefs/brief-<ts>.md (+ snapshot)
python3 main.py brief --stdout      # print the brief instead
python3 main.py brief --demo        # OFFLINE: full pipeline on recorded data, no key needed
python3 main.py watch --watch 600 --interval 120   # alerts on material changes
python3 main.py scan                # full cycle: scan + snapshot + evaluate + report + dashboard
python3 main.py report              # evaluate matured snapshots + refresh report card
python3 main.py replay              # OHLCV replay backtest (labelled historical)
python3 main.py dashboard           # re-render docs/index.html from runtime data
python3 -m unittest discover -s tests   # full suite, no network, no key needed
```

Options: `--runtime DIR` or `$TAILSCOUT_RUNTIME` for the runtime dir;
`--no-llm` forces the deterministic analyst template; `LLM_BASE_URL` /
`LLM_API_KEY` / `LLM_MODEL` enable the LLM analyst tier;
`SOLANA_RPC_URL` overrides the public Solana RPC endpoint.
A scan whose **every** data source fails exits non-zero and leaves all
published artifacts untouched.

## Layout

```
main.py                 CLI: brief / watch / scan / report / replay / dashboard
tailscout/
  client.py             CoinGecko Pro client (.env loading, encoded params,
                        Retry-After-aware retries, chunked re-pricing)
  model.py              candidate model + normalization (NaN-proof numerics,
                        string-count coercion, long-tail universe filters)
  scoring.py            transparent scoring + market risk flags
  solana.py             Solana JSON-RPC mint parsing (authorities, supply,
                        Token-2022 TLV extensions, largest accounts)
  checks.py             on-chain verification orchestration (dual source,
                        circuit breaker, chain flags)
  agent.py              analyst layer: tool registry, LLM tool-calling loop,
                        external-notes injection, deterministic template
  demo.py               offline demo client + recorded fixture replay
  brief.py              Markdown brief renderer (unflagged-only leaderboard)
  state.py              watch-mode state + material-change alerts
  archive.py            snapshot archive (the agent's frozen memory)
  reportcard.py         self-grading engine (24h/72h evaluations)
  replay.py             OHLCV replay backtest (biases disclosed)
  dashboard.py          single-file HTML dashboard renderer (atomic writes)
  readme_sync.py        regenerates this file's marked numbers block from
                        the same data source as the dashboard
  demo_fixture.json     API payloads recorded 2026-12-09 (powers --demo)
tests/                  unit tests: scoring, flags, archive, report honesty
                        rules, replay candle math, dashboard, NaN regression,
                        client hardening, chain parsing, analyst layer, demo
docs/index.html         generated dashboard (GitHub Pages-ready)
docs/screenshots.html   real renders of the dashboard and a brief
briefs/sample-brief.md  a real brief from a live scan
```

---

*Research aid — not financial advice. Scores are a transparent heuristic,
the report card is the record of how that heuristic actually performed.*
