#!/usr/bin/env python3
"""TailScout — Solana long-tail token research agent.

Usage:
  python3 main.py brief              # scan once, write briefs/brief-<ts>.md
  python3 main.py brief --stdout     # scan once, print the brief to stdout
  python3 main.py brief --public     # keyless live GeckoTerminal + Solana RPC
  python3 main.py brief --demo       # full pipeline on recorded data —
                                     # no API key, no network (review mode)
  python3 main.py watch --watch 600 --interval 120
                                     # re-scan every 120s for 600s, appending
                                     # material-change alerts to <runtime>/ALERTS.md
  python3 main.py scan               # living-agent cycle: scan, archive a
                                     # snapshot, evaluate matured snapshots,
                                     # refresh the report card + dashboard
  python3 main.py inspect <mint>     # deep single-token audit memo (RPC + GT + Jupiter + RugCheck)
  python3 main.py blink <mint>       # Solana Actions v2 GET metadata / unsigned Memo v2 tx
  python3 main.py serve              # local HTTP dashboard + /api/inspect + Actions v2 server
  python3 main.py mcp                # JSON-RPC 2.0 stdio MCP server
  python3 main.py report             # refresh the report card only

Flags: --no-llm forces the deterministic analyst template (external
analyst_notes.json in the runtime dir, when present, still wins);
--public uses keyless GeckoTerminal v2 live data; --demo replays the
recorded fixture end to end.
"""

from __future__ import annotations

import argparse
import inspect
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from tailscout import agent as agent_mod  # noqa: E402
from tailscout import archive as archive_mod  # noqa: E402
from tailscout import blinks  # noqa: E402
from tailscout import checks as checks_mod  # noqa: E402
from tailscout import dashboard as dashboard_mod  # noqa: E402
from tailscout import demo as demo_mod  # noqa: E402
from tailscout import mcp_server  # noqa: E402
from tailscout import readme_sync  # noqa: E402
from tailscout import replay as replay_mod  # noqa: E402
from tailscout import reportcard  # noqa: E402
from tailscout import server as server_mod  # noqa: E402
from tailscout import solana  # noqa: E402
from tailscout import state as state_mod  # noqa: E402
from tailscout.brief import render_brief  # noqa: E402
from tailscout.client import CoinGeckoClient, CoinGeckoError  # noqa: E402
from tailscout.model import Candidate, _parse_ts, normalize  # noqa: E402
from tailscout.scoring import apply_additional_flags, score_all, score_candidate  # noqa: E402

BRIEFS_DIR = ROOT / "briefs"
STATE_FILE = ROOT / "state.json"
ALERTS_FILE = ROOT / "ALERTS.md"
README_FILE = ROOT / "README.md"

CORE_SOURCES = ("trending_pools", "new_pools", "markets", "sol_price")


def make_client(args):
    """Demo mode swaps the live client for the recorded fixture;
    --public selects keyless GeckoTerminal public mode."""
    if getattr(args, "demo", False):
        return demo_mod.DemoClient()
    if getattr(args, "public", False):
        return CoinGeckoClient(public=True)
    return CoinGeckoClient()


def run_scan(client, demo: bool = False):
    """One full scan: fetch all sources (degrading gracefully),
    normalize, score, then run the v5 on-chain & DeFi verification pass
    and merge its flags. Returns (ranked, sol, errors, meta)."""
    trending, err_t = (
        client.trending_pools_multi()
        if hasattr(client, "trending_pools_multi")
        else client.trending_pools()
    )
    new, err_n = (
        client.new_pools_multi()
        if hasattr(client, "new_pools_multi")
        else client.new_pools()
    )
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

    meta = {
        "megafilter_candidates": 0,
        "checks": {},
        "slot": None,
        "exit_checked": 0,
        "exit_routable": 0,
        "rugcheck_checked": 0,
    }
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
        slots = [
            (c.checks or {}).get("slot")
            for c in ranked
            if (c.checks or {}).get("slot") is not None
        ]
        chk_slot = (meta["checks"] or {}).get("slot")
        meta["slot"] = chk_slot if chk_slot is not None else (max(slots) if slots else None)
        meta["exit_checked"] = sum(1 for c in ranked if (c.checks or {}).get("exit_checked"))
        meta["exit_routable"] = sum(1 for c in ranked if (c.checks or {}).get("exit_routable") is True)
        meta["rugcheck_checked"] = sum(
            1 for c in ranked
            if (c.checks or {}).get("lp_locked_pct") is not None
            or (c.checks or {}).get("rugcheck_score") is not None
        )
    return ranked, sol, errors, meta


