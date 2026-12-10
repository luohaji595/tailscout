"""Public dashboard — one self-contained HTML file, no external assets.

Rendered from the runtime dir's real data only: the latest scan's frozen
snapshot, the report-card aggregates, and the replay backtest when it
exists. When the live report card has no matured samples yet, the
dashboard says so and shows exactly how much evidence has accumulated
and when the first 24h reconciliation lands — it never fills the space
with placeholder numbers.

v5 adds:
  - UTC-safe timestamp parsing (`_parse_ts`) and malformed snapshot filtering
  - Verified-pool prioritization on Top Opportunities (strictly pool-only)
  - Clickable CoinGecko, GeckoTerminal, Solscan, Jupiter & RugCheck links
  - Token-2022 extensions, Jupiter exit impact, RugCheck LP lock %, Solana Slot badge
  - Verifiable `🔍 Agent Tool Trace` section (`call_id`, `tool`, `source`)
  - Interactive Live Mint Inspector, table filter/search, `?demo=1` mode,
    and Solana Blink / Actions v2 Memo attestation preview (works via local
    `/api/inspect` OR directly from static GitHub Pages against public APIs)
"""

from __future__ import annotations

import html
import inspect
import json
import os
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import agent as agent_mod
from .archive import load_snapshots
from .model import _parse_ts
from .reportcard import build_report_data
from .scoring import FLAG_SCORE_CAP, HIGH_SCORE

GT_POOL = "https://www.geckoterminal.com/solana/pools/{addr}"
GT_TOKEN = "https://www.geckoterminal.com/solana/tokens/{addr}"
SOLSCAN_ACCOUNT = "https://solscan.io/account/{addr}"
SOLSCAN_TOKEN = "https://solscan.io/token/{addr}"
CG_COIN = "https://www.coingecko.com/en/coins/{cid}"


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


def _json_for_script(obj) -> str:
    """Serialize JSON safely for inline <script> (blocks </script> breakout)."""
    raw = json.dumps(obj, ensure_ascii=False, default=str)
    return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def latest_scan(snapshots: list[dict]) -> list[dict]:
    """Return all snapshot records from the most recent valid UTC timestamp."""
    parsed: list[tuple[datetime, dict]] = []
    for s in snapshots or []:
        if not isinstance(s, dict):
            continue
        dt = _parse_ts(s.get("ts"))
        if dt is not None:
            parsed.append((dt, s))
    if not parsed:
        return []
    newest = max(dt for dt, _ in parsed)
    return [s for dt, s in parsed if dt == newest]


