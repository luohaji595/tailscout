"""Public dashboard — one self-contained HTML file, no external assets.

Rendered from the runtime dir's real data only: the latest scan's frozen
snapshot, the report-card aggregates, and the replay backtest when it
exists. When the live report card has no matured samples yet, the
dashboard says so and shows exactly how much evidence has accumulated
and when the first 24h reconciliation lands — it never fills the space
with placeholder numbers.

Output is written to the runtime dir (dashboard.html) and, when asked,
to the repo's docs/index.html so it can be served by GitHub Pages.
"""

from __future__ import annotations

import html
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import agent as agent_mod
from .archive import load_snapshots
from .reportcard import build_report_data
from .scoring import FLAG_SCORE_CAP, HIGH_SCORE

GT_POOL = "https://www.geckoterminal.com/solana/pools/{addr}"


def _money(v) -> str:
    if v is None:
        return "—"
    if abs(v) >= 1_000_000:
        return f"${v / 1_000_000:.1f}M"
    if abs(v) >= 1_000:
        return f"${v / 1_000:.0f}K"
    return f"${v:,.0f}"


def _price(v) -> str:
    if v is None:
        return "—"
    return f"${v:,.6g}"


def _pct(v) -> str:
    if v is None:
        return "—"
    cls = "pos" if v > 0 else ("neg" if v < 0 else "")
    return f'<span class="{cls}">{v:+.1f}%</span>'


def _esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def latest_scan(snapshots: list[dict]) -> list[dict]:
    if not snapshots:
        return []
    newest = max(s["ts"] for s in snapshots)
    return [s for s in snapshots if s["ts"] == newest]


def build_dashboard_data(rt: Path) -> dict:
    snapshots = load_snapshots(rt)
    latest = latest_scan(snapshots)
    latest.sort(key=lambda r: r.get("score") or 0, reverse=True)
    notes = agent_mod.load_notes(rt)
    rounds = len({s["scan_id"] for s in snapshots})
    first_ts = min((s["ts"] for s in snapshots), default=None)
    replay = None
    replay_path = rt / "replay-backtest.json"
    if replay_path.exists():
        try:
            replay = json.loads(replay_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            replay = None
    first_maturity = None
    if first_ts:
        try:
            first_maturity = (datetime.fromisoformat(first_ts)
                              + timedelta(hours=24)).isoformat()
        except ValueError:
            pass
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "latest": latest,
        "snapshots_total": len(snapshots),
        "rounds": rounds,
        "first_snapshot_at": first_ts,
        "first_24h_maturity": first_maturity,
        "report": build_report_data(rt),
        "replay": replay,
        "notes": notes,
    }


def _name_cell(r: dict) -> str:
    name = _esc(r["name"])
    addr = r.get("pool_address")
    if addr:
        return (f'<a href="{GT_POOL.format(addr=_esc(addr))}">{name}</a>'
                f'<br><span class="muted mono">{_esc(addr[:10])}…</span>')
    return name


def _checks_cell(r: dict) -> str:
    ch = r.get("checks") or {}
    if not ch:
        return "—"
    bits = []
    if ch.get("mint_authority_active"):
        bits.append('<span class="flag">MINT ACTIVE</span>')
    if ch.get("freeze_authority_active"):
        bits.append('<span class="flag">FREEZE ACTIVE</span>')
    share = ch.get("top10_share")
    if share is None:
        share = ch.get("cg_top10_share")
    if share is not None:
        bits.append(f"top10 {share:.0%}")
    if ch.get("gt_score") is not None:
        bits.append(f"GT {ch['gt_score']:.0f}")
    return " ".join(bits) or "checked"


