"""Report card — the agent grades its own past calls, in public.

For every snapshot entry that has aged past a horizon (24h / 72h), the
engine re-prices that exact pool/coin with batched CoinGecko calls and
records what actually happened to the price afterwards. Aggregated,
that answers the only questions that matter:

  - Did the pools we risk-flagged actually fall?      (flag hit rate)
  - Did unflagged pools do better than flagged ones? (flag separation)
  - Did our high scores (>= HIGH_SCORE) beat just holding SOL over the same
    window?                                            (excess vs benchmark)

Honesty rules, enforced in code:
  - A pool the API no longer returns is recorded as "vanished". For
    the FLAGGED cohort (v3 policy), a vanished pool counts as a flag
    HIT at -100%: a flagged pool disappearing IS the outcome the flag
    predicted, and excluding it (the v2 rule) systematically flattered
    the flags' averages while hiding the rugs. The vanished count is
    always disclosed separately alongside. For unflagged cohorts,
    vanished entries stay excluded from return averages (a clean pool
    vanishing is disclosed, not booked as a return either way).
  - If a whole pricing batch fails, its entries are skipped this round
    and retried next round — a network error must never masquerade as
    a dead pool.
  - Snapshots are deduplicated per (pool, UTC date, horizon) before
    evaluation AND before aggregation: the 30-minute scan cycle would
    otherwise count the same call ~48 times (pseudo-replication).
  - The SOL benchmark mean is computed over exactly the same matured,
    priced sample as the cohort excess figures — one sample, one
    yardstick (v2 mixed samples).
  - With no matured samples the report says so ("accumulating"), with
    the time the first samples land. No number is ever fabricated.
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .archive import load_snapshots
from .model import _parse_ts
from .scoring import HIGH_SCORE  # single source of truth (scoring.py)

HORIZONS = (24, 72)
POOL_BATCH = 30   # CoinGecko pools/multi limit per request
COIN_BATCH = 50   # conservative chunk for /simple/price


def evaluations_path(rt: Path) -> Path:
    return rt / "evaluations.jsonl"


def load_evaluations(rt: Path) -> list[dict]:
    path = evaluations_path(rt)
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def _chunks(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def run_due_evaluations(client, rt: Path, now: datetime | None = None) -> dict:
    """Evaluate every snapshot entry that crossed a horizon and has not
    been evaluated yet. Returns counts {evaluated, vanished, skipped}."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    snapshots = load_snapshots(rt)
    done = {(e["key"], e["snapshot_ts"], e["horizon_h"])
            for e in load_evaluations(rt)}

    # Dedupe per (pool, UTC date, horizon): only the EARLIEST snapshot
    # of a pool on a given day is evaluated per horizon — the 30-minute
    # cycle freezes the same call dozens of times, and grading every
    # copy would be pseudo-replication, not evidence.
    earliest: dict[tuple, dict] = {}
    for s in snapshots:
        ts = _parse_ts(s.get("ts", ""))
        key = s.get("key")
        if ts is None or not key:
            continue
        slot = (key, ts.astimezone(timezone.utc).date().isoformat())
        if slot not in earliest or ts < _parse_ts(earliest[slot]["ts"]):
            earliest[slot] = s

    due: list[tuple[dict, int]] = []
    for s in earliest.values():
        ts = _parse_ts(s.get("ts", ""))
        price_then = s.get("price_usd")
        if ts is None or not price_then:
            continue
        for h in HORIZONS:
            if now - ts >= timedelta(hours=h) and (s["key"], s["ts"], h) not in done:
                due.append((s, h))
    if not due:
        return {"evaluated": 0, "vanished": 0, "skipped": 0}

    pool_addrs = sorted({s["pool_address"] for s, _ in due if s.get("pool_address")})
    coin_ids = sorted({s["coin_id"] for s, _ in due
                       if not s.get("pool_address") and s.get("coin_id")})

    pool_prices: dict[str, float] = {}
    failed_pools: set[str] = set()
    for batch in _chunks(pool_addrs, POOL_BATCH):
        prices, err = client.pools_multi(batch)
        if err:
            failed_pools.update(batch)  # retry next round; NOT vanished
        else:
            pool_prices.update(prices)

    coin_prices: dict[str, float] = {}
    failed_coins: set[str] = set()
    for batch in _chunks(coin_ids, COIN_BATCH):
        prices, err = client.simple_prices(batch)
        if err:
            failed_coins.update(batch)
        else:
            coin_prices.update(prices)

    sol_now, sol_err = client.sol_price()
    sol_now_price = None if sol_err else sol_now.get("usd")

    evaluated = vanished = skipped = 0
    records = []
    for s, h in due:
        addr, cid = s.get("pool_address"), s.get("coin_id")
        if addr:
            if addr in failed_pools:
                skipped += 1
                continue
            price_now = pool_prices.get(addr)
        elif cid:
            if cid in failed_coins:
                skipped += 1
                continue
            price_now = coin_prices.get(cid)
        else:
            skipped += 1
            continue

        sol_then = s.get("sol_price_usd")
        sol_ret = None
        if sol_then and sol_now_price:
            sol_ret = (sol_now_price / sol_then - 1.0) * 100.0

        rec = {
            "key": s["key"],
            "name": s.get("name"),
            "snapshot_ts": s["ts"],
            "horizon_h": h,
            "evaluated_at": now.isoformat(),
            "score": s.get("score"),
            "flagged": bool(s.get("flags")),
            "flags": s.get("flags") or [],
            "price_then": s["price_usd"],
            "sol_return_pct": round(sol_ret, 2) if sol_ret is not None else None,
        }
        if price_now is None:
            rec.update({"status": "vanished", "price_now": None, "return_pct": None})
            vanished += 1
        else:
            rec.update({
                "status": "ok",
                "price_now": price_now,
                "return_pct": round((price_now / s["price_usd"] - 1.0) * 100.0, 2),
            })
            evaluated += 1
        records.append(rec)

    if records:
        rt.mkdir(parents=True, exist_ok=True)
        with evaluations_path(rt).open("a", encoding="utf-8") as fh:
            for rec in records:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"evaluated": evaluated, "vanished": vanished, "skipped": skipped}


