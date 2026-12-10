"""Markdown research brief generation.

Leaderboard discipline (v3, tightened in v4): "Top opportunities"
lists ONLY unflagged POOL candidates — a flagged pool, however high
its raw score, appears in Risk alerts and nowhere else, and listed
coins (market feed, no pool, no on-chain checks) get their own
labelled section instead of the verified board. Every pool/market entry carries a
clickable address link (GeckoTerminal for pools/tokens, CoinGecko for
listed coins) so any reader can verify the exact contract in one
click. Token names are Markdown-escaped in tables (a name containing
"|" must not be able to break — or inject into — the layout).
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import datetime, timezone

GT_POOL = "https://www.geckoterminal.com/solana/pools/{addr}"
GT_TOKEN = "https://www.geckoterminal.com/solana/tokens/{addr}"
SOLSCAN_TOKEN = "https://solscan.io/token/{addr}"
CG_COIN = "https://www.coingecko.com/en/coins/{cid}"


def _fmt_usd(v) -> str:
    if v is None:
        return "—"
    if v >= 1:
        return f"${v:,.2f}"
    return f"${v:.6f}"


def _fmt_big(v) -> str:
    if v is None:
        return "—"
    if v >= 1_000_000_000:
        return f"${v / 1_000_000_000:.1f}B"
    if v >= 1_000_000:
        return f"${v / 1_000_000:.1f}M"
    if v >= 1_000:
        return f"${v / 1_000:.0f}K"
    return f"${v:,.0f}"


def _fmt_pct(v) -> str:
    return "—" if v is None else f"{v:+.1f}%"


def _esc_md(s) -> str:
    """Escape Markdown/HTML control chars so untrusted names/notes cannot inject markup."""
    text = str(s if s is not None else "")
    text = text.replace("\r", " ").replace("\n", " ")
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text)
    text = text.replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\|\[\]`])", r"\\\1", text)


def _links(c) -> list[str]:
    """Clickable verification links for a candidate."""
    out = []
    if c.address:
        addr = urllib.parse.quote(str(c.address), safe="")
        out.append(f"pool [{_esc_md(c.address)}]({GT_POOL.format(addr=addr)})")
    if c.token_address:
        taddr = urllib.parse.quote(str(c.token_address), safe="")
        out.append(f"mint [{_esc_md(c.token_address)}]({GT_TOKEN.format(addr=taddr)})")
        out.append(f"Solscan [{_esc_md(c.token_address)}]({SOLSCAN_TOKEN.format(addr=taddr)})")
    if c.coin_id:
        cid = urllib.parse.quote(str(c.coin_id), safe="")
        out.append(f"CoinGecko [{_esc_md(c.coin_id)}]({CG_COIN.format(cid=cid)})")
    return out


def _auth_word(value) -> str:
    """Three-state authority wording (v4): only an explicit False may
    be called 'renounced' — None means the check did not answer and
    must print 'unknown' (v3 printed 'renounced' for missing data,
    which is an all-clear the data never gave)."""
    if value is True:
        return "ACTIVE"
    if value is False:
        return "renounced"
    return "unknown"


def _checks_line(c) -> str | None:
    """One-line on-chain & DeFi verification summary, when checks ran."""
    ch = c.checks or {}
    if not ch:
        return None
    has_jup = bool(
        ch.get("exit_checked")
        or ch.get("exit_price_impact_pct") is not None
        or ch.get("roundtrip_retention_pct") is not None
    )
    has_rug = bool(
        ch.get("rugcheck_score") is not None
        or ch.get("lp_locked_pct") is not None
        or ch.get("rugcheck_risks")
    )
    has_defi = has_jup or has_rug
    if (ch.get("errors") and ch.get("mint_authority_active") is None
            and ch.get("gt_score") is None and not has_defi):
        return "On-chain checks: unavailable this run (" + \
            "; ".join(_esc_md(e) for e in ch["errors"][:2]) + ")"

    auth_src = ch.get("authority_source")
    if auth_src == "solana_rpc":
        src_label = "Solana JSON-RPC"
    elif auth_src == "coingecko_token_info":
        src_label = "CoinGecko token info"
    elif has_defi:
        src_label = "Jupiter + RugCheck"
    else:
        src_label = "source unknown"

    share = ch.get("top10_share")
    if share is None:
        share = ch.get("cg_top10_share")
    parts = []
    if ch.get("slot") is not None:
        parts.append(f"slot {ch['slot']}")
    parts.extend([
        f"mint authority {_auth_word(ch.get('mint_authority_active'))}",
        f"freeze authority {_auth_word(ch.get('freeze_authority_active'))}",
        f"top-10 holders {'—' if share is None else format(share, '.0%')}",
    ])
    if ch.get("token2022"):
        exts = [_esc_md(x) for x in (ch.get("extensions") or [])]
        parts.append("Token-2022" + (f" ({', '.join(exts)})" if exts else ""))
    if ch.get("gt_score") is not None:
        parts.append(f"GT score {ch['gt_score']:.0f}/100")

    imp = ch.get("exit_price_impact_pct")
    ret = ch.get("roundtrip_retention_pct")
    if ch.get("exit_checked") or imp is not None or ret is not None:
        if ch.get("exit_routable") is False:
            parts.append("Jupiter exit: no route")
        else:
            jup_bits = []
            if imp is not None:
                jup_bits.append(f"impact {imp:.2f}%")
            if ret is not None:
                jup_bits.append(f"retention {ret:.1f}%")
            if jup_bits:
                parts.append("Jupiter exit " + ", ".join(jup_bits))
            elif ch.get("exit_routable"):
                parts.append("Jupiter exit routable")

    lp_locked = ch.get("lp_locked_pct")
    risks = ch.get("rugcheck_risks") or []
    top_risk = None
    if risks:
        danger = next(
            (r for r in risks if isinstance(r, dict)
             and str(r.get("level", "")).lower() == "danger" and r.get("name")),
            None,
        )
        pick = danger or risks[0]
        if isinstance(pick, dict):
            top_risk = pick.get("name")
        elif isinstance(pick, str):
            top_risk = pick
    if lp_locked is not None and top_risk:
        parts.append(f"RugCheck LP locked {lp_locked:.1f}% (top risk: {_esc_md(top_risk)})")
    elif lp_locked is not None:
        parts.append(f"RugCheck LP locked {lp_locked:.1f}%")
    elif top_risk:
        parts.append(f"RugCheck risk: {_esc_md(top_risk)}")

    return f"On-chain ({src_label}): " + " · ".join(parts)


def render_brief(candidates, sol: dict, source_errors: dict,
                 now: datetime | None = None,
                 notes: dict | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    ranked = sorted(candidates, key=lambda c: c.score, reverse=True)
    clean = [c for c in ranked if not c.flags]
    flagged = [c for c in ranked if c.flags]
    # v4 leaderboard purity: Top opportunities is for pool candidates
    # only — they carry a token address and can pass the on-chain
    # checks. Market (listed-coin) candidates have no pool and no
    # chain verification, so they get their own labelled section
    # instead of silently occupying the verified board.
    top = [c for c in clean if c.source != "market"][:5]
    listed = [c for c in clean if c.source == "market"][:5]

    lines: list[str] = []
    lines.append("# TailScout Research Brief")
    lines.append("")
    lines.append(f"_Generated {now.strftime('%Y-%m-%d %H:%M UTC')} · Data: CoinGecko API (Solana onchain pools + markets) · On-chain checks: Solana JSON-RPC_")
    lines.append("")
    if sol.get("usd") is not None:
        lines.append(
            f"**SOL snapshot:** {_fmt_usd(sol['usd'])} "
            f"({_fmt_pct(sol.get('change_24h'))} in 24h)"
        )
    else:
        lines.append("**SOL snapshot:** unavailable this run")
    source_labels = {
        "trending_pool": "trending pools",
        "new_pool": "new pools",
        "megafilter_pool": "megafilter",
        "market": "long-tail Solana-ecosystem markets",
    }
    seen_sources: list[str] = []
    for c in ranked:
        lbl = source_labels.get(c.source, c.source)
        if lbl and lbl not in seen_sources:
            seen_sources.append(lbl)
    src_summary = ", ".join(seen_sources) if seen_sources else "no sources"
    lines.append(f"**Candidates scanned:** {len(ranked)} "
                 f"({src_summary}) · "
                 f"**{len(clean)} unflagged · {len(flagged)} flagged**")
    if source_errors:
        degraded = ", ".join(f"{_esc_md(k)} ({_esc_md(v)})" for k, v in source_errors.items())
        lines.append(f"**Degraded sources this run:** {degraded} — results are partial.")
    lines.append("")

    lines.append("## Top opportunities (unflagged only)")
    lines.append("")
    if not top:
        lines.append("No unflagged candidates this run — everything scanned "
                     "carries at least one risk flag. The engine would rather "
                     "show an empty leaderboard than promote a flagged pool.")
    for i, c in enumerate(top, start=1):
        b = c.breakdown
        lines.append(f"### {i}. {_esc_md(c.name)} — score {c.score}/100")
        lines.append("")
        lines.append(
            f"- Price {_fmt_usd(c.price_usd)} · 24h {_fmt_pct(c.change_h24)} · "
            f"volume {_fmt_big(c.volume_h24)} · liquidity {_fmt_big(c.liquidity_usd)}"
        )
        lines.append(
            f"- Score breakdown: momentum {b.get('momentum', 0)}/30 · "
            f"volume {b.get('volume', 0)}/25 · liquidity {b.get('liquidity', 0)}/25 · "
            f"age {b.get('age', 0)}/20"
        )
        for r in c.reasons:
            lines.append(f"- {r}")
        chk = _checks_line(c)
        if chk:
            lines.append(f"- {chk}")
        links = _links(c)
        if links:
            lines.append("- Verify: " + " · ".join(links))
        lines.append("")

    if listed:
        lines.append("## Listed coins (no pool checks)")
        lines.append("")
        lines.append("_Market-feed candidates: listed coin — no pool checks. "
                     "These have no Solana pool in this scan, so no on-chain "
                     "verification ran; 'unflagged' here means no market-data "
                     "flag fired, not verified safety._")
        lines.append("")
        for c in listed:
            b = c.breakdown
            lines.append(f"### {_esc_md(c.name)} — score {c.score}/100")
            lines.append("")
            lines.append(
                f"- Price {_fmt_usd(c.price_usd)} · 24h {_fmt_pct(c.change_h24)} · "
                f"volume {_fmt_big(c.volume_h24)} · market cap {_fmt_big(c.market_cap_usd)}"
            )
            lines.append(
                f"- Score breakdown: momentum {b.get('momentum', 0)}/30 · "
                f"volume {b.get('volume', 0)}/25 · liquidity {b.get('liquidity', 0)}/25 · "
                f"age {b.get('age', 0)}/20"
            )
            links = _links(c)
            if links:
                lines.append("- Verify: " + " · ".join(links))
            lines.append("")

    if notes and notes.get("notes"):
        lines.append("## Analyst notes")
        lines.append("")
        src = (
            f"_Mode: {_esc_md(notes.get('mode', '—'))} · "
            f"generated {_esc_md(notes.get('generated_at') or '—')}"
        )
        if notes.get("source_scan_id"):
            src += f" · source scan {_esc_md(notes['source_scan_id'])}"
        if notes.get("source_generated_at"):
            src += f" · notes written {_esc_md(notes['source_generated_at'])}"
        lines.append(src + "_")
        lines.append("")
        for n in notes["notes"]:
            lines.append(f"**{_esc_md(n.get('name'))}** — {_esc_md(n.get('text'))}")
            for cit in n.get("citations") or []:
                lines.append(f"  - source: {_esc_md(cit)}")
            lines.append("")

    lines.append("## Risk alerts")
    lines.append("")
    if not flagged:
        lines.append("No risk flags this run.")
    for c in flagged:
        codes = ", ".join(code for code, _ in c.flags)
        lines.append(f"### {_esc_md(c.name)} — score {c.score}/100 — {codes}")
        lines.append("")
        lines.append(
            f"Price {_fmt_usd(c.price_usd)} · 24h {_fmt_pct(c.change_h24)} · "
            f"volume {_fmt_big(c.volume_h24)} · liquidity {_fmt_big(c.liquidity_usd)}"
        )
        for code, reason in c.flags:
            lines.append(f"- **{_esc_md(code)}:** {_esc_md(reason)}")
        chk = _checks_line(c)
        if chk:
            lines.append(f"- {chk}")
        links = _links(c)
        if links:
            lines.append("- Verify: " + " · ".join(links))
        lines.append("")

    lines.append("## Full watchlist")
    lines.append("")
    lines.append("| # | Token / Pool | Price | 24h | Volume 24h | Liquidity | Score | Flags | Links |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for i, c in enumerate(ranked, start=1):
        codes = ", ".join(code for code, _ in c.flags) or "—"
        link_bits = []
        if c.address:
            addr = urllib.parse.quote(str(c.address), safe="")
            link_bits.append(f"[pool]({GT_POOL.format(addr=addr)})")
        if c.token_address:
            taddr = urllib.parse.quote(str(c.token_address), safe="")
            if not c.address:
                link_bits.append(f"[mint]({GT_TOKEN.format(addr=taddr)})")
            link_bits.append(f"[Solscan]({SOLSCAN_TOKEN.format(addr=taddr)})")
        elif not c.address and c.coin_id:
            cid = urllib.parse.quote(str(c.coin_id), safe="")
            link_bits.append(f"[CG]({CG_COIN.format(cid=cid)})")
        link = " · ".join(link_bits)
        lines.append(
            f"| {i} | {_esc_md(c.name)} | {_fmt_usd(c.price_usd)} | {_fmt_pct(c.change_h24)} | "
            f"{_fmt_big(c.volume_h24)} | {_fmt_big(c.liquidity_usd)} | {c.score} | {codes} | {link} |"
        )
    lines.append("")
    lines.append("---")
    lines.append(
        "_Data: [CoinGecko](https://www.coingecko.com) API · pool data via "
        "[GeckoTerminal](https://www.geckoterminal.com) · on-chain checks via "
        "the public Solana JSON-RPC. **Scores and flags are TailScout's own "
        "model output — they are not CoinGecko fields or ratings.** TailScout "
        "is a research aid built for the Long Tail hackathon; nothing here is "
        "financial advice. Long-tail tokens can go to zero; verify contracts "
        "and liquidity yourself before any decision._"
    )
    lines.append("")
    return "\n".join(lines)