def build_dashboard_data(rt: Path) -> dict:
    raw_snapshots = load_snapshots(rt)
    snapshots = [
        s for s in raw_snapshots
        if isinstance(s, dict) and _parse_ts(s.get("ts")) is not None
    ]
    latest = latest_scan(snapshots)
    latest.sort(key=lambda r: r.get("score") or 0, reverse=True)
    scan_ts = latest[0].get("ts") if latest else None
    scan_id = latest[0].get("scan_id") if latest else None
    load_kwargs: dict = {"latest_scan_ts": scan_ts}
    if "latest_scan_id" in inspect.signature(agent_mod.load_notes).parameters:
        load_kwargs["latest_scan_id"] = scan_id
    notes = agent_mod.load_notes(rt, **load_kwargs)
    rounds = len({s.get("scan_id") for s in snapshots if s.get("scan_id")})

    first_ts = None
    first_dt = None
    for s in snapshots:
        dt = _parse_ts(s.get("ts"))
        if dt is not None and (first_dt is None or dt < first_dt):
            first_dt = dt
            first_ts = s.get("ts")

    replay = None
    replay_path = rt / "replay-backtest.json"
    if replay_path.exists():
        try:
            replay = json.loads(replay_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            replay = None

    first_maturity = (
        (first_dt + timedelta(hours=24)).isoformat()
        if first_dt is not None else None
    )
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
    name = _esc(r.get("name", "—"))
    addr = r.get("pool_address")
    tok = r.get("token_address")
    cid = r.get("coin_id")
    q_addr = urllib.parse.quote(str(addr), safe="") if addr else ""
    q_tok = urllib.parse.quote(str(tok), safe="") if tok else ""
    q_cid = urllib.parse.quote(str(cid), safe="") if cid else ""

    if addr:
        title = (
            f'<a href="{GT_POOL.format(addr=_esc(q_addr))}" '
            f'target="_blank" rel="noopener">{name}</a>'
        )
    elif tok:
        title = (
            f'<a href="{GT_TOKEN.format(addr=_esc(q_tok))}" '
            f'target="_blank" rel="noopener">{name}</a>'
        )
    elif cid:
        title = (
            f'<a href="{CG_COIN.format(cid=_esc(q_cid))}" '
            f'target="_blank" rel="noopener">{name}</a>'
        )
    else:
        title = name

    links: list[str] = []
    if addr:
        links.append(
            f'<a class="pill" href="{GT_POOL.format(addr=_esc(q_addr))}" '
            f'target="_blank" rel="noopener">GT pool</a>'
        )
        links.append(
            f'<a class="pill" href="{SOLSCAN_ACCOUNT.format(addr=_esc(q_addr))}" '
            f'target="_blank" rel="noopener">Solscan pool</a>'
        )
    if tok:
        links.append(
            f'<a class="pill" href="{SOLSCAN_TOKEN.format(addr=_esc(q_tok))}" '
            f'target="_blank" rel="noopener">Solscan mint</a>'
        )
        links.append(
            f'<a class="pill" href="{GT_TOKEN.format(addr=_esc(q_tok))}" '
            f'target="_blank" rel="noopener">GT mint</a>'
        )
        links.append(
            f'<button type="button" class="mini-btn" data-mint="{_esc(tok)}" '
            f'onclick="inspectMint(this.dataset.mint)">Inspect</button>'
        )
    if cid:
        links.append(
            f'<a class="pill" href="{CG_COIN.format(cid=_esc(q_cid))}" '
            f'target="_blank" rel="noopener">CoinGecko</a>'
        )

    sub = f'<div class="cell-links">{" ".join(links)}</div>' if links else ""
    return f"{title}{sub}"


def _checks_cell(r: dict) -> str:
    ch = r.get("checks") or {}
    if not ch:
        return "—"
    bits: list[str] = []
    auth_src = ch.get("authority_source")
    if auth_src == "solana_rpc":
        bits.append('<span class="pill rpc">RPC</span>')
    elif auth_src == "coingecko_token_info":
        bits.append('<span class="pill cg">CG</span>')

    if ch.get("mint_authority_active") is True:
        bits.append('<span class="flag">MINT ACTIVE</span>')
    elif ch.get("mint_authority_active") is False:
        bits.append('<span class="ok-pill">mint renounced</span>')

    if ch.get("freeze_authority_active") is True:
        bits.append('<span class="flag">FREEZE ACTIVE</span>')
    elif ch.get("freeze_authority_active") is False:
        bits.append('<span class="ok-pill">freeze renounced</span>')

    if ch.get("token2022"):
        bits.append('<span class="tag">Token-2022</span>')
    for ext in (ch.get("extensions") or []):
        ext_s = _esc(ext)
        if ext in ("PermanentDelegate", "NonTransferable", "TransferHook", "PausableConfig"):
            bits.append(f'<span class="flag">{ext_s}</span>')
        else:
            bits.append(f'<span class="pill">{ext_s}</span>')

    share = ch.get("top10_share")
    if share is None:
        share = ch.get("cg_top10_share")
    if share is not None:
        bits.append(f"top10 {share:.0%}")
    if ch.get("gt_score") is not None:
        bits.append(f"GT {ch['gt_score']:.0f}")

    if ch.get("exit_checked"):
        if ch.get("exit_routable") is False:
            bits.append('<span class="flag">NO EXIT</span>')
        else:
            imp = ch.get("exit_price_impact_pct")
            ret = ch.get("roundtrip_retention_pct")
            if imp is not None:
                cls = "flag" if imp >= 25.0 else "ok-pill"
                bits.append(f'<span class="{cls}">exit {imp:.1f}% imp</span>')
            if ret is not None:
                bits.append(f"ret {ret:.0f}%")

    if ch.get("lp_locked_pct") is not None:
        bits.append(f"LP lock {ch['lp_locked_pct']:.1f}%")
    if ch.get("rugcheck_score") is not None:
        bits.append(f"RC {ch['rugcheck_score']:.0f}")
    for rk in (ch.get("rugcheck_risks") or [])[:2]:
        if isinstance(rk, dict) and rk.get("name"):
            lvl = str(rk.get("level") or "").lower()
            cls = "flag" if lvl == "danger" else "tag"
            bits.append(f'<span class="{cls}">{_esc(rk["name"])}</span>')

    if ch.get("slot") is not None:
        bits.append(f'<span class="muted mono">slot #{_esc(ch["slot"])}</span>')

    return " ".join(bits) or "checked"


def _top_table(rows: list[dict]) -> str:
    out = []
    for r in rows:
        flags = r.get("flags") or []
        ch = r.get("checks") or {}
        verified = "1" if ch.get("authority_source") else "0"
        flagged_attr = "1" if flags else "0"
        badge = (
            " ".join(f'<span class="flag">{_esc(f)}</span>' for f in flags)
            if flags else '<span class="clean">✓ clean</span>'
        )
        out.append(
            f'<tr data-row="1" data-flags="{flagged_attr}" data-verified="{verified}">'
            f"<td>{_name_cell(r)}</td><td class='score num'>{_esc(r.get('score'))}</td>"
            f"<td class='num'>{_price(r.get('price_usd'))}</td><td class='num'>{_pct(r.get('change_h24'))}</td>"
            f"<td class='num'>{_money(r.get('volume_h24'))}</td><td class='num'>{_money(r.get('liquidity_usd'))}</td>"
            f"<td>{badge}</td><td>{_checks_cell(r)}</td></tr>"
        )
    return "\n".join(out)


def _notes_section(data: dict) -> str:
    payload = data.get("notes")
    if not payload or not payload.get("notes"):
        return ""
    items = []
    for n in payload["notes"]:
        cites = "".join(
            f'<div class="muted">source: {_esc(c)}</div>'
            for c in (n.get("citations") or [])
        )
        items.append(
            f"<p><strong>{_esc(n.get('name'))}</strong> — "
            f"{_esc(n.get('text'))}</p>{cites}"
        )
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


def _trace_section(data: dict) -> str:
    payload = data.get("notes") or {}
    trace = payload.get("trace") or []
    if not trace:
        return ""
    rows = []
    for t in trace:
        if not isinstance(t, dict):
            continue
        cid = _esc(t.get("call_id", "—"))
        tool = _esc(t.get("tool", "—"))
        src = _esc(t.get("source", "—"))
        args_s = _esc(json.dumps(t.get("args") or {}, ensure_ascii=False))
        status = '<span class="clean">✓ ok</span>' if t.get("ok", True) else '<span class="flag">error</span>'
        rows.append(
            f"<tr><td class='mono'>{cid}</td><td class='mono'>{tool}</td>"
            f"<td>{src}</td><td class='mono'>{args_s}</td><td>{status}</td></tr>"
        )
    if not rows:
        return ""
    return f"""
<section id="agent-trace">
<h2>🔍 Agent Tool Trace</h2>
<div class="card">
<p class="muted">Verifiable tool-call receipts executed by the TailScout agent during this scan.</p>
<div class="table-wrap">
<table>
<tr><th>Call ID</th><th>Tool</th><th>Source</th><th>Arguments</th><th>Status</th></tr>
{''.join(rows)}
</table>
</div>
</div>
</section>"""


def _report_section(data: dict) -> str:
    rep = data.get("report") or {"evaluations_total": 0}
    if rep.get("evaluations_total", 0) == 0:
        return f"""
<section>
<h2>📇 Report Card — the agent, graded</h2>
<div class="card">
<p><strong>Accumulating evidence.</strong> The live report card grades every
snapshot 24h and 72h later by re-pricing the exact pools. No snapshot has
matured yet, so there is nothing honest to grade — and this page will not
invent numbers.</p>
<ul>
<li>Snapshot entries archived: <strong>{_esc(data.get('snapshots_total', 0))}</strong>
across <strong>{_esc(data.get('rounds', 0))}</strong> scan round(s)</li>
<li>First snapshot: {_esc(data.get('first_snapshot_at'))}</li>
<li>First 24h reconciliation matures: <strong>{_esc(data.get('first_24h_maturity'))} UTC</strong></li>
</ul>
<p class="muted">Until then, the replay backtest below is the only performance
evidence — and it is labelled as historical replay, not live track record.</p>
</div>
</section>"""
    rows = []
    for h in ("24", "72"):
        hz = (rep.get("horizons") or {}).get(h) or {}
        for label, key in (
            ("🚩 Flagged", "flagged"),
            ("Clean", "unflagged"),
            (f"⭐ High score ≥{HIGH_SCORE} (clean)", "high_score"),
        ):
            st = hz.get(key) or {}
            excess = st.get("excess_vs_sol_pct")
            sol_mean = st.get("sol_mean_return_pct")
            if sol_mean is None:
                sol_mean = hz.get("sol_mean_return_pct")
            vs_sol = "—"
            if key == "high_score" and excess is not None:
                vs_sol = f"{_pct(excess)} (SOL {_pct(sol_mean)})"
            elif sol_mean is not None:
                vs_sol = f"SOL {_pct(sol_mean)}"
            pct_down = st.get("pct_down")
            rows.append(
                f"<tr><td>{h}h · {label}</td><td>{_esc(st.get('n_ok', 0))}</td>"
                f"<td>{_esc(st.get('n_vanished', 0))}</td><td>{_pct(st.get('mean_return_pct'))}</td>"
                f"<td>{'—' if pct_down is None else format(pct_down, '.0f') + '%'}</td>"
                f"<td>{vs_sol}</td></tr>"
            )
    return f"""
<section>
<h2>📇 Report Card — the agent, graded</h2>
<div class="card">
<p>Every call the agent has made, re-priced and graded (one call per pool
per UTC day — the scan cycle never votes twice). In the flagged cohort a
vanished pool counts as a hit at −100% and is also disclosed in its own
column; in clean cohorts vanished pools are disclosed and excluded.</p>
<div class="table-wrap">
<table><tr><th>Cohort</th><th>n priced</th><th>vanished</th><th>mean return</th><th>went down</th><th>vs SOL</th></tr>
{''.join(rows)}</table>
</div>
</div>
</section>"""


def _replay_section(data: dict) -> str:
    r = data.get("replay")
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
{_esc(r.get('pairs_scored'))} (pool, instant) pairs across {_esc(r.get('pools_scored'))} pools
of {_esc(r.get('pools_attempted'))} attempted.</p>
<div class="table-wrap">
<table>
<tr><th>Cohort at replay</th><th>n (+24h)</th><th>mean +24h</th><th>went down</th><th>mean +72h</th></tr>
<tr><td>🚩 Flagged</td><td>{_esc(s['flagged_24h']['n'])}</td><td>{cell(s['flagged_24h']['mean_pct'])}</td>
<td>{down(s['flagged_24h']['pct_down'])}</td><td>{cell(s['flagged_72h']['mean_pct'])}</td></tr>
<tr><td>Clean</td><td>{_esc(s['clean_24h']['n'])}</td><td>{cell(s['clean_24h']['mean_pct'])}</td>
<td>{down(s['clean_24h']['pct_down'])}</td><td>{cell(s['clean_72h']['mean_pct'])}</td></tr>
</table>
</div>
<p class="muted">SOL over the same windows: +24h {cell((r.get('sol_forward_pct') or {}).get('24'))} ·
+72h {cell((r.get('sol_forward_pct') or {}).get('72'))}. Read this with its biases: the
replay universe is today's trending pools, so pools that rugged after being
flagged are missing (survivorship bias — replay understates the flags, which
is why the live report card above is the primary evidence); current reserve
is the liquidity proxy; transaction-based flags cannot fire on OHLCV data.
Full methodology in the repo README.</p>
</div>
</section>"""


def _interactive_inspector_section(latest: list[dict]) -> str:
    sample_mints = []
    seen = set()
    for r in latest:
        tok = r.get("token_address")
        if tok and tok not in seen:
            seen.add(tok)
            sample_mints.append({
                "mint": tok,
                "name": r.get("name") or tok,
                "score": r.get("score"),
                "flags": r.get("flags") or [],
                "checks": r.get("checks") or {},
            })
        if len(sample_mints) >= 6:
            break

    quick_btns = "".join(
        f'<button type="button" class="mini-btn" data-mint="{_esc(m["mint"])}" '
        f'onclick="inspectMint(this.dataset.mint)">{_esc(str(m["name"])[:22])}</button>'
        for m in sample_mints
    )
    default_mint = _esc(sample_mints[0]["mint"]) if sample_mints else "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
    embedded_json = _json_for_script(sample_mints)

    return f"""
<section id="inspector">
<h2>🔬 Live Mint Inspector &amp; Solana Blink Preview</h2>
<div class="card">
<div id="demo-banner" class="demo-banner" style="display:none;">
  <strong>Demo Preview Mode (<code>?demo=1</code>):</strong> Inspecting embedded fixture snapshots offline, or click <em>Inspect Live</em> to query public Solana RPC, GeckoTerminal, Jupiter &amp; RugCheck directly from your browser.
</div>
<p class="muted">Paste any Solana token mint to verify SPL / Token-2022 mint bytes, authorities, Token-2022 TLV extensions, Jupiter exitability, RugCheck LP lock status, and preview its risk-gated Solana Blink (Actions v2 Memo attestation). Works via local <code>/api/inspect</code> or directly on static GitHub Pages.</p>
<div class="inspector-controls">
  <input id="mint-input" type="text" value="{default_mint}" placeholder="Enter Solana mint address (base58)..." aria-label="Solana token mint address">
  <input id="payer-input" type="text" placeholder="Optional fee-payer pubkey for Memo v2 tx..." aria-label="Optional Solana fee payer pubkey">
  <button type="button" class="btn-primary" onclick="inspectMint()">Inspect Mint</button>
  <button type="button" class="btn-secondary" onclick="previewBlinkMemo()">Build Blink Memo Tx</button>
</div>
<div class="quick-picks">
  <span class="muted">Quick picks:</span> {quick_btns}
  <button type="button" class="mini-btn" data-mint="So11111111111111111111111111111111111111112" onclick="inspectMint(this.dataset.mint)">WSOL</button>
  <button type="button" class="mini-btn" data-mint="JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN" onclick="inspectMint(this.dataset.mint)">JUP</button>
</div>
<div id="inspector-status" class="muted" style="margin-top:10px;"></div>
<div id="inspector-grid" class="inspector-grid" style="display:none;">
  <div id="inspector-audit" class="subcard"></div>
  <div id="inspector-blink" class="subcard"></div>
</div>
</div>
</section>
<script>
(function() {{
  const DEMO_SNAPSHOTS = {embedded_json};
  const SOLANA_RPC = "https://api.mainnet-beta.solana.com";
  const GT_BASE = "https://api.geckoterminal.com/api/v2";
  const JUP_QUOTE = "https://lite-api.jup.ag/swap/v1/quote";
  const RUGCHECK_BASE = "https://api.rugcheck.xyz/v1";
  const WSOL = "So11111111111111111111111111111111111111112";
  const TOKEN_PROG = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
  const TOKEN2022_PROG = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb";
  const EXT_NAMES = {{
    1:"TransferFeeConfig", 3:"MintCloseAuthority", 4:"ConfidentialTransferMint",
    6:"DefaultAccountState", 7:"ImmutableOwner", 8:"MemoTransfer", 9:"NonTransferable",
    10:"InterestBearingConfig", 11:"CpiGuard", 12:"PermanentDelegate",
    14:"TransferHook", 18:"MetadataPointer", 19:"TokenMetadata", 26:"PausableConfig"
  }};
  let activeFilter = "all";
  let lastAudit = null;

  function escHtml(v) {{
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }}

  function applyFilters() {{
    const qEl = document.getElementById("table-filter");
    const q = (qEl ? qEl.value : "").trim().toLowerCase();
    const rows = document.querySelectorAll('tr[data-row="1"]');
    let shown = 0;
    rows.forEach((tr) => {{
      const txt = (tr.textContent || "").toLowerCase();
      const isFlagged = tr.getAttribute("data-flags") === "1";
      const isVerified = tr.getAttribute("data-verified") === "1";
      let ok = !q || txt.includes(q);
      if (ok && activeFilter === "verified") ok = isVerified;
      if (ok && activeFilter === "clean") ok = !isFlagged;
      if (ok && activeFilter === "flagged") ok = isFlagged;
      tr.style.display = ok ? "" : "none";
      if (ok) shown++;
    }});
    const cnt = document.getElementById("filter-count");
    if (cnt) cnt.textContent = "Showing " + shown + " / " + rows.length + " rows";
  }}

  window.setTableFilterMode = function(mode, btn) {{
    activeFilter = mode;
    document.querySelectorAll(".filter-pill").forEach((b) => b.classList.remove("active"));
    if (btn) btn.classList.add("active");
    applyFilters();
  }};

  function parseMintB64(b64, owner) {{
    const out = {{
      program: owner, token2022: owner === TOKEN2022_PROG, valid_mint: false,
      mint_authority_active: null, freeze_authority_active: null, decimals: null,
      supply_raw: null, extensions: []
    }};
    if ((owner !== TOKEN_PROG && owner !== TOKEN2022_PROG) || !b64) return out;
    const bin = atob(b64);
    if (bin.length < 82) return out;
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const dv = new DataView(bytes.buffer);
    const mintTag = dv.getUint32(0, true);
    const initByte = bytes[45];
    const freezeTag = dv.getUint32(46, true);
    if (initByte !== 1 || (mintTag !== 0 && mintTag !== 1) || (freezeTag !== 0 && freezeTag !== 1)) return out;
    out.valid_mint = true;
    out.mint_authority_active = mintTag === 1;
    out.supply_raw = Number(dv.getBigUint64(36, true));
    out.decimals = bytes[44];
    out.freeze_authority_active = freezeTag === 1;
    if (out.token2022 && bytes.length > 165 && bytes[165] === 1) {{
      let off = 166;
      while (off + 4 <= bytes.length) {{
        const extType = dv.getUint16(off, true);
        const extLen = dv.getUint16(off + 2, true);
        if (extType === 0 && extLen === 0) break;
        if (extLen > bytes.length - (off + 4)) break;
        out.extensions.push(EXT_NAMES[extType] || ("Extension#" + extType));
        off += 4 + extLen;
      }}
    }}
    return out;
  }}

  function mapAuthWord(val) {{
    if (val === null || val === undefined) return null;
    if (typeof val === "boolean") return val;
    const s = String(val).trim().toLowerCase();
    if (!s || s === "unknown" || s === "null" || s === "none" || s === "n/a" || s === "na") return null;
    if (s === "no" || s === "false" || s === "0") return false;
    return true;
  }}

  async function browserDirectInspect(mint) {{
    const rpcReq = (method, params) => fetch(SOLANA_RPC, {{
      method: "POST",
      headers: {{"content-type": "application/json"}},
      body: JSON.stringify({{jsonrpc: "2.0", id: 1, method, params}})
    }}).then((r) => {{
      if (!r.ok) throw new Error("RPC HTTP " + r.status);
      return r.json();
    }});

    const [accRes, infoRes, poolsRes, rugRes] = await Promise.allSettled([
      rpcReq("getAccountInfo", [mint, {{encoding: "base64"}}]),
      fetch(GT_BASE + "/networks/solana/tokens/" + encodeURIComponent(mint) + "/info").then((r) => r.ok ? r.json() : null),
      fetch(GT_BASE + "/networks/solana/tokens/" + encodeURIComponent(mint) + "/pools?page=1").then((r) => r.ok ? r.json() : null),
      fetch(RUGCHECK_BASE + "/tokens/" + encodeURIComponent(mint) + "/report/summary").then((r) => r.ok ? r.json() : null),
    ]);

    const errors = [];
    let mintParsed = {{valid_mint: false, mint_authority_active: null, freeze_authority_active: null, extensions: [], token2022: false, supply_raw: null}};
    let slot = null;
    let top10Share = null;
    if (accRes.status === "fulfilled" && accRes.value && accRes.value.result) {{
      slot = (accRes.value.result.context || {{}}).slot ?? null;
      const val = accRes.value.result.value;
      if (val && val.data && val.data[0]) mintParsed = parseMintB64(val.data[0], val.owner || "");
    }} else if (accRes.status === "rejected") {{
      errors.push("Solana RPC unavailable: " + String(accRes.reason));
    }}
    if (mintParsed.valid_mint && mintParsed.supply_raw) {{
      try {{
        const lg = await rpcReq("getTokenLargestAccounts", [mint]);
        const accs = (lg && lg.result && Array.isArray(lg.result.value)) ? lg.result.value : [];
        let sumTop10 = 0;
        accs.slice(0, 10).forEach((a) => {{ sumTop10 += Number(a.amount || 0); }});
        if (accs.length) top10Share = Math.round((sumTop10 / mintParsed.supply_raw) * 10000) / 10000;
      }} catch (_e) {{}}
    }}

    const infoAttrs = (infoRes.status === "fulfilled" && infoRes.value && infoRes.value.data) ? (infoRes.value.data.attributes || {{}}) : {{}};
    const pools = (poolsRes.status === "fulfilled" && poolsRes.value && Array.isArray(poolsRes.value.data)) ? poolsRes.value.data : [];
    const rug = (rugRes.status === "fulfilled" && rugRes.value) ? rugRes.value : {{}};

    const cgMint = mapAuthWord(infoAttrs.mint_authority);
    const cgFreeze = mapAuthWord(infoAttrs.freeze_authority);
    const cgTop10Raw = infoAttrs.holders && infoAttrs.holders.distribution_percentage ? infoAttrs.holders.distribution_percentage.top_10 : null;
    const cgTop10 = (cgTop10Raw != null && isFinite(Number(cgTop10Raw))) ? Math.round((Number(cgTop10Raw) / 100) * 10000) / 10000 : null;
    const finalMintAuth = mintParsed.mint_authority_active !== null ? mintParsed.mint_authority_active : cgMint;
    const finalFreezeAuth = mintParsed.freeze_authority_active !== null ? mintParsed.freeze_authority_active : cgFreeze;
    const finalTop10 = top10Share !== null ? top10Share : cgTop10;
    const isHoneypot = ["yes", "true", "1"].includes(String(infoAttrs.is_honeypot || "").trim().toLowerCase());

    let jup = {{exit_checked: false, exit_routable: null, exit_price_impact_pct: null, roundtrip_retention_pct: null}};
    if (mint !== WSOL) {{
      try {{
        const buyR = await fetch(JUP_QUOTE + "?inputMint=" + WSOL + "&outputMint=" + encodeURIComponent(mint) + "&amount=100000000&slippageBps=500");
        if (buyR.status === 400 || buyR.status === 404) {{
          jup.exit_checked = true; jup.exit_routable = false;
        }} else if (buyR.ok) {{
          const bq = await buyR.json();
          const outAmt = Number(bq.outAmount || 0);
          if (outAmt > 0) {{
            const sellR = await fetch(JUP_QUOTE + "?inputMint=" + encodeURIComponent(mint) + "&outputMint=" + WSOL + "&amount=" + outAmt + "&slippageBps=500");
            if (sellR.status === 400 || sellR.status === 404) {{
              jup.exit_checked = true; jup.exit_routable = false;
            }} else if (sellR.ok) {{
              const sq = await sellR.json();
              const back = Number(sq.outAmount || 0);
              jup.exit_checked = true;
              jup.exit_routable = back > 0;
              if (sq.priceImpactPct != null) {{
                const rawImp = Math.abs(Number(sq.priceImpactPct));
                jup.exit_price_impact_pct = Math.round((rawImp <= 1 ? rawImp * 100 : rawImp) * 100) / 100;
              }}
              if (back > 0) jup.roundtrip_retention_pct = Math.round((back / 100000000) * 10000) / 100;
            }}
          }}
        }}
      }} catch (_e) {{}}
    }}

    const flags = [];
    if (finalMintAuth) flags.push("MINT_AUTHORITY_ACTIVE");
    if (finalFreezeAuth) flags.push("FREEZE_AUTHORITY_ACTIVE");
    if (finalTop10 !== null && finalTop10 >= 0.50) flags.push("HOLDER_CONCENTRATION");
    if (isHoneypot) flags.push("HONEYPOT_SUSPECT");
    if (mintParsed.extensions.includes("PermanentDelegate")) flags.push("PERMANENT_DELEGATE");
    if (mintParsed.extensions.includes("NonTransferable")) flags.push("NON_TRANSFERABLE");
    if (mintParsed.extensions.includes("TransferHook")) flags.push("TRANSFER_HOOK");
    if (jup.exit_checked && jup.exit_routable === false) flags.push("NO_EXIT_ROUTE");
    if (jup.exit_price_impact_pct != null && jup.exit_price_impact_pct >= 25) flags.push("SEVERE_EXIT_SLIPPAGE");

    const topPool = pools[0] && pools[0].attributes ? pools[0].attributes : null;
    const authSrc = mintParsed.valid_mint ? "solana_rpc" : ((cgMint !== null || cgFreeze !== null || cgTop10 !== null) ? "coingecko_token_info" : null);
    return {{
      mint_address: mint,
      name: infoAttrs.name || (topPool ? topPool.name : mint),
      symbol: infoAttrs.symbol || "",
      data_mode: "browser_public_direct",
      slot: slot,
      authority_source: authSrc,
      flag_codes: flags,
      checks: Object.assign({{}}, mintParsed, jup, {{
        mint_authority_active: finalMintAuth,
        freeze_authority_active: finalFreezeAuth,
        top10_share: finalTop10,
        cg_top10_share: cgTop10,
        gt_score: infoAttrs.gt_score ?? null,
        lp_locked_pct: rug.lpLockedPct ?? null,
        rugcheck_score: rug.score_normalised ?? rug.score ?? null,
        slot: slot,
        errors: errors,
      }}),
      top_pool: topPool,
    }};
  }}

  window.copyTextFeedback = async function(text, btn) {{
    try {{
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        await navigator.clipboard.writeText(text);
      }} else {{
        const ta = document.createElement("textarea");
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
      }}
      if (btn) {{
        const prev = btn.textContent;
        btn.textContent = "Copied!";
        setTimeout(() => {{ btn.textContent = prev; }}, 1400);
      }}
    }} catch (_e) {{}}
  }};

  function renderInspector(audit) {{
    lastAudit = audit;
    const grid = document.getElementById("inspector-grid");
    const auditEl = document.getElementById("inspector-audit");
    const blinkEl = document.getElementById("inspector-blink");
    if (!grid || !auditEl || !blinkEl) return;
    grid.style.display = "grid";

    const ch = audit.checks || {{}};
    const flags = audit.flag_codes || [];
    const mint = audit.mint_address;
    const authLabel = (v) => v === true ? '<span class="flag">ACTIVE</span>' : (v === false ? '<span class="ok-pill">renounced</span>' : '<span class="muted">unknown</span>');
    const exts = (ch.extensions && ch.extensions.length) ? ch.extensions.map((e) => '<span class="tag">' + escHtml(e) + '</span>').join(" ") : "none";
    const shareVal = ch.top10_share != null ? ch.top10_share : ch.cg_top10_share;
    const shareTxt = shareVal != null ? (Math.round(shareVal * 1000) / 10 + '%') : '—';
    const exitTxt = ch.exit_checked
      ? (ch.exit_routable === false ? '<span class="flag">NO EXIT ROUTE</span>' : ('Routable · impact ' + escHtml(ch.exit_price_impact_pct ?? "—") + '% · retention ' + escHtml(ch.roundtrip_retention_pct ?? "—") + '%'))
      : '<span class="muted">not checked / WSOL</span>';
    const flagHtml = flags.length ? flags.map((f) => '<span class="flag">' + escHtml(f) + '</span>').join(" ") : '<span class="clean">✓ CLEAN</span>';

    auditEl.innerHTML =
      '<h3>' + escHtml(audit.name || mint) + '</h3>' +
      '<div class="muted mono">' + escHtml(mint) + '</div>' +
      '<p style="margin:8px 0;">' + flagHtml + '</p>' +
      '<ul class="compact-list">' +
      '<li><strong>Mode:</strong> ' + escHtml(audit.data_mode || "live") + (audit.slot != null ? (' · <strong>Slot #' + escHtml(audit.slot) + '</strong>') : '') + '</li>' +
      '<li><strong>Authority source:</strong> ' + escHtml(audit.authority_source || "unavailable") + '</li>' +
      '<li><strong>Mint / Freeze:</strong> ' + authLabel(ch.mint_authority_active) + ' / ' + authLabel(ch.freeze_authority_active) + '</li>' +
      '<li><strong>Top-10 holder share:</strong> ' + escHtml(shareTxt) + '</li>' +
      '<li><strong>Token-2022:</strong> ' + (ch.token2022 ? 'Yes' : 'No') + ' · extensions: ' + exts + '</li>' +
      '<li><strong>Jupiter Exit (0.1 SOL):</strong> ' + exitTxt + '</li>' +
      '<li><strong>RugCheck LP Lock / Score:</strong> ' + escHtml(ch.lp_locked_pct != null ? (ch.lp_locked_pct + '%') : '—') + ' / ' + escHtml(ch.rugcheck_score ?? '—') + '</li>' +
      '</ul>' +
      '<div class="cell-links">' +
      '<a class="pill" href="https://solscan.io/token/' + escHtml(encodeURIComponent(mint)) + '" target="_blank" rel="noopener">Solscan</a> ' +
      '<a class="pill" href="https://www.geckoterminal.com/solana/tokens/' + escHtml(encodeURIComponent(mint)) + '" target="_blank" rel="noopener">GeckoTerminal</a> ' +
      '<a class="pill" href="https://rugcheck.xyz/tokens/' + escHtml(encodeURIComponent(mint)) + '" target="_blank" rel="noopener">RugCheck</a> ' +
      '<a class="pill" href="https://jup.ag/swap/SOL-' + escHtml(encodeURIComponent(mint)) + '" target="_blank" rel="noopener">Jupiter Swap</a>' +
      '</div>';

    const memoText = ("tailscout:v5:" + mint + ":score=" + (audit.score ?? "na") + ":flags=" + (flags.length ? flags.join(",") : "CLEAN") + ":slot=" + (audit.slot ?? "latest")).slice(0, 220);
    const gateLabel = flags.length ? ('⚠ Anchor Risk Receipt (' + flags.length + ' flags)') : '✓ Anchor Clean Audit';
    const originBase = (window.location.protocol === "http:" || window.location.protocol === "https:") ? window.location.origin : "http://127.0.0.1:8787";
    const actionEndpoint = originBase + "/api/actions/attest?mint=" + encodeURIComponent(mint);
    const blinkShareUrl = "https://dial.to/?action=" + encodeURIComponent("solana-action:" + actionEndpoint);
    const actionPayload = audit.blink_action || {{
      type: "action",
      title: "TailScout Audit · " + (audit.name || mint),
      description: "Status: " + (flags.length ? "HIGH RISK — FLAGGED" : "CLEAN — VERIFIED") + ". Sign an unsigned Memo v2 transaction to anchor this receipt on Solana.",
      label: gateLabel,
      risk_gate: {{ mint: mint, score: audit.score ?? null, flags: flags, safe_to_swap_default: flags.length === 0 }},
      links: {{ actions: [{{ type: "transaction", label: gateLabel, href: "/api/actions/attest?mint=" + mint }}] }}
    }};
    const actionJsonStr = JSON.stringify(actionPayload, null, 2);
    blinkEl.innerHTML =
      '<h3>⚡ Solana Blink / Actions v2 Preview</h3>' +
      '<p><strong>' + escHtml(actionPayload.title) + '</strong></p>' +
      '<p class="muted">' + escHtml(actionPayload.description) + '</p>' +
      '<div class="blink-url-row">' +
      '<input id="blink-share-url" type="text" readonly value="' + escHtml(blinkShareUrl) + '" aria-label="Solana Blink Action URL">' +
      '<button type="button" id="copy-blink-btn" class="mini-btn">Copy Blink URL</button>' +
      '<button type="button" id="copy-action-json-btn" class="mini-btn">Copy Action JSON</button>' +
      '<button type="button" id="copy-memo-btn" class="mini-btn">Copy Memo</button>' +
      '</div>' +
      '<div class="mono memo-box">Memo v2: ' + escHtml(memoText) + '</div>' +
      '<pre id="blink-json-pre" class="mono code-box">' + escHtml(actionJsonStr) + '</pre>';

    const btnUrl = document.getElementById("copy-blink-btn");
    const btnJson = document.getElementById("copy-action-json-btn");
    const btnMemo = document.getElementById("copy-memo-btn");
    if (btnUrl) btnUrl.onclick = () => window.copyTextFeedback(blinkShareUrl, btnUrl);
    if (btnJson) btnJson.onclick = () => window.copyTextFeedback(document.getElementById("blink-json-pre")?.textContent || actionJsonStr, btnJson);
    if (btnMemo) btnMemo.onclick = () => window.copyTextFeedback(memoText, btnMemo);
  }}

  window.inspectMint = async function(explicitMint) {{
    const input = document.getElementById("mint-input");
    const status = document.getElementById("inspector-status");
    if (explicitMint && input) input.value = explicitMint;
    const mint = (explicitMint || (input ? input.value : "") || "").trim();
    if (!mint) return;
    if (status) status.textContent = "Inspecting " + mint + "...";

    const isDemo = new URLSearchParams(window.location.search).get("demo") === "1";
    if (isDemo && !explicitMint) {{
      const match = DEMO_SNAPSHOTS.find((m) => m.mint === mint);
      if (match) {{
        renderInspector({{
          mint_address: match.mint, name: match.name, score: match.score,
          data_mode: "demo_fixture (?demo=1)", slot: (match.checks || {{}}).slot ?? null,
          authority_source: (match.checks || {{}}).authority_source ?? null,
          flag_codes: match.flags || [], checks: match.checks || {{}}
        }});
        if (status) status.textContent = "Loaded embedded fixture audit for " + mint + ".";
        return;
      }}
    }}

    if (window.location.protocol === "http:" || window.location.protocol === "https:") {{
      try {{
        const url = "/api/inspect?mint=" + encodeURIComponent(mint) + (isDemo ? "&demo=1" : "");
        const res = await fetch(url);
        const ct = res.headers.get("content-type") || "";
        if (res.ok && ct.includes("application/json")) {{
          const data = await res.json();
          renderInspector(data);
          if (status) status.textContent = "Live audit loaded from TailScout server (" + (data.data_mode || "live") + ").";
          return;
        }}
      }} catch (_e) {{}}
    }}

    try {{
      const data = await browserDirectInspect(mint);
      renderInspector(data);
      if (status) status.textContent = "Live browser audit loaded directly from Solana RPC, GeckoTerminal, Jupiter & RugCheck.";
    }} catch (err) {{
      if (status) status.textContent = "Inspect error: " + String(err);
    }}
  }};

  window.previewBlinkMemo = async function() {{
    const mint = (document.getElementById("mint-input")?.value || "").trim();
    const payer = (document.getElementById("payer-input")?.value || "").trim() || "11111111111111111111111111111111";
    const status = document.getElementById("inspector-status");
    const pre = document.getElementById("blink-json-pre");
    if (!mint) return;
    if (!lastAudit || lastAudit.mint_address !== mint) {{
      await window.inspectMint(mint);
    }}
    if (window.location.protocol === "http:" || window.location.protocol === "https:") {{
      try {{
        const res = await fetch("/api/actions/attest?mint=" + encodeURIComponent(mint), {{
          method: "POST",
          headers: {{"content-type": "application/json"}},
          body: JSON.stringify({{account: payer}})
        }});
        if (res.ok) {{
          const txData = await res.json();
          if (pre) pre.textContent = JSON.stringify(txData, null, 2);
          if (status) status.textContent = "Unsigned Memo v2 transaction built via /api/actions/attest.";
          return;
        }}
      }} catch (_e) {{}}
    }}
    if (status) status.textContent = "Static page mode: Memo v2 tx signing requires `tailscout serve` or `tailscout blink <mint> --post --payer <pubkey>`.";
  }};

  document.addEventListener("DOMContentLoaded", () => {{
    const qEl = document.getElementById("table-filter");
    if (qEl) qEl.addEventListener("input", applyFilters);
    const params = new URLSearchParams(window.location.search);
    if (params.get("demo") === "1") {{
      const banner = document.getElementById("demo-banner");
      if (banner) banner.style.display = "block";
      if (DEMO_SNAPSHOTS.length) {{
        const m = DEMO_SNAPSHOTS[0];
        renderInspector({{
          mint_address: m.mint, name: m.name, score: m.score,
          data_mode: "demo_fixture (?demo=1)", slot: (m.checks || {{}}).slot ?? null,
          authority_source: (m.checks || {{}}).authority_source ?? null,
          flag_codes: m.flags || [], checks: m.checks || {{}}
        }});
      }}
    }}
    applyFilters();
  }});
}})();
</script>"""


def render_dashboard(data: dict) -> str:
    latest = data.get("latest") or []
    # v4/v5 leaderboard purity: Top opportunities is strictly pool-only
    # and prioritizes verified pools (checks.authority_source present).
    clean = [
        r for r in latest
        if not r.get("flags") and r.get("source") != "market"
    ]
    clean.sort(
        key=lambda r: (
            1 if (r.get("checks") or {}).get("authority_source") else 0,
            r.get("score") or 0,
        ),
        reverse=True,
    )
    listed = [
        r for r in latest
        if not r.get("flags") and r.get("source") == "market"
    ]
    flagged = [r for r in latest if r.get("flags")]
    flagged.sort(key=lambda r: (-len(r.get("flags") or []), -(r.get("score") or 0)))

    sol = next(
        (r.get("sol_price_usd") for r in latest if r.get("sol_price_usd") is not None),
        data.get("sol_usd"),
    )
    slots = [
        (r.get("checks") or {}).get("slot")
        for r in latest
        if (r.get("checks") or {}).get("slot") is not None
    ]
    max_slot = max(slots) if slots else None
    scan_ts = latest[0].get("ts", "—") if latest else "—"
    slot_chip = f'<span class="chip">Solana Slot: #{_esc(max_slot)}</span>' if max_slot is not None else ""
    demo_chip = '<span class="chip tag">Demo Fixture</span>' if (data.get("demo_fallback") or (latest and all(r.get("demo") for r in latest))) else ""
    listed_section = f"""
