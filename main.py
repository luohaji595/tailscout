#!/usr/bin/env python3
"""TailScout — Solana long-tail token research agent.

Usage:
  python3 main.py brief              # scan once, write briefs/brief-<ts>.md
  python3 main.py brief --stdout     # scan once, print the brief to stdout
  python3 main.py watch --watch 600 --interval 120
                                     # re-scan every 120s for 600s, appending
                                     # material-change alerts to ALERTS.md
  python3 main.py scan               # v2 living-agent cycle: scan, archive a
                                     # snapshot, evaluate matured snapshots,
                                     # refresh the report card
  python3 main.py report             # refresh the report card only

Every scan (brief / watch / scan) appends a frozen snapshot of all
candidates to the runtime dir (default ~/workspace/longtail-scout-runtime,
override with --runtime or $TAILSCOUT_RUNTIME). The report card later
re-prices those snapshots at 24h / 72h and grades the agent's own calls.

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

from tailscout import archive as archive_mod  # noqa: E402
from tailscout import dashboard as dashboard_mod  # noqa: E402
from tailscout import replay as replay_mod  # noqa: E402
from tailscout import reportcard  # noqa: E402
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
    archive_mod.append_snapshot(archive_mod.runtime_dir(args.runtime), ranked, sol)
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
    rt = archive_mod.runtime_dir(args.runtime)
    while True:
        round_no += 1
        ranked, _sol, errors = run_scan(client)
        archive_mod.append_snapshot(rt, ranked, _sol)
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


def cmd_scan(args) -> int:
    """One living-agent cycle: scan -> snapshot archive -> evaluate any
    matured snapshots -> refresh the report card. Designed to be run by
    cron every 30 minutes; a degraded scan still archives what it got,
    and a failed evaluation round simply retries next cycle."""
    client = CoinGeckoClient()
    rt = archive_mod.runtime_dir(args.runtime)
    ranked, sol, errors = run_scan(client)
    path = archive_mod.append_snapshot(rt, ranked, sol)
    counts = reportcard.run_due_evaluations(client, rt)
    md_path, _json_path = reportcard.write_report(rt)
    dash_path = dashboard_mod.write_dashboard(rt, extra_paths=[ROOT / "docs" / "index.html"])
    print(f"Scan archived: {len(ranked)} candidates -> {path.name} "
          f"({sum(1 for c in ranked if c.flags)} flagged"
          + (f", degraded: {', '.join(errors)}" if errors else "") + ")")
    print(f"Evaluations: {counts['evaluated']} priced, "
          f"{counts['vanished']} vanished, {counts['skipped']} skipped")
    print(f"Report card refreshed: {md_path}")
    print(f"Dashboard refreshed: {dash_path} (+ docs/index.html)")
    return 0


def cmd_replay(args) -> int:
    """Historical replay backtest: re-score the market of 72h ago from
    OHLCV history and grade the calls against what happened next."""
    client = CoinGeckoClient()
    rt = archive_mod.runtime_dir(args.runtime)
    result = replay_mod.run_replay(client, rt)
    reportcard.write_report(rt)  # report card picks up the replay section
    dashboard_mod.write_dashboard(rt, extra_paths=[ROOT / "docs" / "index.html"])
    s = result["summary"]
    print(f"Replay at instants {sorted(result['replay_instants_utc'])}: "
          f"{result['pairs_scored']} pairs scored across "
          f"{result['pools_scored']} pools, "
          f"{len(result['pools_skipped'])} pools skipped")
    print(f"Flagged then: mean +24h {s['flagged_24h']['mean_pct']}% "
          f"(n={s['flagged_24h']['n']}) · Clean then: mean +24h "
          f"{s['clean_24h']['mean_pct']}% (n={s['clean_24h']['n']})")
    print(f"Written: {rt / 'replay-backtest.md'}")
    return 0


def cmd_dashboard(args) -> int:
    rt = archive_mod.runtime_dir(args.runtime)
    path = dashboard_mod.write_dashboard(rt, extra_paths=[ROOT / "docs" / "index.html"])
    print(f"Dashboard written: {path} (+ docs/index.html)")
    return 0


def cmd_report(args) -> int:
    client = CoinGeckoClient()
    rt = archive_mod.runtime_dir(args.runtime)
    counts = reportcard.run_due_evaluations(client, rt)
    md_path, json_path = reportcard.write_report(rt)
    print(f"Evaluations: {counts['evaluated']} priced, "
          f"{counts['vanished']} vanished, {counts['skipped']} skipped")
    print(f"Report card: {md_path}")
    print(f"Report data: {json_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="tailscout", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_brief = sub.add_parser("brief", help="one-shot scan + Markdown brief")
    p_brief.add_argument("--stdout", action="store_true", help="print brief instead of writing a file")
    p_brief.add_argument("--runtime", default=None, help="snapshot runtime dir (default: $TAILSCOUT_RUNTIME or ~/workspace/longtail-scout-runtime)")
    p_brief.set_defaults(func=cmd_brief)

    p_watch = sub.add_parser("watch", help="re-scan on an interval, alert on material changes")
    p_watch.add_argument("--watch", type=int, default=600, help="total watch duration in seconds")
    p_watch.add_argument("--interval", type=int, default=120, help="seconds between scans")
    p_watch.add_argument("--runtime", default=None, help="snapshot runtime dir (default: $TAILSCOUT_RUNTIME or ~/workspace/longtail-scout-runtime)")
    p_watch.set_defaults(func=cmd_watch)

    p_scan = sub.add_parser("scan", help="living-agent cycle: scan + snapshot + evaluate + report card")
    p_scan.add_argument("--runtime", default=None, help="snapshot runtime dir (default: $TAILSCOUT_RUNTIME or ~/workspace/longtail-scout-runtime)")
    p_scan.set_defaults(func=cmd_scan)

    p_report = sub.add_parser("report", help="evaluate matured snapshots + refresh the report card")
    p_report.add_argument("--runtime", default=None, help="snapshot runtime dir (default: $TAILSCOUT_RUNTIME or ~/workspace/longtail-scout-runtime)")
    p_report.set_defaults(func=cmd_report)

    p_replay = sub.add_parser("replay", help="historical replay backtest from OHLCV (labelled, not live record)")
    p_replay.add_argument("--runtime", default=None, help="snapshot runtime dir (default: $TAILSCOUT_RUNTIME or ~/workspace/longtail-scout-runtime)")
    p_replay.set_defaults(func=cmd_replay)

    p_dash = sub.add_parser("dashboard", help="render the public dashboard HTML from runtime data")
    p_dash.add_argument("--runtime", default=None, help="snapshot runtime dir (default: $TAILSCOUT_RUNTIME or ~/workspace/longtail-scout-runtime)")
    p_dash.set_defaults(func=cmd_dashboard)

    args = parser.parse_args()
    try:
        return args.func(args)
    except CoinGeckoError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
