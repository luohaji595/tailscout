"""Snapshot archive — the agent's memory of everything it has ever said.

Every scan appends one JSON object per candidate to a dated JSONL file
in the runtime directory (OUTSIDE the git repo — run data is not source).
Each line freezes what the agent believed at that moment: price, score,
the four component points, risk-flag codes, liquidity, volume, pool age,
and the SOL price (the benchmark the report card later grades against).

This archive is what turns TailScout from a report generator into an
agent that can be graded: the report card re-prices these exact entries
24h / 72h later and publishes how the calls actually aged.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_RUNTIME_DIR = Path.home() / "workspace" / "longtail-scout-runtime"


def runtime_dir(explicit: str | None = None) -> Path:
    """Runtime dir resolution: --runtime flag > $TAILSCOUT_RUNTIME > default."""
    if explicit:
        return Path(explicit).expanduser()
    env = os.environ.get("TAILSCOUT_RUNTIME")
    if env:
        return Path(env).expanduser()
    return DEFAULT_RUNTIME_DIR


def snapshot_path(rt: Path, when: datetime) -> Path:
    return rt / f"snapshots-{when.strftime('%Y%m%d')}.jsonl"


def candidate_record(c, scan_id: str, ts: datetime, sol_price: float | None) -> dict:
    """One frozen, JSON-serializable snapshot line for candidate `c`."""
    return {
        "ts": ts.isoformat(),
        "scan_id": scan_id,
        "key": c.key,
        "name": c.name,
        "source": c.source,
        "pool_address": c.address,
        "token_address": c.token_address,
        "coin_id": c.coin_id,
        "price_usd": c.price_usd,
        "sol_price_usd": sol_price,
        "score": c.score,
        "breakdown": dict(c.breakdown),
        "flags": [code for code, _ in c.flags],
        "change_h1": c.change_h1,
        "change_h6": c.change_h6,
        "change_h24": c.change_h24,
        "volume_h1": c.volume_h1,
        "volume_h24": c.volume_h24,
        "liquidity_usd": c.liquidity_usd,
        "market_cap_usd": c.market_cap_usd,
        "age_hours": round(c.age_hours, 2) if c.age_hours is not None else None,
        "vol_liq_ratio": round(c.vol_liq_ratio, 3) if c.vol_liq_ratio is not None else None,
        "buys_h24": c.buys_h24,
        "sells_h24": c.sells_h24,
        "tx_h24": c.tx_h24,
        # v3: on-chain verification frozen with the call, so the report
        # card can grade chain flags exactly like market flags. Only
        # JSON-safe summary fields are stored.
        "checks": {
            k: c.checks.get(k) for k in (
                "mint_authority_active", "freeze_authority_active",
                "top10_share", "cg_top10_share", "gt_score",
                "token2022", "extensions", "flag_codes",
                "authority_source", "is_honeypot", "dev_holding_pct",
                "holders_count")
        } if c.checks else None,
    }


def append_snapshot(rt: Path, ranked: list, sol: dict | None,
                    now: datetime | None = None) -> Path:
    """Append one scan's candidates to today's JSONL file. Returns the path."""
    now = now or datetime.now(timezone.utc)
    rt.mkdir(parents=True, exist_ok=True)
    path = snapshot_path(rt, now)
    scan_id = now.strftime("%Y%m%dT%H%M%SZ")
    sol_price = (sol or {}).get("usd")
    with path.open("a", encoding="utf-8") as fh:
        for c in ranked:
            fh.write(json.dumps(candidate_record(c, scan_id, now, sol_price),
                                ensure_ascii=False) + "\n")
    return path


def load_snapshots(rt: Path) -> list[dict]:
    """All snapshot records across all dated files, oldest first."""
    out: list[dict] = []
    if not rt.exists():
        return out
    for path in sorted(rt.glob("snapshots-*.jsonl")):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # a torn final line must not kill the report
    return out
