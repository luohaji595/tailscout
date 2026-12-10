#!/usr/bin/env python3
"""TailScout — Solana long-tail token research agent.

Usage:
  python3 main.py brief              # scan once, write briefs/brief-<ts>.md
  python3 main.py brief --stdout     # scan once, print the brief to stdout
  python3 main.py brief --demo       # full pipeline on recorded data —
                                     # no API key, no network (review mode)
  python3 main.py watch --watch 600 --interval 120
                                     # re-scan every 120s for 600s, appending
                                     # material-change alerts to ALERTS.md
  python3 main.py scan               # living-agent cycle: scan, archive a
                                     # snapshot, evaluate matured snapshots,
                                     # refresh the report card + dashboard
  python3 main.py report             # refresh the report card only

Flags: --no-llm forces the deterministic analyst template (external
analyst_notes.json in the runtime dir, when present, still wins);
--demo replays the recorded fixture end to end.

Every scan (brief / watch / scan) appends a frozen snapshot of all
candidates to the runtime dir (default ~/workspace/longtail-scout-runtime,
override with --runtime or $TAILSCOUT_RUNTIME). The report card later
re-prices those snapshots at 24h / 72h and grades the agent's own calls.

Requires COINGECKO_API_KEY in the environment or a repo-root .env
(see .env.example) — except in --demo mode, which needs nothing.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from tailscout import agent as agent_mod  # noqa: E402
from tailscout import archive as archive_mod  # noqa: E402
from tailscout import checks as checks_mod  # noqa: E402
from tailscout import dashboard as dashboard_mod  # noqa: E402
from tailscout import demo as demo_mod  # noqa: E402
from tailscout import readme_sync  # noqa: E402
from tailscout import replay as replay_mod  # noqa: E402
from tailscout import reportcard  # noqa: E402
from tailscout.brief import render_brief  # noqa: E402
from tailscout.client import CoinGeckoClient, CoinGeckoError  # noqa: E402
from tailscout.model import normalize  # noqa: E402
from tailscout.scoring import apply_additional_flags, score_all  # noqa: E402
from tailscout import state as state_mod  # noqa: E402

BRIEFS_DIR = ROOT / "briefs"
STATE_FILE = ROOT / "state.json"
ALERTS_FILE = ROOT / "ALERTS.md"
README_FILE = ROOT / "README.md"

CORE_SOURCES = ("trending_pools", "new_pools", "markets", "sol_price")


def make_client(args):
    """Demo mode swaps the live client for the recorded fixture."""
    if getattr(args, "demo", False):
        return demo_mod.DemoClient()
    return CoinGeckoClient()


def run_scan(client, demo: bool = False):
    """One full scan: fetch all sources (degrading gracefully),
    normalize, score, then run the v3 on-chain verification pass and
    merge its flags. Returns (ranked, sol, errors, meta)."""
    trending, err_t = client.trending_pools()
    new, err_n = client.new_pools()
    markets, err_m = client.solana_markets()
    sol, err_s = client.sol_price()
    mega, err_mega = client.megafilter_pools()

    errors = {}
    if err_t:
        errors["trending_pools"] = err_t
    if err_n:
        errors["new_pools"] = err_n
    if err_m:
        errors["markets"] = err_m
    if err_s:
        errors["sol_price"] = err_s

    candidates = normalize(trending, new, markets,
                           mega if not err_mega else None)
    ranked = score_all(candidates)

    meta = {"megafilter_candidates": 0, "checks": {}}
    if not err_mega:
        meta["megafilter_candidates"] = sum(
            1 for c in ranked if c.source == "megafilter_pool")
    if ranked:
        mint_fn = demo_mod.demo_mint_checks() if demo else None
        meta["checks"] = checks_mod.run_checks(client, ranked,
                                               mint_checks_fn=mint_fn)
        for c in ranked:
            if c.checks:
                apply_additional_flags(
                    c, checks_mod.chain_flags(c.checks))
        ranked = sorted(ranked, key=lambda c: c.score, reverse=True)
    return ranked, sol, errors, meta


def total_failure(ranked, errors) -> bool:
    """Every core source failed AND nothing was scanned: the run must
    exit non-zero and write NOTHING (v2 returned 0 and overwrote the
    dashboard with an empty page)."""
    return not ranked and all(k in errors for k in CORE_SOURCES)


def publish_tracked(rt, demo: bool = False) -> bool:
    """Whether this run may refresh the repo's TRACKED artifacts
    (README.md numbers block, docs/index.html). v4 guard, extending
    v3's total-failure rule to every publishing command: demo runs
    write only to the runtime dir / stdout, and a runtime with zero
    archived snapshots has nothing honest to publish — scan --demo,
    report, replay and dashboard must leave the tracked files
    byte-identical in both cases. Only a live cycle backed by real
    archived data publishes."""
    if demo:
        return False
    return bool(archive_mod.load_snapshots(rt))


def cmd_brief(args) -> int:
    client = make_client(args)
    scan_started = datetime.now(timezone.utc)
    ranked, sol, errors, meta = run_scan(client, demo=args.demo)
    if total_failure(ranked, errors):
        print(f"error: all data sources failed: {errors}", file=sys.stderr)
        return 2
    rt = archive_mod.runtime_dir(args.runtime)
    archive_mod.append_snapshot(rt, ranked, sol)
    notes = agent_mod.build_notes(ranked, rt, client,
                                  use_llm=not args.no_llm, now=scan_started)
    brief = render_brief(ranked, sol, errors, notes=notes)
    if args.demo:
        brief = brief.replace("# TailScout Research Brief",
                              "# TailScout Research Brief — DEMO "
                              "(recorded data, not live)", 1)

    if args.stdout:
        print(brief)
    else:
        BRIEFS_DIR.mkdir(exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        path = BRIEFS_DIR / f"brief-{ts}.md"
        path.write_text(brief, encoding="utf-8")
        print(f"Brief written to {path.relative_to(ROOT)}")

    clean = [c for c in ranked if not c.flags]
    print(f"Scanned {len(ranked)} candidates · {len(clean)} unflagged · "
          f"{len(ranked) - len(clean)} flagged · "
          f"{meta['checks'].get('checked', 0)} chain-checked · "
          f"{len(errors)} degraded source(s)")
    if clean:
        print(f"Top unflagged: {clean[0].name} — score {clean[0].score}/100")
    return 0


def cmd_watch(args) -> int:
    client = make_client(args)
    state = state_mod.load_state(STATE_FILE)
    deadline = time.monotonic() + args.watch
    round_no = 0
    rt = archive_mod.runtime_dir(args.runtime)
    while True:
        round_no += 1
        ranked, _sol, errors, _meta = run_scan(client, demo=args.demo)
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
    matured snapshots -> refresh report card, dashboard, README numbers.
    Designed to be run by cron every 30 minutes. A TOTAL source failure
    exits non-zero and leaves every published artifact untouched."""
    client = make_client(args)
    rt = archive_mod.runtime_dir(args.runtime)
    scan_started = datetime.now(timezone.utc)
    ranked, sol, errors, meta = run_scan(client, demo=args.demo)
    if total_failure(ranked, errors):
        print(f"error: all data sources failed: {errors}", file=sys.stderr)
        return 2
    path = archive_mod.append_snapshot(rt, ranked, sol)
    notes = agent_mod.build_notes(ranked, rt, client,
                                  use_llm=not args.no_llm, now=scan_started)
    agent_mod.write_notes(rt, notes)
    counts = reportcard.run_due_evaluations(client, rt)
    md_path, _json_path = reportcard.write_report(rt)
    publish = publish_tracked(rt, demo=args.demo)
    dash_path = dashboard_mod.write_dashboard(
        rt, extra_paths=[ROOT / "docs" / "index.html"] if publish else [])
    if publish:
        readme_sync.sync_readme(README_FILE, rt)
    print(f"Scan archived: {len(ranked)} candidates -> {path.name} "
          f"({sum(1 for c in ranked if c.flags)} flagged"
          f", {meta['checks'].get('checked', 0)} chain-checked"
          + (f", degraded: {', '.join(errors)}" if errors else "") + ")")
    print(f"Evaluations: {counts['evaluated']} priced, "
          f"{counts['vanished']} vanished, {counts['skipped']} skipped")
    print(f"Report card refreshed: {md_path}")
    print(f"Dashboard refreshed: {dash_path}"
          + (" (+ docs/index.html)" if publish
             else " (runtime only — tracked files untouched)"))
    return 0


