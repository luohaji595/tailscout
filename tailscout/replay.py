"""Replay backtest — grade the CURRENT scoring engine against history.

Live snapshots only start accumulating today, so the 24h/72h report
card needs days to mature. The replay fills the gap honestly: it takes
pools that already existed 72h ago, rebuilds what the engine would have
seen at that moment from CoinGecko OHLCV history, scores them with the
exact production `score_candidate`, and compares the calls with what
prices actually did over the following 24h / 72h.

Disclosed approximations (also printed in the output — no hiding):
  - SURVIVORSHIP BIAS: the replay universe is today's trending pools.
    Pools flagged at the replay instant that later rugged to zero are
    absent by construction, so replay understates flag performance.
    The forward-looking live report card exists precisely because it
    has no such bias: snapshots are frozen before outcomes are known.
  - OHLCV candles can be sparse (hours with no trades have no candle).
    "Price at time t" = close of the newest candle at or before t, and
    a reading is rejected as stale if that candle is too old.
  - Historical liquidity is not available from the API, so the pool's
    CURRENT reserve (from the latest live scan) is used as the depth
    proxy, for both the liquidity points and liquidity-based flags.
  - Transaction counts are not in OHLCV, so the transaction-based
    flags (SELL_PRESSURE, TX_FRENZY) cannot fire in replay. All other
    flags use the production thresholds unchanged.
  - Three replay instants (now - 72h / 96h / 120h): historical
    cross-sections, not a full walk-forward simulation.

Results are written to the runtime dir as replay-backtest.json/.md and
are always labelled "replay backtest" wherever they are displayed —
they are NOT live track record.
"""

from __future__ import annotations

import json
import math
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .archive import load_snapshots
from .model import Candidate, _parse_ts
from .scoring import HIGH_SCORE, score_candidate

REPLAY_INSTANTS_H = (72, 96, 120)  # cross-sections: now - 72h / 96h / 120h
MIN_POOL_AGE_HOURS = 96        # pool must predate the youngest feature window
MAX_POOLS = 24                 # one OHLCV request per pool; stay polite
STALE_PRICE_HOURS = 6          # newest candle at/before t must be this fresh
STALE_WINDOW_HOURS = 12        # window-start reading may be a bit older
STALE_H1_START_HOURS = 2       # v3: the 1h-momentum window start may be at
                               # most 2h stale (v2 allowed 12h, so a sparse
                               # pool's "1h change" could span 13 hours and
                               # misfire MOMENTUM_DIVERGENCE)
WSOL_MINT = "So11111111111111111111111111111111111111112"  # wrapped SOL


# -- candle helpers (pure, unit-tested) ------------------------------------

def normalize_candles(raw: list) -> list[tuple]:
    """API rows [ts, o, h, l, c, v] (newest first) -> ascending tuples
    (ts_seconds, close, volume)."""
    out = []
    for row in raw or []:
        try:
            if isinstance(row[0], bool) or isinstance(row[4], bool) or isinstance(row[5], bool):
                continue
            ts_f, close, vol = float(row[0]), float(row[4]), float(row[5])
        except (TypeError, ValueError, OverflowError, IndexError):
            continue
        if not (math.isfinite(ts_f) and math.isfinite(close) and math.isfinite(vol)):
            continue
        out.append((int(ts_f), close, vol))
    return sorted(out)


def price_at(candles: list[tuple], t: datetime, max_stale_hours: float):
    """Close of the newest candle at or before `t`; None if that candle
    is older than max_stale_hours (or none exists)."""
    ts = t.timestamp()
    best = None
    for c_ts, close, _vol in candles:
        if c_ts <= ts:
            best = (c_ts, close)
        else:
            break
    if best is None:
        return None
    if ts - best[0] > max_stale_hours * 3600:
        return None
    return best[1]


def window_volume(candles: list[tuple], t: datetime, hours: float) -> float:
    """Summed candle volume in (t - hours, t]. Missing hours had no
    trades, so they correctly contribute zero."""
    end = t.timestamp()
    start = end - hours * 3600
    return sum(vol for c_ts, _c, vol in candles if start < c_ts <= end)