def total_failure(ranked, errors) -> bool:
    """Every core source failed AND nothing was scanned: the run must
    exit non-zero and write NOTHING."""
    return not ranked and all(k in errors for k in CORE_SOURCES)


def publish_tracked(rt, demo: bool = False) -> bool:
    """Whether this run may refresh the repo's TRACKED artifacts
    (README.md numbers block, docs/index.html). Rejects demo runs, empty
    runtimes, and runtimes whose archived snapshots are all demo-tagged."""
    if demo:
        return False
    snaps = archive_mod.load_snapshots(rt)
    if not snaps:
        return False
    if all(bool(s.get("demo")) for s in snaps):
        return False
    return True


def _build_notes_for_scan(ranked, rt: Path, client, use_llm: bool,
                          scan_started: datetime) -> dict:
    scan_id = scan_started.strftime("%Y%m%dT%H%M%SZ")
    kwargs: dict = {"use_llm": use_llm, "now": scan_started}
    if "scan_id" in inspect.signature(agent_mod.build_notes).parameters:
        kwargs["scan_id"] = scan_id
    return agent_mod.build_notes(ranked, rt, client, **kwargs)


def cmd_brief(args) -> int:
    is_demo = getattr(args, "demo", False)
    client = make_client(args)
    scan_started = datetime.now(timezone.utc)
    ranked, sol, errors, meta = run_scan(client, demo=is_demo)
    if total_failure(ranked, errors):
        print(f"error: all data sources failed: {errors}", file=sys.stderr)
        return 2
    rt = archive_mod.runtime_dir(args.runtime)
    archive_mod.append_snapshot(rt, ranked, sol, now=scan_started, is_demo=is_demo)
    notes = _build_notes_for_scan(
        ranked, rt, client, use_llm=not args.no_llm, scan_started=scan_started
    )
    if not is_demo:
        agent_mod.write_notes(rt, notes)
    brief = render_brief(ranked, sol, errors, notes=notes)
    if is_demo:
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
    clean_pools = [c for c in clean if c.source != "market"]
    extras = []
    if meta.get("exit_checked"):
        extras.append(f"{meta['exit_checked']} Jupiter-checked")
    if meta.get("rugcheck_checked"):
        extras.append(f"{meta['rugcheck_checked']} RugCheck")
    if meta.get("slot") is not None:
        extras.append(f"slot #{meta['slot']}")
    extra_txt = (" · " + " · ".join(extras)) if extras else ""
    print(f"Scanned {len(ranked)} candidates · {len(clean)} unflagged · "
          f"{len(ranked) - len(clean)} flagged · "
          f"{meta['checks'].get('checked', 0)} chain-checked · "
          f"{len(errors)} degraded source(s){extra_txt}")
    if clean_pools:
        print(f"Top unflagged: {clean_pools[0].name} — score {clean_pools[0].score}/100")
    return 0