def cmd_replay(args) -> int:
    """Historical replay backtest: re-score the market of 72h ago from
    OHLCV history and grade the calls against what happened next."""
    client = make_client(args)
    rt = archive_mod.runtime_dir(args.runtime)
    result = replay_mod.run_replay(client, rt)
    reportcard.write_report(rt)  # report card picks up the replay section
    publish = publish_tracked(rt)
    dashboard_mod.write_dashboard(
        rt, extra_paths=[ROOT / "docs" / "index.html"] if publish else [])
    if publish:
        readme_sync.sync_readme(README_FILE, rt)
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
    publish = publish_tracked(rt)
    path = dashboard_mod.write_dashboard(
        rt, extra_paths=[ROOT / "docs" / "index.html"] if publish else [])
    print(f"Dashboard written: {path}"
          + (" (+ docs/index.html)" if publish
             else " (runtime only — no archived data, tracked files untouched)"))
    return 0


def cmd_report(args) -> int:
    client = make_client(args)
    rt = archive_mod.runtime_dir(args.runtime)
    counts = reportcard.run_due_evaluations(client, rt)
    md_path, json_path = reportcard.write_report(rt)
    if publish_tracked(rt):
        readme_sync.sync_readme(README_FILE, rt)
    print(f"Evaluations: {counts['evaluated']} priced, "
          f"{counts['vanished']} vanished, {counts['skipped']} skipped")
    print(f"Report card: {md_path}")
    print(f"Report data: {json_path}")
    return 0