def pct_change(candles: list[tuple], t: datetime, hours: float,
               stale_end: float = STALE_PRICE_HOURS,
               stale_start: float = STALE_WINDOW_HOURS):
    p_now = price_at(candles, t, stale_end)
    p_prev = price_at(candles, t - timedelta(hours=hours), stale_start)
    if p_now is None or p_prev is None or p_prev == 0:
        return None
    return (p_now / p_prev - 1.0) * 100.0


def build_features(candles: list[tuple], t: datetime) -> dict | None:
    """Everything score_candidate needs at instant `t`, or None when the
    candle history cannot support an honest reading."""
    price = price_at(candles, t, STALE_PRICE_HOURS)
    ch24 = pct_change(candles, t, 24)
    if price is None or ch24 is None:
        return None
    return {
        "price_usd": price,
        "change_h1": pct_change(candles, t, 1, stale_start=STALE_H1_START_HOURS),
        "change_h6": pct_change(candles, t, 6),
        "change_h24": ch24,
        "volume_h1": window_volume(candles, t, 1),
        "volume_h24": window_volume(candles, t, 24),
        "fwd_24h": pct_change(candles, t + timedelta(hours=24), 24,
                              stale_end=STALE_WINDOW_HOURS),
        "fwd_72h": None,  # filled by caller (needs price at t and t+72h)
    }


def forward_return(candles: list[tuple], t: datetime, hours: float):
    p0 = price_at(candles, t, STALE_PRICE_HOURS)
    p1 = price_at(candles, t + timedelta(hours=hours), STALE_WINDOW_HOURS)
    if p0 is None or p1 is None or p0 == 0:
        return None
    return (p1 / p0 - 1.0) * 100.0


# -- runner -----------------------------------------------------------------

def select_pools(rt: Path) -> list[dict]:
    """Latest snapshot record per pool, old enough for the replay window,
    most active first."""
    latest: dict[str, dict] = {}
    for rec in load_snapshots(rt):
        addr = rec.get("pool_address")
        if addr:
            latest[addr] = rec
    pools = []
    for r in latest.values():
        age = r.get("age_hours")
        liq = r.get("liquidity_usd")
        if isinstance(age, (int, float)) and not isinstance(age, bool) \
                and math.isfinite(age) and age >= MIN_POOL_AGE_HOURS \
                and isinstance(liq, (int, float)) and not isinstance(liq, bool) \
                and math.isfinite(liq) and liq > 0:
            pools.append(r)
    pools.sort(key=lambda r: r.get("tx_h24") or 0, reverse=True)
    return pools[:MAX_POOLS]