def cmd_watch(args) -> int:
    if args.interval <= 0:
        print("error: --interval must be greater than 0", file=sys.stderr)
        return 2
    is_demo = getattr(args, "demo", False)
    client = make_client(args)
    rt = archive_mod.runtime_dir(args.runtime)
    rt.mkdir(parents=True, exist_ok=True)
    state_file = rt / "state.json"
    alerts_file = rt / "ALERTS.md"
    state = state_mod.load_state(state_file)
    deadline = time.monotonic() + args.watch
    round_no = 0
    while True:
        round_no += 1
        ranked, _sol, errors, _meta = run_scan(client, demo=is_demo)
        if total_failure(ranked, errors):
            print(f"error: all data sources failed: {errors}", file=sys.stderr)
            return 2
        archive_mod.append_snapshot(rt, ranked, _sol, is_demo=is_demo)
        alerts = state_mod.diff_and_update(state, ranked)
        state_mod.save_state(state_file, state)
        state_mod.append_alerts(alerts_file, alerts)
        print(f"[round {round_no}] scanned {len(ranked)} candidates, "
              f"{len(alerts)} material change(s)"
              + (f", degraded: {', '.join(errors)}" if errors else ""))
        for a in alerts:
            print("   " + a)
        if time.monotonic() + args.interval > deadline:
            break
        time.sleep(args.interval)
    print(f"Watch finished. Alerts (if any) are in {alerts_file}.")
    return 0


def cmd_scan(args) -> int:
    """One living-agent cycle: scan -> snapshot archive -> evaluate any
    matured snapshots -> refresh report card, dashboard, README numbers.
    Designed to be run by cron every 30 minutes. A TOTAL source failure
    exits non-zero and leaves every published artifact untouched."""
    is_demo = getattr(args, "demo", False)
    client = make_client(args)
    rt = archive_mod.runtime_dir(args.runtime)
    scan_started = datetime.now(timezone.utc)
    ranked, sol, errors, meta = run_scan(client, demo=is_demo)
    if total_failure(ranked, errors):
        print(f"error: all data sources failed: {errors}", file=sys.stderr)
        return 2
    path = archive_mod.append_snapshot(rt, ranked, sol, now=scan_started, is_demo=is_demo)
    notes = _build_notes_for_scan(
        ranked, rt, client, use_llm=not args.no_llm, scan_started=scan_started
    )
    agent_mod.write_notes(rt, notes)
    counts = reportcard.run_due_evaluations(client, rt)
    replay_res = None
    if getattr(args, "replay", False) and not is_demo:
        replay_res = replay_mod.run_replay(client, rt)
    md_path, _json_path = reportcard.write_report(rt)
    publish = publish_tracked(rt, demo=is_demo)
    dash_path = dashboard_mod.write_dashboard(
        rt, extra_paths=[ROOT / "docs" / "index.html"] if publish else [])
    if publish:
        readme_sync.sync_readme(README_FILE, rt)
    chk_meta = meta.get("checks") or {}
    slot = meta.get("slot")
    slot_txt = f", slot #{slot}" if slot is not None else ""
    print(f"Scan archived: {len(ranked)} candidates -> {path.name} "
          f"({sum(1 for c in ranked if c.flags)} flagged"
          f", {chk_meta.get('checked', 0)} chain-checked"
          f", {chk_meta.get('rpc_verified', 0)} RPC-verified"
          f", {meta.get('exit_checked', 0)} Jupiter-checked"
          f" ({meta.get('exit_routable', 0)} routable)"
          f", {meta.get('rugcheck_checked', 0)} RugCheck-checked"
          f"{slot_txt}"
          + (f", degraded: {', '.join(errors)}" if errors else "") + ")")
    if replay_res is not None:
        print(f"Replay: {replay_res.get('pairs_scored', 0)} pairs scored across "
              f"{replay_res.get('pools_scored', 0)} pools")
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
    is_demo = getattr(args, "demo", False)
    client = make_client(args)
    rt = archive_mod.runtime_dir(args.runtime)
    result = replay_mod.run_replay(client, rt)
    reportcard.write_report(rt)  # report card picks up the replay section
    publish = publish_tracked(rt, demo=is_demo) and result.get("pairs_scored", 0) > 0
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
    print(f"Written: {rt / 'replay-backtest.md'}"
          + (" (+ docs/index.html & README)" if publish
             else " (runtime only — tracked files untouched)"))
    return 0