def _add_common(p, demo_ok: bool = True):
    p.add_argument("--runtime", default=None,
                   help="snapshot runtime dir (default: $TAILSCOUT_RUNTIME or ~/workspace/longtail-scout-runtime)")
    p.add_argument("--no-llm", action="store_true",
                   help="force the deterministic analyst template (external analyst_notes.json still wins)")
    if demo_ok:
        p.add_argument("--demo", action="store_true",
                       help="replay the recorded fixture offline — no API key, no network")


def main() -> int:
    # Windows consoles default to a legacy codepage and crash printing
    # emoji/⚠ — force UTF-8 before anything is printed.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(prog="tailscout", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_brief = sub.add_parser("brief", help="one-shot scan + Markdown brief")
    p_brief.add_argument("--stdout", action="store_true", help="print brief instead of writing a file")
    _add_common(p_brief)
    p_brief.set_defaults(func=cmd_brief)

    p_watch = sub.add_parser("watch", help="re-scan on an interval, alert on material changes")
    p_watch.add_argument("--watch", type=int, default=600, help="total watch duration in seconds")
    p_watch.add_argument("--interval", type=int, default=120, help="seconds between scans")
    _add_common(p_watch)
    p_watch.set_defaults(func=cmd_watch)

    p_scan = sub.add_parser("scan", help="living-agent cycle: scan + snapshot + evaluate + report card")
    _add_common(p_scan)
    p_scan.set_defaults(func=cmd_scan)

    p_report = sub.add_parser("report", help="evaluate matured snapshots + refresh the report card")
    _add_common(p_report, demo_ok=False)
    p_report.set_defaults(func=cmd_report)

    p_replay = sub.add_parser("replay", help="historical replay backtest from OHLCV (labelled, not live record)")
    _add_common(p_replay, demo_ok=False)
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