def run_replay(client, rt: Path, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    hour_floor = now.replace(minute=0, second=0, microsecond=0)
    instants = {h: hour_floor - timedelta(hours=h) for h in REPLAY_INSTANTS_H}
    pools = select_pools(rt)

    # SOL benchmark: /coins/solana/ohlcv is not on the Pro plan (404) and
    # the wrapped-SOL token OHLCV only holds ~11h, so use market_chart
    # range prices (hourly points, 9 days back) — returns only.
    # Public keyless GeckoTerminal mode has no /coins/*/market_chart/range.
    sol_candles: list[tuple] = []
    sol_err = None
    if getattr(client, "mode", "pro") != "public":
        try:
            mc = client.get("/coins/solana/market_chart/range", {
                "vs_currency": "usd",
                "from": int(now.timestamp()) - 9 * 86400,
                "to": int(now.timestamp()),
            })
            parsed_sol = []
            for row in (mc or {}).get("prices") or []:
                try:
                    if isinstance(row[0], bool) or isinstance(row[1], bool):
                        continue
                    ts_ms_f = float(row[0])
                    price = float(row[1])
                except (TypeError, ValueError, OverflowError, IndexError):
                    continue
                if math.isfinite(ts_ms_f) and math.isfinite(price):
                    parsed_sol.append((int(ts_ms_f) // 1000, price, 0.0))
            sol_candles = sorted(parsed_sol)
        except Exception as e:  # benchmark is optional; never fake it
            sol_err = str(e)
    sol_fwd = {}
    if sol_candles:
        # benchmark per instant, then averaged across instants
        for h in (24, 72):
            vals = [forward_return(sol_candles, t, h) for t in instants.values()]
            vals = [v for v in vals if v is not None]
            if vals:
                sol_fwd[str(h)] = round(statistics.mean(vals), 2)

    entries, skipped = [], []
    for rec in pools:
        addr = rec["pool_address"]
        name = rec.get("name") or addr
        snap_ts = _parse_ts(rec.get("ts"))
        age_raw = rec.get("age_hours")
        try:
            age_hours = float(age_raw) if age_raw is not None and not isinstance(age_raw, bool) else None
        except (TypeError, ValueError):
            age_hours = None
        if snap_ts is None or age_hours is None or not math.isfinite(age_hours):
            skipped.append({"name": name, "reason": "missing or invalid snapshot timestamp/age"})
            continue
        try:
            if hasattr(client, "pool_ohlcv"):
                raw_rows, ohlcv_err = client.pool_ohlcv(addr, limit=1000)
                if ohlcv_err and not raw_rows:
                    skipped.append({"name": name, "reason": f"OHLCV fetch failed: {ohlcv_err}"})
                    continue
            else:
                data = client.get(f"/onchain/networks/solana/pools/{addr}/ohlcv/hour",
                                  {"aggregate": 1, "limit": 1000})
                raw_rows = ((data or {}).get("data") or {}).get("attributes", {}).get("ohlcv_list")
        except Exception as e:
            skipped.append({"name": name, "reason": f"OHLCV fetch failed: {e}"})
            continue
        candles = normalize_candles(raw_rows)
        created_at = snap_ts - timedelta(hours=age_hours)
        scored_any = False
        for age_h, t_replay in instants.items():
            if created_at > t_replay - timedelta(hours=24):
                continue  # pool did not exist for the full feature window
            feats = build_features(candles, t_replay)
            if feats is None:
                continue
            scored_any = True
            c = Candidate(
                name=name, source="trending_pool", address=addr,
                price_usd=feats["price_usd"], change_h1=feats["change_h1"],
                change_h6=feats["change_h6"], change_h24=feats["change_h24"],
                volume_h1=feats["volume_h1"], volume_h24=feats["volume_h24"],
                liquidity_usd=rec["liquidity_usd"],  # current reserve proxy (disclosed)
                created_at=created_at,
            )
            score_candidate(c)
            fwd72 = forward_return(candles, t_replay, 72)
            entries.append({
                "name": name,
                "pool_address": addr,
                "replay_age_h": age_h,
                "replay_instant_utc": t_replay.isoformat(),
                "score_at_replay": c.score,
                "flags_at_replay": [code for code, _ in c.flags],
                "price_at_replay": feats["price_usd"],
                "fwd_24h_pct": (round(feats["fwd_24h"], 2)
                                if feats["fwd_24h"] is not None else None),
                "fwd_72h_pct": round(fwd72, 2) if fwd72 is not None else None,
            })
        if not scored_any:
            skipped.append({"name": name,
                            "reason": "insufficient/stale candle history at all replay instants"})

    result = {
        "kind": "replay_backtest",
        "generated_at": now.isoformat(),
        "replay_instants_utc": {str(h): t.isoformat() for h, t in instants.items()},
        "pools_attempted": len(pools),
        "pools_scored": len({e["pool_address"] for e in entries}),
        "pairs_scored": len(entries),
        "pools_skipped": skipped,
        "sol_forward_pct": sol_fwd,
        "sol_error": sol_err,
        "entries": entries,
        "summary": summarize(entries),
        "limitations": [
            "SURVIVORSHIP BIAS (the big one): the replay universe is pools that are trending TODAY. Pools that were flagged at the replay instant and then rugged to zero are not trending today, so they are systematically missing — replay therefore UNDERSTATES flag performance, by construction. This is exactly why the live report card (snapshots frozen in advance, graded later) is the primary evidence and replay is only a supplement.",
            "Three replay instants (now - 72h / 96h / 120h); cross-sections, not a walk-forward simulation. Summary aggregates (pool, instant) pairs.",
            "Liquidity points/flags use the pool's CURRENT reserve as proxy — historical reserve is not exposed by the API, so the replay flagged cohort is dominated by THIN_LIQUIDITY and is NOT the cohort the live engine would have flagged.",
            "Transaction-based flags (SELL_PRESSURE, TX_FRENZY) cannot fire: OHLCV has no transaction counts.",
            "Sparse candles: hours without trades have no candle; stale readings are rejected, not interpolated.",
        ],
    }
    rt.mkdir(parents=True, exist_ok=True)
    (rt / "replay-backtest.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    (rt / "replay-backtest.md").write_text(render_replay_md(result), encoding="utf-8")
    return result


def _cohort(entries: list[dict], key: str) -> dict:
    vals = [e[key] for e in entries if e.get(key) is not None]
    return {
        "n": len(vals),
        "mean_pct": round(statistics.mean(vals), 2) if vals else None,
        "median_pct": round(statistics.median(vals), 2) if vals else None,
        "pct_down": (round(100.0 * sum(1 for v in vals if v < 0) / len(vals), 1)
                     if vals else None),
    }


def summarize(entries: list[dict]) -> dict:
    flagged = [e for e in entries if e["flags_at_replay"]]
    clean = [e for e in entries if not e["flags_at_replay"]]
    high = [e for e in entries if not e["flags_at_replay"]
            and e["score_at_replay"] >= HIGH_SCORE]
    return {
        "flagged_24h": _cohort(flagged, "fwd_24h_pct"),
        "clean_24h": _cohort(clean, "fwd_24h_pct"),
        "flagged_72h": _cohort(flagged, "fwd_72h_pct"),
        "clean_72h": _cohort(clean, "fwd_72h_pct"),
        "high_score_24h": _cohort(high, "fwd_24h_pct"),
        "high_score_72h": _cohort(high, "fwd_72h_pct"),
    }


def render_replay_md(r: dict) -> str:
    s = r["summary"]
    instants = ", ".join(f"-{h}h" for h in r["replay_instants_utc"])
    lines = [
        "# Replay Backtest (historical — not live track record)",
        "",
        f"_Replay instants: {instants} · generated {r['generated_at']} · "
        f"{r['pairs_scored']} (pool, instant) pairs scored across "
        f"{r['pools_scored']} distinct pools of {r['pools_attempted']} attempted_",
        "",
        "The production scoring engine, run on what CoinGecko OHLCV history says "
        "the market looked like at each replay instant, graded against what "
        "prices did next.",
        "",
        "| Cohort | n (+24h) | mean +24h | went down +24h | mean +72h |",
        "|---|---|---|---|---|",
        f"| 🚩 Flagged at replay | {s['flagged_24h']['n']} | "
        f"{s['flagged_24h']['mean_pct'] if s['flagged_24h']['mean_pct'] is not None else '—'}% | "
        f"{s['flagged_24h']['pct_down'] if s['flagged_24h']['pct_down'] is not None else '—'}% | "
        f"{s['flagged_72h']['mean_pct'] if s['flagged_72h']['mean_pct'] is not None else '—'}% |",
        f"| Clean at replay | {s['clean_24h']['n']} | "
        f"{s['clean_24h']['mean_pct'] if s['clean_24h']['mean_pct'] is not None else '—'}% | "
        f"{s['clean_24h']['pct_down'] if s['clean_24h']['pct_down'] is not None else '—'}% | "
        f"{s['clean_72h']['mean_pct'] if s['clean_72h']['mean_pct'] is not None else '—'}% |",
        "",
        f"SOL benchmark over the same windows: +24h "
        f"{r['sol_forward_pct'].get('24', '—')}% · +72h {r['sol_forward_pct'].get('72', '—')}%",
        "",
        "## Limitations (read before quoting any number above)",
        "",
    ]
    lines += [f"- {lim}" for lim in r["limitations"]]
    if r["pools_skipped"]:
        lines += ["", f"Skipped pools ({len(r['pools_skipped'])}): "
                  + ", ".join(p["name"] for p in r["pools_skipped"])]
    lines.append("")
    return "\n".join(lines)