def cmd_dashboard(args) -> int:
    rt = archive_mod.runtime_dir(args.runtime)
    publish = publish_tracked(rt)
    path = dashboard_mod.write_dashboard(
        rt, extra_paths=[ROOT / "docs" / "index.html"] if publish else [])
    print(f"Dashboard written: {path}"
          + (" (+ docs/index.html)" if publish
             else " (runtime only — no live archived data, tracked files untouched)"))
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


def _inspect_client(args):
    if getattr(args, "demo", False):
        return demo_mod.DemoClient(), True
    if getattr(args, "public", False):
        return CoinGeckoClient(public=True), False
    try:
        return CoinGeckoClient(), False
    except CoinGeckoError:
        return CoinGeckoClient(public=True), False


def cmd_inspect(args) -> int:
    mint = (args.mint or "").strip()
    if not mint:
        print("error: mint address is required", file=sys.stderr)
        return 2
    rt = archive_mod.runtime_dir(getattr(args, "runtime", None))
    client, is_demo = _inspect_client(args)
    if is_demo:
        audit = mcp_server.inspect_mint(
            mint,
            client=client,
            mint_checks_fn=demo_mod.demo_mint_checks(client.fixture),
            exit_checks_fn=lambda _m: {"exit_checked": False, "exit_routable": None, "exit_error": "demo mode"},
            rugcheck_fn=lambda _m: {"rugcheck_score": None, "lp_locked_pct": None, "rugcheck_risks": []},
        )
    else:
        audit = mcp_server.inspect_mint(mint, client=client)

    top_pool = (audit.get("pools") or [None])[0]
    if top_pool:
        cand = Candidate(
            name=top_pool.get("name") or audit["name"],
            source=top_pool.get("source") or "token_pool",
            address=top_pool.get("pool_address"),
            token_address=mint,
            price_usd=top_pool.get("price_usd"),
            change_h1=top_pool.get("change_h1"),
            change_h6=top_pool.get("change_h6"),
            change_h24=top_pool.get("change_h24"),
            volume_h1=top_pool.get("volume_h1"),
            volume_h6=top_pool.get("volume_h6"),
            volume_h24=top_pool.get("volume_h24"),
            liquidity_usd=top_pool.get("liquidity_usd"),
            created_at=_parse_ts(top_pool.get("created_at")),
            buys_h1=top_pool.get("buys_h1"),
            sells_h1=top_pool.get("sells_h1"),
            buys_h24=top_pool.get("buys_h24"),
            sells_h24=top_pool.get("sells_h24"),
        )
        score_candidate(cand)
    else:
        cand = Candidate(
            name=audit["name"],
            source="token_inspect",
            token_address=mint,
            reasons=[f"single-mint audit ({audit.get('data_mode', 'live')}) — no active DEX pool selected"],
        )
    cand.checks = dict(audit.get("checks") or {})
    apply_additional_flags(cand, checks_mod.chain_flags(cand.checks))

    notes = agent_mod.build_notes(
        [cand], rt, client, use_llm=not getattr(args, "no_llm", False)
    )
    audit["agent_mode"] = notes.get("mode")
    audit["agent_notes"] = notes.get("notes") or []
    audit["agent_trace"] = notes.get("trace") or []

    if getattr(args, "json", False):
        print(json.dumps(audit, indent=2, ensure_ascii=False, default=str))
        return 0

    ch = audit.get("checks") or {}
    jup = audit.get("jupiter_exit") or {}
    rug = audit.get("rugcheck") or {}
    print(f"# TailScout Mint Audit: {audit['name']}")
    print(f"- Mint: `{mint}`")
    print(f"- Data mode: {audit.get('data_mode')} · Authority source: {audit.get('authority_source') or 'unavailable'} · Solana slot: {audit.get('slot') or '—'}")
    print(f"- Score: {audit.get('score') if audit.get('score') is not None else 'N/A'} · Flags: {', '.join(audit.get('flag_codes') or []) or 'NONE (CLEAN)'}")
    print(f"- Mint / Freeze authority active: {ch.get('mint_authority_active')} / {ch.get('freeze_authority_active')}")
    print(f"- Token-2022: {bool(ch.get('token2022'))} · Extensions: {', '.join(ch.get('extensions') or []) or 'none'}")
    share = ch.get("top10_share") if ch.get("top10_share") is not None else ch.get("cg_top10_share")
    print(f"- Top-10 holder share: {f'{share:.1%}' if share is not None else 'unavailable'}")
    print(f"- Jupiter exitability (0.1 SOL): routable={jup.get('exit_routable')} · impact={jup.get('exit_price_impact_pct')}% · retention={jup.get('roundtrip_retention_pct')}%")
    print(f"- RugCheck: score={rug.get('rugcheck_score')} · LP locked={rug.get('lp_locked_pct')}%")
    if audit["pools"]:
        print("## Top pools")
        for p in audit["pools"][:3]:
            print(f"  - {p['name']} ({p['pool_address']}): score {p['score']}/100 · liq ${p.get('liquidity_usd') or 0:,.0f} · vol24h ${p.get('volume_h24') or 0:,.0f}")
    if audit["agent_notes"]:
        print(f"## Analyst memo ({audit['agent_mode']})")
        for n in audit["agent_notes"]:
            print(f"- {n.get('text')}")
            for cit in n.get("citations") or []:
                print(f"  - {cit}")
    if audit["agent_trace"]:
        print("## Tool trace")
        for t in audit["agent_trace"]:
            print(f"  - [{t.get('call_id')}] {t.get('tool')} -> {t.get('source')}")
    links = audit.get("links") or {}
    print("## Verify links")
    print(f"- Solscan: {links.get('solscan_token')}")
    print(f"- GeckoTerminal: {links.get('geckoterminal_token')}")
    print(f"- RugCheck: {links.get('rugcheck')}")
    print(f"- Jupiter: {links.get('jupiter_swap')}")
    return 0


