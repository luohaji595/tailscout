# TailScout — an Autonomous Solana Long-Tail Research & Verification Agent

TailScout scans Solana's long tail, scores every candidate with a transparent 100-point model, verifies finalists **directly on-chain** (Solana JSON-RPC + Token-2022 TLV + Jupiter v1 exitability + RugCheck), executes a **7-tool agent research loop** with verifiable `[tc-XX]` call receipts, and **grades its own calls in public** 24h and 72h later against SOL.

- **Live Dashboard (GitHub Pages):** [luohaji595.github.io/tailscout](https://luohaji595.github.io/tailscout/) · **Interactive Demo Mode:** [?demo=1 Preview](https://luohaji595.github.io/tailscout/?demo=1)
- **Live Sample Brief:** [briefs/sample-brief.md](briefs/sample-brief.md)
- **Demo Video:** [Watch Demo Video (YouTube)](https://youtu.be/yum8MwXxpLs)

![TailScout Demo](docs/demo.gif)

---

## Screenshots (Real Live Captures)

| Live Dashboard & Verified Solana Pools | Live Mint Inspector, Blink Preview & Agent Trace |
|---|---|
| ![TailScout Dashboard](docs/screenshot-dashboard.png) | ![TailScout Inspector and Agent Trace](docs/screenshot-inspector.png) |

| Live Research Brief (`briefs/sample-brief.md`) | CLI (`inspect`, `blink --post`, `unittest`) |
|---|---|
| ![TailScout Brief](docs/screenshot-brief.png) | ![TailScout CLI](docs/screenshot-cli.png) |

---

## How CoinGecko API is used

TailScout supports **three live CoinGecko / GeckoTerminal modes** plus offline `--demo`:

1. **CoinGecko Analyst Pro** (`COINGECKO_API_KEY` → `https://pro-api.coingecko.com/api/v3`)
2. **CoinGecko Demo Key** (`COINGECKO_DEMO_API_KEY` → `https://api.coingecko.com/api/v3`)
3. **Keyless Public Mode (`--public`)** (`https://api.geckoterminal.com/api/v2`, zero API keys required)

| Endpoint | What TailScout does with it |
|---|---|
| `/onchain/networks/solana/trending_pools` | candidate universe: Solana DEX pools the market is rotating into |
| `/onchain/networks/solana/new_pools` | candidate universe: newly launched pools (highest rug density) |
| `/coins/markets` (`solana-ecosystem`) | listed-coin universe (Pro/Demo), cut down to the long tail (`rank > 100`, excluding tokenized stocks/ETFs, LSTs, stablecoins, and bridged majors) |
| `/simple/price` & `/simple/networks/solana/token_price/{wsol}` | SOL benchmark spot price, frozen into every snapshot |
| `/onchain/networks/solana/pools/multi/{addresses}` | batched re-pricing (`≤30`/request, chunked, NaN/Inf-guarded) for the report card |
| `/onchain/networks/solana/tokens/{address}/info` | token metadata, `gt_score`, authority fallback, `is_honeypot`, and holder distribution |
| `/onchain/networks/solana/tokens/{address}/pools` | pool discovery for single-token `inspect <mint>` and live web inspector |
| `/onchain/networks/solana/pools/{address}/ohlcv/hour` | 1h OHLCV candle history for agent inspection and replay backtests |
| `/coins/solana/market_chart/range` | SOL benchmark history for Pro/Demo replay windows |
| `/onchain/networks/solana/pools/megafilter` | probed gracefully when supported by plan |

**Scores and flags are TailScout's own model output — they are not CoinGecko fields, ratings, or endorsements.** Attribution: market data by [CoinGecko](https://www.coingecko.com), pool data via [GeckoTerminal](https://www.geckoterminal.com).

## How Solana is used

Every scan and `inspect` audit verifies Solana tokens directly on-chain and across DeFi execution venues:

- **Solana JSON-RPC** (`getAccountInfo`, `getTokenLargestAccounts`, `getSlot`, `getLatestBlockhash` against `https://api.mainnet-beta.solana.com` or `$SOLANA_RPC_URL`):
  - Parses SPL Token (`Tokenkeg...`) and **Token-2022 (`TokenzQd...`)** mint accounts byte-by-byte, verifying account owner, initialization byte (`data[45] == 1`), COption tags (`0`/`1`), raw supply, and decimals.
  - Decodes **Token-2022 TLV extensions** starting at byte `166` (`AccountType == 1` at byte `165`), flagging `PermanentDelegate`, `NonTransferable`, and `TransferHook`.
  - Queries `getTokenLargestAccounts` for top-10 holder concentration and records the exact verified **Solana slot** (`slot #...`) and `authority_source` (`solana_rpc` vs `coingecko_token_info`). Unavailable checks stay `None` (`unknown`) and never silently read as renounced.
- **Jupiter v1 Exitability (`lite-api.jup.ag/swap/v1/quote`)**: probes a live two-way `0.1 SOL -> token -> SOL` round-trip quote to catch unsellable honeypots (`NO_EXIT_ROUTE`) and severe slippage (`SEVERE_EXIT_SLIPPAGE` ≥ 25%).
- **RugCheck Summary (`api.rugcheck.xyz/v1/tokens/{mint}/report/summary`)**: surfaces LP lock percentages and flags unlocked liquidity (`LP_UNLOCKED`).
- **Solana Actions / Blinks v2 (`tailscout/blinks.py`, `tailscout/server.py`, `tailscout blink`)**: serves `/actions.json` + risk-gated GET metadata + POST unsigned Solana Legacy Transactions invoking **Memo v2** (`MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr`) to anchor audit receipts on-chain client-side without ever touching private keys.
- **Pure-Stdlib MCP Server (`tailscout/mcp_server.py`, `tailscout mcp`)**: JSON-RPC 2.0 stdio MCP server (`2024-11-05`) exposing `tailscout_scan_demo`, `tailscout_inspect_mint`, `tailscout_solana_checks`, and `tailscout_build_blink`.

---

## Why this is not just another scoring script

| | Typical scoring script | TailScout |
|---|---|---|
| Runs | once, manually | continuously (`scan` cron / `watch` loop / `serve` web + Blinks / `mcp` stdio) |
| Agent loop | hardcoded text or ungrounded LLM | 7-tool research loop (`get_pool_metrics`, `get_pool_ohlcv`, `get_solana_checks`, `get_token_info`, `get_holders`, `check_exit_liquidity`, `get_track_record_memory`) with verifiable `[tc-XX]` call receipts |
| Verification | off-chain metadata only | byte-level SPL / Token-2022 RPC + Jupiter exit quotes + RugCheck LP lock + Solana slot |
| Memory | none | every scan frozen to JSONL snapshots; 24h/72h Report Card calibration fed back into agent memory |
| Track record | unverifiable screenshots | live report card + disclosed survivorship-biased OHLCV replay |
| Failures | silent or mislabeled | failed batches retry; flagged vanished pools book at −100%; demo runs tagged `"demo": true` and blocked from mutating tracked files |

## Architecture

```
CoinGecko Pro / Demo / --public GeckoTerminal v2
  ├─ trending_pools & new_pools ──► long-tail filter ─► 100-pt score + market flags
  └─ sol_price / markets                                    │
                                                            ▼
Solana JSON-RPC + Jupiter v1 + RugCheck ────────► ON-CHAIN & EXIT VERIFICATION
  ├─ byte-level SPL & Token-2022 TLV (byte 166)      slot, authorities, top-10 holders,
  ├─ 0.1 SOL round-trip swap quote                   exitability, LP lock -> chain flags
  └─ RugCheck summary                                       │
                                                            ▼
AUTONOMOUS AGENT (7 local tools + tc-XX trace) ──► external > LLM (OpenAI/Gemini) > grounded template
  ├─ Markdown brief (briefs/sample-brief.md)
  ├─ Interactive Dashboard + Live Mint Inspector + Blink Preview (docs/index.html)
  ├─ Local HTTP + Solana Actions v2 Server (tailscout serve)
  ├─ JSON-RPC 2.0 Stdio MCP Server (tailscout mcp)
  └─ Snapshot Archive (JSONL) ─► 24h/72h Report Card ─► README AUTO:NUMBERS
```

## Scoring model & Risk flags

- **100-point transparent model** (`tailscout/scoring.py`): Momentum (`30`), Volume strength (`25`, decaying past `6×` churn), Liquidity depth (`25`), Pool age (`20`).
- **Safety cap (`49`) & High-score bar (`58`)**: any market, on-chain, exitability, or LP flag caps the score at **49** (strictly below `HIGH_SCORE = 58`). Both `Top opportunities` in briefs and the dashboard show **unflagged Solana DEX pools only** (verified pools prioritized first); listed market coins and flagged traps have separate sections.
- **Flags**: `THIN_LIQUIDITY`, `OVERHEATED`, `CRASH`, `HIGH_CHURN`, `BRAND_NEW`, `MOMENTUM_DIVERGENCE`, `HOURLY_CHURN`, `SELL_PRESSURE`, `TX_FRENZY`, `MINT_AUTHORITY_ACTIVE`, `FREEZE_AUTHORITY_ACTIVE`, `HOLDER_CONCENTRATION`, `PERMANENT_DELEGATE`, `NON_TRANSFERABLE`, `TRANSFER_HOOK`, `HONEYPOT_SUSPECT`, `NO_EXIT_ROUTE`, `SEVERE_EXIT_SLIPPAGE`, `LP_UNLOCKED`.

## Live Report Card & Replay

<!-- AUTO:NUMBERS -->
**Live record:** 119 snapshot entries archived since 2026-12-10T03:53:43.462800+00:00 · 85 matured evaluations graded so far.
**Matured 24h record:** 24h flag hit rate: 65% · high-score excess vs SOL: +410.1% pts (SOL -4.2%)

**Replay backtest (latest run):** 66 (pool, instant) pairs across 23 pools · SOL same windows: +24h -0.3% · +72h -2.0%

| Cohort at replay | n (+24h) | mean +24h | went down | mean +72h |
|---|---|---|---|---|
| 🚩 Flagged | 22 | -0.9% | 68% | +3.8% |
| Clean | 44 | +7.2% | 43% | +82.0% |
<!-- /AUTO:NUMBERS -->

![TailScout Live Graded 24h Report Card & Replay](docs/screenshot-reportcard.png)

## Run it

Pure Python ≥ 3.10 standard library — zero external package dependencies (`pip install -e .` optional via `pyproject.toml`, or run directly with `python` / `python3`):

```bash
# Keyless live data (GeckoTerminal v2 + Solana RPC + Jupiter + RugCheck)
python main.py brief --public --stdout
python main.py inspect NV2RYH954cTJ3ckFUpvfqaQXU4ARqqDH3562nFSpump --public --stdout
python main.py scan --public --replay

# Offline demo mode (recorded fixture, zero network)
python main.py brief --demo --stdout
python main.py inspect 2j5SaS7xy776qCBpyPQbZjyQSAtKiFgrwjfErthnW2ZM --demo --stdout

# Solana Blinks / Actions v2 & Local Web Server
python main.py blink NV2RYH954cTJ3ckFUpvfqaQXU4ARqqDH3562nFSpump --post --payer 11111111111111111111111111111111
python main.py serve --host 127.0.0.1 --port 8787

# MCP Server (JSON-RPC 2.0 stdio, protocol 2024-11-05)
python main.py mcp

# Watch, Report, Replay, Dashboard, and Tests
python main.py watch --public --watch 600 --interval 120
python main.py report --public
python main.py replay --public
python main.py dashboard
python -m unittest discover -s tests -v
```

Options: `--runtime DIR` or `$TAILSCOUT_RUNTIME` for the runtime archive; `--no-llm` for deterministic template output; `COINGECKO_API_KEY` / `COINGECKO_DEMO_API_KEY` for CoinGecko Pro/Demo; `LLM_BASE_URL`+`LLM_API_KEY`+`LLM_MODEL` or `OPENAI_API_KEY` or `GEMINI_API_KEY` for LLM tool-calling mode; `SOLANA_RPC_URL` to override mainnet RPC.

## Layout

```
main.py                    CLI: brief / watch / scan / report / replay / dashboard / inspect / blink / serve / mcp
pyproject.toml             Zero-dependency package metadata & `tailscout` console entrypoint
requirements.txt           Zero third-party dependencies (stdlib only)
tailscout/
  client.py                CoinGecko Pro / Demo & keyless GeckoTerminal public client
  model.py                 Candidate normalization, NaN/Inf guards, long-tail filters, UTC timestamp parser
  scoring.py               100-pt transparent scoring + market risk flags + cap-below-high-score
  solana.py                Solana JSON-RPC client, SPL & Token-2022 byte/TLV parser, slot & blockhash
  defi_checks.py           Live Jupiter v1 exitability quotes + RugCheck LP lock summary
  checks.py                Dual-source chain/DeFi verification orchestrator & circuit breaker
  blinks.py                Solana Actions v2 metadata & unsigned Memo v2 legacy transaction builder
  agent.py                 7-tool research loop, call_id trace, prompt sanitization, external/LLM/template tiers
  mcp_server.py            Pure-stdlib JSON-RPC 2.0 stdio MCP server (4 tools)
  server.py                ThreadingHTTPServer dashboard, /api/inspect, /actions.json & /api/actions/attest
  demo.py                  Offline demo client & recorded live fixture replay
  brief.py                 Markdown research brief renderer (Markdown-escaped, Solscan & GT links)
  state.py                 Watch-mode state & escaped material-change alerts
  archive.py               Frozen JSONL snapshot archive (demo-tagged vs live)
  reportcard.py            Self-grading 24h/72h cohort evaluator + SOL benchmark parity
  replay.py                OHLCV historical replay backtest (with survivorship-bias disclosure)
  dashboard.py             Self-contained HTML dashboard, Live Mint Inspector, Blink Preview & Agent Trace
  readme_sync.py           Atomic sync of README AUTO:NUMBERS block with reportcard data
tests/                     121 unit & integration tests (test_scoring, test_replay_dashboard, test_v2..test_v5)
docs/                      GitHub Pages dashboard (index.html), 5 real screenshots, demo.mp4 & demo.gif
briefs/sample-brief.md     Real live brief generated via `--public` scan
```

---

*Research aid — not financial advice. Scores are a transparent heuristic; the live report card is the public record of how that heuristic actually performed.*