# -- aggregation -----------------------------------------------------------

def _dedupe_evaluations(evaluations: list[dict]) -> list[dict]:
    """One evaluation per (pool, UTC snapshot date, horizon) — keep the
    earliest snapshot's record. Applied at aggregation too, so report
    numbers never depend on how often the scanner happened to run."""
    best: dict[tuple, dict] = {}
    for e in evaluations:
        ts = _parse_ts(e.get("snapshot_ts", ""))
        day = ts.astimezone(timezone.utc).date().isoformat() if ts else "?"
        slot = (e["key"], day, e["horizon_h"])
        if slot not in best or (ts and _parse_ts(best[slot]["snapshot_ts"]) \
                                and ts < _parse_ts(best[slot]["snapshot_ts"])):
            best[slot] = e
    return list(best.values())


def _cohort_stats(entries: list[dict], vanished_as_hit: bool = False) -> dict:
    """Cohort aggregates. With vanished_as_hit (the flagged-cohort
    policy), vanished entries enter the return sample at exactly
    -100% and count as 'down'; n_vanished is still disclosed on its
    own so the composition is never hidden."""
    ok = [e for e in entries if e["status"] == "ok" and e["return_pct"] is not None]
    vanished = [e for e in entries if e["status"] == "vanished"]
    rets = [e["return_pct"] for e in ok]
    if vanished_as_hit:
        rets += [-100.0] * len(vanished)
    return {
        "n_total": len(entries),
        "n_ok": len(ok),
        "n_vanished": len(vanished),
        "mean_return_pct": round(statistics.mean(rets), 2) if rets else None,
        "median_return_pct": round(statistics.median(rets), 2) if rets else None,
        "pct_down": round(100.0 * sum(1 for r in rets if r < 0) / len(rets), 1) if rets else None,
    }


def _excess_vs_sol(entries: list[dict]) -> float | None:
    pairs = [(e["return_pct"] - e["sol_return_pct"]) for e in entries
             if e["status"] == "ok" and e["return_pct"] is not None
             and e.get("sol_return_pct") is not None]
    return round(statistics.mean(pairs), 2) if pairs else None