def cmd_blink(args) -> int:
    mint = (args.mint or "").strip()
    if not mint:
        print("error: mint address is required", file=sys.stderr)
        return 2

    payer = getattr(args, "payer", None)
    if payer is not None:
        payer = payer.strip()
        try:
            if len(blinks.b58decode(payer)) != 32:
                print("error: --payer must be a 32-byte base58 Solana pubkey", file=sys.stderr)
                return 2
        except ValueError as e:
            print(f"error: invalid --payer pubkey: {e}", file=sys.stderr)
            return 2

    rt = archive_mod.runtime_dir(getattr(args, "runtime", None))
    snap = server_mod._snapshot_for_mint(rt, mint)
    if snap is not None and not getattr(args, "demo", False):
        name = snap.get("name") or mint
        score = snap.get("score")
        flags = list(snap.get("flags") or [])
        slot = (snap.get("checks") or {}).get("slot")
    elif getattr(args, "demo", False):
        fx_checks = demo_mod.demo_mint_checks()(mint)
        name = mint
        score = None
        flags = [code for code, _ in checks_mod.chain_flags(fx_checks)]
        slot = fx_checks.get("slot")
    elif not getattr(args, "blockhash", None):
        rpc_checks = solana.get_mint_checks(mint, include_slot=True)
        name = mint
        score = None
        flags = [code for code, _ in checks_mod.chain_flags(rpc_checks)]
        slot = rpc_checks.get("slot")
    else:
        name = mint
        score = None
        flags = []
        slot = None

    memo = blinks.build_memo_text(mint, score, flags, slot=slot)
    if getattr(args, "post", False):
        resolved_payer = payer or blinks.DEFAULT_FEE_PAYER
        bh = getattr(args, "blockhash", None) or solana.get_latest_blockhash()
        if not bh:
            print("error: failed to fetch latest blockhash from Solana RPC", file=sys.stderr)
            return 2
        try:
            tx_b64 = blinks.build_unsigned_memo_tx(resolved_payer, memo, bh)
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        out = {
            "type": "transaction",
            "transaction": tx_b64,
            "memo": memo,
            "payer": resolved_payer,
            "blockhash": bh,
            "message": f"TailScout v5 Memo v2 attestation ready for {mint} ({memo})",
        }
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0

    action = blinks.build_action_get(
        mint, name, score, flags, slot=slot, base_url=getattr(args, "base_url", "") or ""
    )
    if payer or getattr(args, "blockhash", None):
        resolved_payer = payer or blinks.DEFAULT_FEE_PAYER
        bh = getattr(args, "blockhash", None) or solana.get_latest_blockhash()
        if not bh:
            print("error: failed to fetch latest blockhash from Solana RPC", file=sys.stderr)
            return 2
        try:
            tx_b64 = blinks.build_unsigned_memo_tx(resolved_payer, memo, bh)
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        action["memo"] = memo
        action["blockhash"] = bh
        action["unsigned_transaction"] = tx_b64
    print(json.dumps(action, indent=2, ensure_ascii=False))
    return 0