def _top_table(rows: list[dict]) -> str:
    out = []
    for r in rows:
        flags = r.get("flags") or []
        badge = (" ".join(f'<span class="flag">{_esc(f)}</span>' for f in flags)
                 if flags else '<span class="clean">✓ clean</span>')
        out.append(
            f"<tr><td>{_name_cell(r)}</td><td class='score'>{r.get('score')}</td>"
            f"<td>{_price(r.get('price_usd'))}</td><td>{_pct(r.get('change_h24'))}</td>"
            f"<td>{_money(r.get('volume_h24'))}</td><td>{_money(r.get('liquidity_usd'))}</td>"
            f"<td>{badge}</td><td>{_checks_cell(r)}</td></tr>")
    return "\n".join(out)


def _notes_section(data: dict) -> str:
    payload = data.get("notes")
    if not payload or not payload.get("notes"):
        return ""
    items = []
    for n in payload["notes"]:
        cites = "".join(f'<div class="muted">source: {_esc(c)}</div>'
                        for c in (n.get("citations") or []))
        items.append(f"<p><strong>{_esc(n.get('name'))}</strong> — "
                     f"{_esc(n.get('text'))}</p>{cites}")
    meta = f"Mode: {_esc(payload.get('mode'))}"
    if payload.get("source_generated_at"):
        meta += f" · notes written {_esc(payload['source_generated_at'])}"
    if payload.get("source_scan_id"):
        meta += f" · source scan {_esc(payload['source_scan_id'])}"
    return f"""
<section>
<h2>🧠 Analyst notes</h2>
<div class="card">
<p class="muted">{meta}</p>
{''.join(items)}
</div>
</section>"""


def _report_section(data: dict) -> str:
    rep = data["report"]
    if rep["evaluations_total"] == 0:
        return f"""
<section>
<h2>📇 Report Card — the agent, graded</h2>
<div class="card">
<p><strong>Accumulating evidence.</strong> The live report card grades every
snapshot 24h and 72h later by re-pricing the exact pools. No snapshot has
matured yet, so there is nothing honest to grade — and this page will not
invent numbers.</p>
<ul>
<li>Snapshot entries archived: <strong>{data['snapshots_total']}</strong>
across <strong>{data['rounds']}</strong> scan round(s)</li>
<li>First snapshot: { _esc(data['first_snapshot_at']) }</li>
<li>First 24h reconciliation matures: <strong>{ _esc(data['first_24h_maturity']) } UTC</strong></li>
</ul>
<p class="muted">Until then, the replay backtest below is the only performance
evidence — and it is labelled as historical replay, not live track record.</p>
</div>
</section>"""
    rows = []
    for h in ("24", "72"):
        hz = rep["horizons"][h]
        for label, key in (("🚩 Flagged", "flagged"), ("Clean", "unflagged"),
                           (f"⭐ High score ≥{HIGH_SCORE} (clean)", "high_score")):
            st = hz[key]
            rows.append(
                f"<tr><td>{h}h · {label}</td><td>{st['n_ok']}</td>"
                f"<td>{st['n_vanished']}</td><td>{_pct(st['mean_return_pct'])}</td>"
                f"<td>{'—' if st['pct_down'] is None else format(st['pct_down'], '.0f') + '%'}</td></tr>")
    return f"""
<section>
<h2>📇 Report Card — the agent, graded</h2>
<div class="card">
<p>Every call the agent has made, re-priced and graded (one call per pool
per UTC day — the scan cycle never votes twice). In the flagged cohort a
vanished pool counts as a hit at −100% and is also disclosed in its own
column; in clean cohorts vanished pools are disclosed and excluded.</p>
<table><tr><th>Cohort</th><th>n priced</th><th>vanished</th><th>mean return</th><th>went down</th></tr>
{''.join(rows)}</table>
</div>
</section>"""


