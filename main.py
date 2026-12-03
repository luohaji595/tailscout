#!/usr/bin/env python3
"""TailScout — Solana long-tail token research agent.

Usage:
  python3 main.py brief              # scan once, write briefs/brief-<ts>.md
  python3 main.py brief --stdout     # scan once, print the brief to stdout
  python3 main.py watch --watch 600 --interval 120
                                     # re-scan every 120s for 600s, appending
                                     # material-change alerts to ALERTS.md

Requires COINGECKO_API_KEY in the environment (see .env.example).
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from tailscout.brief import render_brief  # noqa: E402
from tailscout.client import CoinGeckoClient, CoinGeckoError  # noqa: E402
from tailscout.model import normalize  # noqa: E402
from tailscout.scoring import score_all  # noqa: E402
from tailscout import state as state_mod  # noqa: E402

BRIEFS_DIR = ROOT / "briefs"
STATE_FILE = ROOT / "state.json"
ALERTS_FILE = ROOT / "ALERTS.md"


def run_scan(client: CoinGeckoClient):
    """One full scan: fetch all sources (degrading gracefully), normalize,
    score. Returns (ranked_candidates, sol_snapshot, source_errors)."""
    trending, err_t = client.trending_pools()
    new, err_n = client.new_pools()
    markets, err_m = client.solana_markets()
    sol, err_s = client.sol_price()

    errors = {}
    if err_t:
        errors["trending_pools"] = err_t
    if err_n:
        errors["new_pools"] = err_n
    if err_m:
        errors["markets"] = err_m
    if err_s:
        errors["sol_price"] = err_s

    candidates = normalize(trending, new, markets)
    return score_all(candidates), sol, errors


def cmd_brief(args) -> int:
    client = CoinGeckoClient()
    ranked, sol, errors = run_scan(client)
    brief = render_brief(ranked, sol, errors)

    if args.stdout:
        print(brief)
    else:
        BRIEFS_DIR.mkdir(exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        path = BRIEFS_DIR / f"brief-{ts}.md"
        path.write_text(brief, encoding="utf-8")
        print(f"Brief written to {path.relative_to(ROOT)}")

    top = ranked[0] if ranked else None
    print(f"Scanned {len(ranked)} candidates · "
          f"{sum(1 for c in ranked if c.flags)} flagged · "
          f"{len(errors)} degraded source(s)")
    if top:
        print(f"Top pick: {top.name} — score {top.score}/100")
    return 0


def cmd_watch(args) -> int:
    client = CoinGeckoClient()
    state = state_mod.load_state(STATE_FILE)
    deadline = time.monotonic() + args.watch
    round_no = 0
    while True:
        round_no += 1
        ranked, _sol, errors = run_scan(client)
        alerts = state_mod.diff_and_update(state, ranked)
        state_mod.save_state(STATE_FILE, state)
        state_mod.append_alerts(ALERTS_FILE, alerts)
        print(f"[round {round_no}] scanned {len(ranked)} candidates, "
              f"{len(alerts)} material change(s)"
              + (f", degraded: {', '.join(errors)}" if errors else ""))
        for a in alerts:
            print("   " + a)
        if time.monotonic() + args.interval > deadline:
            break
        time.sleep(args.interval)
    print(f"Watch finished. Alerts (if any) are in {ALERTS_FILE.name}.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="tailscout", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_brief = sub.add_parser("brief", help="one-shot scan + Markdown brief")
    p_brief.add_argument("--stdout", action="store_true", help="print brief instead of writing a file")
    p_brief.set_defaults(func=cmd_brief)

    p_watch = sub.add_parser("watch", help="re-scan on an interval, alert on material changes")
    p_watch.add_argument("--watch", type=int, default=600, help="total watch duration in seconds")
    p_watch.add_argument("--interval", type=int, default=120, help="seconds between scans")
    p_watch.set_defaults(func=cmd_watch)

    args = parser.parse_args()
    try:
        return args.func(args)
    except CoinGeckoError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