def cmd_serve(args) -> int:
    rt = archive_mod.runtime_dir(getattr(args, "runtime", None))
    server_mod.serve(host=args.host, port=args.port, rt=rt)
    return 0


def cmd_mcp(args) -> int:
    mcp_server.run_stdio()
    return 0


def _add_common(p, demo_ok: bool = True, public_ok: bool = True):
    p.add_argument("--runtime", default=None,
                   help="snapshot runtime dir (default: $TAILSCOUT_RUNTIME or ~/workspace/longtail-scout-runtime)")
    p.add_argument("--no-llm", action="store_true",
                   help="force the deterministic analyst template (external analyst_notes.json still wins)")
    if public_ok:
        p.add_argument("--public", action="store_true",
                       help="use keyless GeckoTerminal v2 public API + Solana RPC + Jupiter + RugCheck")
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
    p_scan.add_argument("--replay", action="store_true", help="also run historical OHLCV replay backtest")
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

    p_inspect = sub.add_parser("inspect", help="deep single-token audit memo via Solana RPC + GeckoTerminal + Jupiter + RugCheck")
    p_inspect.add_argument("mint", help="Solana token mint address (base58)")
    p_inspect.add_argument("--stdout", action="store_true", help="print audit memo to stdout (default)")
    p_inspect.add_argument("--json", action="store_true", help="output raw audit JSON instead of Markdown memo")
    _add_common(p_inspect)
    p_inspect.set_defaults(func=cmd_inspect)

    p_blink = sub.add_parser("blink", help="generate Solana Actions v2 GET metadata or unsigned Memo v2 tx")
    p_blink.add_argument("mint", help="Solana token mint address (base58)")
    p_blink.add_argument("--payer", default=None, help="fee payer Solana pubkey (base58)")
    p_blink.add_argument("--post", action="store_true", help="output Actions POST transaction payload")
    p_blink.add_argument("--blockhash", default=None, help="recent Solana blockhash (fetched via RPC if omitted)")
    p_blink.add_argument("--base-url", default="", help="base URL for Actions href links")
    _add_common(p_blink, public_ok=False)
    p_blink.set_defaults(func=cmd_blink)

    p_serve = sub.add_parser("serve", help="serve live HTML dashboard, /api/inspect, and Solana Actions v2 endpoints")
    p_serve.add_argument("--host", default="127.0.0.1", help="bind host (default 127.0.0.1)")
    p_serve.add_argument("--port", type=int, default=8787, help="bind port (default 8787)")
    p_serve.add_argument("--runtime", default=None, help="snapshot runtime dir")
    p_serve.set_defaults(func=cmd_serve)

    p_mcp = sub.add_parser("mcp", help="run pure-stdlib JSON-RPC 2.0 stdio MCP server")
    p_mcp.set_defaults(func=cmd_mcp)

    args = parser.parse_args()
    try:
        return args.func(args)
    except CoinGeckoError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