def _replay_section(data: dict) -> str:
    r = data["replay"]
    if not r:
        return ""
    s = r["summary"]

    def cell(v):
        return "—" if v is None else f"{v:+.1f}%"

    def down(v):
        return "—" if v is None else f"{v:.0f}%"

    return f"""
<section>
<h2>⏪ Replay Backtest <span class="tag">historical — not live track record</span></h2>
<div class="card">
<p>The production scoring engine, run on what the market looked like
<strong>{_esc(', '.join('-' + h + 'h' for h in (r.get('replay_instants_utc') or {})))}</strong>
ago (rebuilt from CoinGecko OHLCV history), graded against what prices did next.
{r.get('pairs_scored')} (pool, instant) pairs across {r['pools_scored']} pools
of {r['pools_attempted']} attempted.</p>
<table>
<tr><th>Cohort at replay</th><th>n (+24h)</th><th>mean +24h</th><th>went down</th><th>mean +72h</th></tr>
<tr><td>🚩 Flagged</td><td>{s['flagged_24h']['n']}</td><td>{cell(s['flagged_24h']['mean_pct'])}</td>
<td>{down(s['flagged_24h']['pct_down'])}</td><td>{cell(s['flagged_72h']['mean_pct'])}</td></tr>
<tr><td>Clean</td><td>{s['clean_24h']['n']}</td><td>{cell(s['clean_24h']['mean_pct'])}</td>
<td>{down(s['clean_24h']['pct_down'])}</td><td>{cell(s['clean_72h']['mean_pct'])}</td></tr>
</table>
<p class="muted">SOL over the same windows: +24h {cell(r['sol_forward_pct'].get('24'))} ·
+72h {cell(r['sol_forward_pct'].get('72'))}. Read this with its biases: the
replay universe is today's trending pools, so pools that rugged after being
flagged are missing (survivorship bias — replay understates the flags, which
is why the live report card above is the primary evidence); current reserve
is the liquidity proxy; transaction-based flags cannot fire on OHLCV data.
Full methodology in the repo README.</p>
</div>
</section>"""


def render_dashboard(data: dict) -> str:
    latest = data["latest"]
    # v4 leaderboard purity: the top board is pool candidates only
    # (they carry a token address and on-chain checks). Listed coins
    # from the market feed get their own labelled section — v3 let
    # unchecked market coins fill 10/10 of the "top" board.
    clean = [r for r in latest
             if not r.get("flags") and r.get("source") != "market"]
    listed = [r for r in latest
              if not r.get("flags") and r.get("source") == "market"]
    flagged = [r for r in latest if r.get("flags")]
    flagged.sort(key=lambda r: (-len(r["flags"]), -(r.get("score") or 0)))
    sol = next((r.get("sol_price_usd") for r in latest
                if r.get("sol_price_usd") is not None), None)
    scan_ts = latest[0]["ts"] if latest else "—"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TailScout — Solana Long-Tail Research Agent</title>
