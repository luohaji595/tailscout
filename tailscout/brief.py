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

from datetime import datetime, timezone

GT_POOL = "https://www.geckoterminal.com/solana/pools/{addr}"
GT_TOKEN = "https://www.geckoterminal.com/solana/tokens/{addr}"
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
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def _links(c) -> list[str]:
    """Clickable verification links for a candidate."""
    out = []
    if c.address:
        out.append(f"pool [{c.address}]({GT_POOL.format(addr=c.address)})")
    if c.token_address:
        out.append(f"mint [{c.token_address}]({GT_TOKEN.format(addr=c.token_address)})")
    if c.coin_id:
        out.append(f"CoinGecko [{c.coin_id}]({CG_COIN.format(cid=c.coin_id)})")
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
    """One-line on-chain verification summary, when checks ran."""
    ch = c.checks or {}
    if not ch:
        return None
    if ch.get("errors") and ch.get("mint_authority_active") is None:
        return "On-chain checks: unavailable this run (" + \
            "; ".join(str(e) for e in ch["errors"][:2]) + ")"
    share = ch.get("top10_share")
    if share is None:
        share = ch.get("cg_top10_share")
    parts = [
        f"mint authority {_auth_word(ch.get('mint_authority_active'))}",
        f"freeze authority {_auth_word(ch.get('freeze_authority_active'))}",
        f"top-10 holders {'—' if share is None else format(share, '.0%')}",
    ]
    if ch.get("token2022"):
        parts.append("Token-2022" + (
            f" ({', '.join(ch.get('extensions') or [])})" if ch.get("extensions") else ""))
    if ch.get("gt_score") is not None:
        parts.append(f"GT score {ch['gt_score']:.0f}/100")
    return "On-chain (Solana RPC + CoinGecko token info): " + " · ".join(parts)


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
    lines.append(f"**Candidates scanned:** {len(ranked)} "
                 f"(trending pools, new pools, megafilter, long-tail Solana-ecosystem markets) · "
                 f"**{len(clean)} unflagged · {len(flagged)} flagged**")
    if source_errors:
        degraded = ", ".join(f"{k} ({v})" for k, v in source_errors.items())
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
        src = f"_Mode: {notes.get('mode', '—')} · generated {notes.get('generated_at') or '—'}"
        if notes.get("source_scan_id"):
            src += f" · source scan {notes['source_scan_id']}"
        if notes.get("source_generated_at"):
            src += f" · notes written {notes['source_generated_at']}"
        lines.append(src + "_")
        lines.append("")
        for n in notes["notes"]:
            lines.append(f"**{_esc_md(n.get('name'))}** — {n.get('text')}")
            for cit in n.get("citations") or []:
                lines.append(f"  - source: {cit}")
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
            lines.append(f"- **{code}:** {reason}")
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
        link = ""
        if c.address:
            link = f"[pool]({GT_POOL.format(addr=c.address)})"
        elif c.token_address:
            link = f"[mint]({GT_TOKEN.format(addr=c.token_address)})"
        elif c.coin_id:
            link = f"[CG]({CG_COIN.format(cid=c.coin_id)})"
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