<section>
<h2>🪙 Listed coins — no pool checks</h2>
<div class="card">
<div class="table-wrap">
<table>
<tr><th>Pool / market</th><th>Score</th><th>Price</th><th>24h</th><th>Vol 24h</th><th>Liquidity</th><th>Risk</th><th>On-chain</th></tr>
{_top_table(listed[:10])}
</table>
</div>
<p class="muted">Market-feed candidates: listed coin — no pool checks.
No Solana pool was scanned for these, so no on-chain verification ran;
"clean" here means no market-data flag fired, not verified safety.</p>
</div>
</section>""" if listed else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TailScout — Solana Long-Tail Research Agent</title>
<style>
  body {{ background:#0b0e14; color:#e6e9ef; font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
         margin:0; padding:24px 16px 48px; }}
  .wrap {{ max-width:1180px; margin:0 auto; }}
  h1 {{ font-size:28px; margin:0 0 4px; }} h2 {{ font-size:19px; margin:28px 0 10px; }}
  h3 {{ font-size:16px; margin:0 0 8px; }}
  .muted {{ color:#8b93a5; font-size:13px; }}
  .chips {{ display:flex; flex-wrap:wrap; gap:8px; margin:14px 0 4px; }}
  .chip {{ background:#161b26; border:1px solid #232a3a; border-radius:999px; padding:5px 12px; font-size:13px; }}
  .card {{ background:#12161f; border:1px solid #232a3a; border-radius:12px; padding:16px 18px; }}
  .subcard {{ background:#0e121a; border:1px solid #232a3a; border-radius:10px; padding:14px; }}
  .table-wrap {{ width:100%; overflow-x:auto; }}
  table {{ width:100%; border-collapse:collapse; font-size:13.5px; }}
  th, td {{ text-align:left; padding:8px 10px; border-bottom:1px solid #1e2534; vertical-align:top; }}
  th {{ color:#8b93a5; font-weight:600; white-space:nowrap; }}
  tr[data-row="1"]:hover {{ background:rgba(255,255,255,0.025); }}
  .score {{ font-weight:700; }}
  .num {{ white-space:nowrap; font-variant-numeric:tabular-nums; }}
  .pos {{ color:#3fb96f; }} .neg {{ color:#e5534b; }}
  .flag {{ background:#3a1620; color:#ff8a94; border-radius:6px; padding:1px 6px; font-size:11.5px;
          display:inline-block; margin:1px 2px 1px 0; }}
  .clean {{ color:#3fb96f; font-size:12.5px; white-space:nowrap; }}
  .tag {{ background:#2a2118; color:#e8b34b; border-radius:6px; padding:2px 8px; font-size:12px; display:inline-block; margin:1px 2px; }}
  .pill {{ background:#182030; color:#9ec3ff; border:1px solid #28344c; border-radius:6px; padding:1px 6px; font-size:11px; text-decoration:none; display:inline-block; margin:2px 3px 0 0; }}
  .pill.rpc {{ background:#142822; color:#5eead4; border-color:#1f4439; }}
  .pill.cg {{ background:#1c2317; color:#a3e635; border-color:#324124; }}
  .ok-pill {{ background:#14281d; color:#6ee7b7; border-radius:6px; padding:1px 6px; font-size:11px; display:inline-block; margin:1px 2px 1px 0; }}
  .cell-links {{ margin-top:4px; }}
  .mini-btn, .filter-pill {{ background:#192234; color:#c8d8f8; border:1px solid #2d3b59; border-radius:6px; padding:3px 9px; font-size:11.5px; cursor:pointer; margin:2px 3px 0 0; }}
  .filter-pill.active {{ background:#2b4a7d; color:#fff; border-color:#5b8ae0; }}
  .btn-primary {{ background:#2563eb; color:#fff; border:none; border-radius:8px; padding:8px 14px; font-size:13px; font-weight:600; cursor:pointer; }}
  .btn-secondary {{ background:#1f2937; color:#e5e7eb; border:1px solid #374151; border-radius:8px; padding:8px 14px; font-size:13px; cursor:pointer; }}
  .filter-bar {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px; margin:16px 0 8px; }}
  .filter-bar input, .inspector-controls input, .blink-url-row input {{ background:#0d1118; color:#e6e9ef; border:1px solid #2a3347; border-radius:8px; padding:8px 10px; font-size:13px; flex:1; min-width:220px; }}
  .inspector-controls, .blink-url-row {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px; margin:10px 0; }}
  .blink-url-row input {{ font-family:ui-monospace,Menlo,Consolas,monospace; font-size:11.5px; padding:6px 8px; min-width:180px; }}
  .inspector-grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(300px, 1fr)); gap:14px; margin-top:14px; }}
  .quick-picks {{ display:flex; flex-wrap:wrap; align-items:center; gap:4px; margin-top:6px; }}
  .compact-list {{ margin:8px 0; padding-left:18px; font-size:13px; line-height:1.55; }}
  .memo-box {{ background:#111827; border:1px solid #263147; border-radius:6px; padding:6px 8px; margin-bottom:8px; word-break:break-all; }}
  .code-box {{ background:#090c12; border:1px solid #202838; border-radius:6px; padding:8px; max-height:220px; overflow:auto; white-space:pre-wrap; word-break:break-all; }}
  .demo-banner {{ background:#241c10; border:1px solid #6b4f1d; color:#fcd34d; border-radius:8px; padding:8px 12px; font-size:13px; margin-bottom:10px; }}
  .mono {{ font-family:ui-monospace,Menlo,Consolas,monospace; font-size:11px; }}
  a {{ color:#6ea8fe; }}
</style>
</head>
<body>
<div class="wrap">
<h1>🔭 TailScout</h1>
<p class="muted">A Solana long-tail research agent that scans, scores — and then
<strong>grades its own calls in public</strong>. Data:
<a href="https://www.coingecko.com" target="_blank" rel="noopener">CoinGecko</a> API &amp;
<a href="https://www.geckoterminal.com" target="_blank" rel="noopener">GeckoTerminal</a> ·
On-chain: <a href="https://solscan.io" target="_blank" rel="noopener">Solana JSON-RPC</a> ·
Exitability: <a href="https://jup.ag" target="_blank" rel="noopener">Jupiter</a> &amp;
<a href="https://rugcheck.xyz" target="_blank" rel="noopener">RugCheck</a>. Research aid, not financial advice.</p>
<div class="chips">
  <span class="chip">Last scan: {_esc(scan_ts)} UTC</span>
  <span class="chip">Candidates: {len(latest)}</span>
  <span class="chip">🚩 Flagged: {len(flagged)}</span>
  <span class="chip">SOL: {_price(sol)}</span>
  <span class="chip">Snapshots archived: {_esc(data.get('snapshots_total', 0))} · rounds: {_esc(data.get('rounds', 0))}</span>
  {slot_chip}
  {demo_chip}
</div>

<div class="filter-bar">
  <input id="table-filter" type="search" placeholder="Filter pools, coins, mint addresses, Token-2022, or flags..." aria-label="Filter dashboard tables">
  <button type="button" class="filter-pill active" onclick="setTableFilterMode('all', this)">All</button>
  <button type="button" class="filter-pill" onclick="setTableFilterMode('verified', this)">Verified RPC/CG</button>
  <button type="button" class="filter-pill" onclick="setTableFilterMode('clean', this)">Clean Only</button>
  <button type="button" class="filter-pill" onclick="setTableFilterMode('flagged', this)">Flagged Only</button>
  <span id="filter-count" class="muted"></span>
</div>

<section>
<h2>⭐ Top opportunities — unflagged pools only</h2>
<div class="card">
<div class="table-wrap">
<table>
<tr><th>Pool / market</th><th>Score</th><th>Price</th><th>24h</th><th>Vol 24h</th><th>Liquidity</th><th>Risk</th><th>On-chain</th></tr>
{_top_table(clean[:10])}
</table>
</div>
<p class="muted">Flagged pools never appear on this board, whatever their
score — they live on the risk board below. Any risk flag caps the score
at {FLAG_SCORE_CAP}. Only pool candidates appear here (verified pools prioritized
first): they carry a token address and can pass on-chain verification.</p>
</div>
</section>

{listed_section}

<section>
<h2>🚩 Risk board — flagged pools</h2>
<div class="card">
<div class="table-wrap">
<table>
<tr><th>Pool / market</th><th>Score</th><th>Price</th><th>24h</th><th>Vol 24h</th><th>Liquidity</th><th>Flags</th><th>On-chain</th></tr>
{_top_table(flagged[:12])}
</table>
</div>
</div>
</section>

{_interactive_inspector_section(latest)}
{_notes_section(data)}
{_trace_section(data)}
{_report_section(data)}
{_replay_section(data)}

<p class="muted">Generated {_esc(data.get('generated_at', '—'))} UTC by TailScout ·
<a href="https://github.com/luohaji595/tailscout" target="_blank" rel="noopener">github.com/luohaji595/tailscout</a></p>
<p class="muted">Data: <a href="https://www.coingecko.com" target="_blank" rel="noopener">CoinGecko</a> API ·
pool data via <a href="https://www.geckoterminal.com" target="_blank" rel="noopener">GeckoTerminal</a> ·
on-chain checks via <a href="https://solscan.io" target="_blank" rel="noopener">Solana JSON-RPC</a> ·
exitability via <a href="https://jup.ag" target="_blank" rel="noopener">Jupiter</a> &amp;
<a href="https://rugcheck.xyz" target="_blank" rel="noopener">RugCheck</a>.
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