def build_report_data(rt: Path, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    evaluations = _dedupe_evaluations(load_evaluations(rt))
    snapshots = load_snapshots(rt)
    first_ts = None
    for s in snapshots:
        ts = _parse_ts(s.get("ts", ""))
        if ts is not None and (first_ts is None or ts < first_ts):
            first_ts = ts

    horizons = {}
    for h in HORIZONS:
        evs = [e for e in evaluations if e["horizon_h"] == h]
        flagged = [e for e in evs if e["flagged"]]
        unflagged = [e for e in evs if not e["flagged"]]
        # High-score cohort = CLEAN calls at/above the calibrated bar.
        # (A flagged call is score-capped below the bar and belongs to
        # the flagged cohort, never to the highlight reel.)
        high = [e for e in evs if not e["flagged"]
                and (e.get("score") or 0) >= HIGH_SCORE]
        per_flag = {}
        for code in sorted({c for e in flagged for c in e["flags"]}):
            per_flag[code] = _cohort_stats(
                [e for e in flagged if code in e["flags"]],
                vanished_as_hit=True)
        # SOL benchmark over the SAME priced sample the excess figures
        # use (status ok + sol return present) — one yardstick.
        sol_sample = [e["sol_return_pct"] for e in evs
                      if e["status"] == "ok"
                      and e.get("sol_return_pct") is not None]
        high_sol_sample = [e["sol_return_pct"] for e in high
                           if e.get("status") == "ok"
                           and e.get("return_pct") is not None
                           and e.get("sol_return_pct") is not None]
        horizons[str(h)] = {
            "flagged": _cohort_stats(flagged, vanished_as_hit=True),
            "unflagged": _cohort_stats(unflagged),
            "high_score": {
                **_cohort_stats(high),
                "excess_vs_sol_pct": _excess_vs_sol(high),
                "sol_mean_return_pct": (
                    round(statistics.mean(high_sol_sample), 2)
                    if high_sol_sample else None
                ),
            },
            "per_flag": per_flag,
            "sol_mean_return_pct": (
                round(statistics.mean(sol_sample), 2) if sol_sample else None
            ),
        }
    replay = None
    replay_path = rt / "replay-backtest.json"
    if replay_path.exists():
        try:
            raw = json.loads(replay_path.read_text(encoding="utf-8"))
            replay = {
                "replay_instants_utc": raw.get("replay_instants_utc"),
                "pools_scored": raw.get("pools_scored"),
                "pairs_scored": raw.get("pairs_scored"),
                "pools_attempted": raw.get("pools_attempted"),
                "summary": raw.get("summary"),
                "sol_forward_pct": raw.get("sol_forward_pct"),
            }
        except (json.JSONDecodeError, OSError):
            replay = None
    return {
        "generated_at": now.isoformat(),
        "snapshots_total": len(snapshots),
        "first_snapshot_at": first_ts.isoformat() if first_ts else None,
        "evaluations_total": len(evaluations),
        "horizons": horizons,
        "replay": replay,
    }


def _fmt(value, suffix="%"):
    return "—" if value is None else f"{value:+.1f}{suffix}"


def _cohort_row(label: str, st: dict) -> str:
    return (f"| {label} | {st['n_ok']} | {st['n_vanished']} | "
            f"{_fmt(st['mean_return_pct'])} | {_fmt(st['median_return_pct'])} | "
            f"{'—' if st['pct_down'] is None else format(st['pct_down'], '.0f') + '%'} |")


def render_report(data: dict) -> str:
    lines = [
        "# TailScout Report Card",
        "",
        f"_Generated {data['generated_at']} · {data['snapshots_total']} snapshot "
        f"entries archived since {data['first_snapshot_at'] or '—'} · "
        f"{data['evaluations_total']} matured evaluations_",
        "",
        "Every scan freezes what the agent believed (price, score, risk flags). "
        "Once an entry is 24h / 72h old, the agent re-prices that exact pool and "
        "publishes what actually happened. Pools the API no longer returns are "
        "counted as **vanished**: in the flagged cohort a vanished pool counts "
        "as a flag hit at −100% (disappearing is the outcome the flag "
        "predicted) and is ALSO disclosed as its own count; in clean cohorts "
        "vanished pools are disclosed and excluded from averages. Snapshots "
        "are deduplicated per pool per UTC day — the 30-minute scan cycle "
        "never gets to vote twice.",
        "",
    ]
    for h in HORIZONS:
        hz = data["horizons"][str(h)]
        lines.append(f"## After {h}h")
        lines.append("")
        if hz["flagged"]["n_total"] == 0 and hz["unflagged"]["n_total"] == 0:
            first = data["first_snapshot_at"]
            lines.append(
                f"_Accumulating — no snapshot has matured past {h}h yet"
                + (f" (first samples land after {first})._" if first else "._"))
            lines.append("")
            continue
        lines += [
            "| Cohort | n (priced) | vanished | mean return | median return | went down |",
            "|---|---|---|---|---|---|",
            _cohort_row("🚩 Risk-flagged", hz["flagged"]),
            _cohort_row("Clean (no flags)", hz["unflagged"]),
            _cohort_row(f"⭐ High score (≥{HIGH_SCORE})", hz["high_score"]),
            "",
        ]
        hit = hz["flagged"]["pct_down"]
        high_sol = hz["high_score"].get("sol_mean_return_pct")
        if high_sol is None:
            high_sol = hz.get("sol_mean_return_pct")
        if hit is not None:
            lines.append(
                f"**Flag hit rate: {hit:.0f}%** of flagged pools were "
                f"down after {h}h (vanished pools count as hits at −100%). "
                f"High-score excess vs simply holding SOL: "
                f"**{_fmt(hz['high_score']['excess_vs_sol_pct'], '% pts')}** "
                f"(SOL itself averaged {_fmt(high_sol)} over "
                "the same windows).")
            lines.append("")
        elif hz["high_score"].get("excess_vs_sol_pct") is not None:
            lines.append(
                f"High-score excess vs simply holding SOL: "
                f"**{_fmt(hz['high_score']['excess_vs_sol_pct'], '% pts')}** "
                f"(SOL itself averaged {_fmt(high_sol)} over "
                "the same windows).")
            lines.append("")
        if hz["per_flag"]:
            lines.append("Per-flag detail:")
            lines.append("")
            lines += [
                "| Flag | n (priced) | vanished | mean return | went down |",
                "|---|---|---|---|---|",
            ]
            for code, st in hz["per_flag"].items():
                lines.append(
                    f"| {code} | {st['n_ok']} | {st['n_vanished']} | "
                    f"{_fmt(st['mean_return_pct'])} | "
                    f"{'—' if st['pct_down'] is None else format(st['pct_down'], '.0f') + '%'} |")
            lines.append("")
    replay = data.get("replay")
    if replay and replay.get("summary"):
        s = replay["summary"]
        lines += [
            "## Replay backtest (historical — not live track record)",
            "",
            f"_Production engine re-run at instants "
            f"{', '.join('-' + h + 'h' for h in (replay.get('replay_instants_utc') or {}))} "
            f"from CoinGecko OHLCV history · {replay.get('pairs_scored')} "
            f"(pool, instant) pairs across {replay['pools_scored']} pools of "
            f"{replay['pools_attempted']} attempted · SOL same windows: "
            f"+24h {_fmt((replay.get('sol_forward_pct') or {}).get('24'))} · "
            f"+72h {_fmt((replay.get('sol_forward_pct') or {}).get('72'))}_",
            "",
            "| Cohort at replay | n (+24h) | mean +24h | went down | mean +72h |",
            "|---|---|---|---|---|",
            f"| 🚩 Flagged | {s['flagged_24h']['n']} | {_fmt(s['flagged_24h']['mean_pct'])} | "
            f"{'—' if s['flagged_24h']['pct_down'] is None else format(s['flagged_24h']['pct_down'], '.0f') + '%'} | "
            f"{_fmt(s['flagged_72h']['mean_pct'])} |",
            f"| Clean | {s['clean_24h']['n']} | {_fmt(s['clean_24h']['mean_pct'])} | "
            f"{'—' if s['clean_24h']['pct_down'] is None else format(s['clean_24h']['pct_down'], '.0f') + '%'} | "
            f"{_fmt(s['clean_72h']['mean_pct'])} |",
            "",
            "Replay limitations: the replay universe is today's trending "
            "pools, so pools that rugged after being flagged are missing "
            "(survivorship bias — replay understates flag performance by "
            "construction); three cross-sections, not walk-forward; "
            "current reserve as liquidity proxy; transaction-based flags "
            "cannot fire on OHLCV. See replay-backtest.md / README.",
            "",
        ]
    lines += [
        "---",
        "Methodology: returns are price-to-price from the frozen snapshot price "
        "to a batched re-price at evaluation time; SOL benchmark uses the SOL "
        "price frozen in the same snapshot. Research aid — not financial advice.",
    ]
    return "\n".join(lines) + "\n"


def write_report(rt: Path, now: datetime | None = None) -> tuple[Path, Path]:
    """Build + write report-card.md and report-card.json into the runtime dir."""
    data = build_report_data(rt, now)
    rt.mkdir(parents=True, exist_ok=True)
    md_path = rt / "report-card.md"
    json_path = rt / "report-card.json"
    md_path.write_text(render_report(data), encoding="utf-8")
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return md_path, json_path