<style>
  body {{ background:#0b0e14; color:#e6e9ef; font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
         margin:0; padding:24px 16px 48px; }}
  .wrap {{ max-width:980px; margin:0 auto; }}
  h1 {{ font-size:28px; margin:0 0 4px; }} h2 {{ font-size:19px; margin:28px 0 10px; }}
  .muted {{ color:#8b93a5; font-size:13px; }}
  .chips {{ display:flex; flex-wrap:wrap; gap:8px; margin:14px 0 4px; }}
  .chip {{ background:#161b26; border:1px solid #232a3a; border-radius:999px; padding:5px 12px; font-size:13px; }}
  .card {{ background:#12161f; border:1px solid #232a3a; border-radius:12px; padding:16px 18px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13.5px; }}
  th, td {{ text-align:left; padding:7px 8px; border-bottom:1px solid #1e2534; vertical-align:top; }}
  th {{ color:#8b93a5; font-weight:600; }}
  .score {{ font-weight:700; }}
  .pos {{ color:#3fb96f; }} .neg {{ color:#e5534b; }}
  .flag {{ background:#3a1620; color:#ff8a94; border-radius:6px; padding:1px 6px; font-size:11.5px;
          display:inline-block; margin:1px 2px 1px 0; }}
  .clean {{ color:#3fb96f; font-size:12.5px; }}
  .tag {{ background:#2a2118; color:#e8b34b; border-radius:6px; padding:2px 8px; font-size:12px; }}
  .mono {{ font-family:ui-monospace,Menlo,Consolas,monospace; font-size:11px; }}
  a {{ color:#6ea8fe; }}
</style>
</head>
<body>
<div class="wrap">
<h1>🔭 TailScout</h1>
<p class="muted">A Solana long-tail research agent that scans, scores — and then
<strong>grades its own calls in public</strong>. Data: CoinGecko API. Research aid, not financial advice.</p>
<div class="chips">
  <span class="chip">Last scan: {_esc(scan_ts)} UTC</span>
  <span class="chip">Candidates: {len(latest)}</span>
  <span class="chip">🚩 Flagged: {len(flagged)}</span>
  <span class="chip">SOL: {_price(sol)}</span>
  <span class="chip">Snapshots archived: {data['snapshots_total']} · rounds: {data['rounds']}</span>
</div>

<section>
<h2>⭐ Top opportunities — unflagged pools only</h2>
<div class="card">
<table>
<tr><th>Pool / market</th><th>Score</th><th>Price</th><th>24h</th><th>Vol 24h</th><th>Liquidity</th><th>Risk</th><th>On-chain</th></tr>
{_top_table(clean[:10])}
</table>
<p class="muted">Flagged pools never appear on this board, whatever their
score — they live on the risk board below. Any risk flag caps the score
at {FLAG_SCORE_CAP}. Only pool candidates appear here: they carry a token
address and can pass on-chain verification.</p>
</div>
</section>

<section>
<h2>🪙 Listed coins — no pool checks</h2>
<div class="card">
<table>
<tr><th>Pool / market</th><th>Score</th><th>Price</th><th>24h</th><th>Vol 24h</th><th>Liquidity</th><th>Risk</th><th>On-chain</th></tr>
{_top_table(listed[:10])}
</table>
<p class="muted">Market-feed candidates: listed coin — no pool checks.
No Solana pool was scanned for these, so no on-chain verification ran;
"clean" here means no market-data flag fired, not verified safety.</p>
</div>
</section>

<section>
<h2>🚩 Risk board — flagged pools</h2>
<div class="card">
<table>
<tr><th>Pool / market</th><th>Score</th><th>Price</th><th>24h</th><th>Vol 24h</th><th>Liquidity</th><th>Flags</th><th>On-chain</th></tr>
{_top_table(flagged[:12])}
</table>
</div>
</section>

{_notes_section(data)}
{_report_section(data)}
{_replay_section(data)}

<p class="muted">Generated {_esc(data['generated_at'])} UTC by TailScout ·
<a href="https://github.com/luohaji595/tailscout">github.com/luohaji595/tailscout</a></p>
<p class="muted">Data: <a href="https://www.coingecko.com">CoinGecko</a> API ·
pool data via <a href="https://www.geckoterminal.com">GeckoTerminal</a> ·
on-chain checks via the public Solana JSON-RPC.
<strong>Scores and flags are TailScout's own model output — they are not
CoinGecko fields, ratings, or endorsements.</strong> Research aid, not
financial advice.</p>
</div>
</body>
</html>
"""


def _atomic_write(path: Path, text: str) -> None:
    """Write via a temp file + rename: a crashed or failed render must
    never leave a truncated/empty dashboard where the good one was
    (v2 overwrote docs/index.html with an empty page on API failure)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_dashboard(rt: Path, extra_paths: list[Path] | None = None) -> Path:
    data = build_dashboard_data(rt)
    html_text = render_dashboard(data)
    rt.mkdir(parents=True, exist_ok=True)
    main_path = rt / "dashboard.html"
    _atomic_write(main_path, html_text)
    for p in extra_paths or []:
        _atomic_write(p, html_text)
    return main_path
