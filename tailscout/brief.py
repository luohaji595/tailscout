"""Markdown research brief generation."""

from __future__ import annotations

from datetime import datetime, timezone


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


def render_brief(candidates, sol: dict, source_errors: dict, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    ranked = sorted(candidates, key=lambda c: c.score, reverse=True)
    top = ranked[:5]
    flagged = [c for c in ranked if c.flags]

    lines: list[str] = []
    lines.append("# TailScout Research Brief")
    lines.append("")
    lines.append(f"_Generated {now.strftime('%Y-%m-%d %H:%M UTC')} · Data: CoinGecko API (Solana onchain pools + markets)_")
    lines.append("")
    if sol.get("usd") is not None:
        lines.append(
            f"**SOL snapshot:** {_fmt_usd(sol['usd'])} "
            f"({_fmt_pct(sol.get('change_24h'))} in 24h)"
        )
    else:
        lines.append("**SOL snapshot:** unavailable this run")
    lines.append(f"**Candidates scanned:** {len(ranked)} "
                 f"(trending pools, new pools, top Solana-ecosystem markets)")
    if source_errors:
        degraded = ", ".join(f"{k} ({v})" for k, v in source_errors.items())
        lines.append(f"**Degraded sources this run:** {degraded} — results are partial.")
    lines.append("")

    lines.append("## Top opportunities")
    lines.append("")
    if not top:
        lines.append("No candidates this run.")
    for i, c in enumerate(top, start=1):
        b = c.breakdown
        lines.append(f"### {i}. {c.name} — score {c.score}/100")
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
        if c.flags:
            lines.append(f"- ⚠️ Flagged: {', '.join(code for code, _ in c.flags)} (see Risk alerts)")
        lines.append("")

    lines.append("## Risk alerts")
    lines.append("")
    if not flagged:
        lines.append("No risk flags this run.")
    for c in flagged:
        codes = ", ".join(code for code, _ in c.flags)
        lines.append(f"### {c.name} — score {c.score}/100 — {codes}")
        lines.append("")
        lines.append(
            f"Price {_fmt_usd(c.price_usd)} · 24h {_fmt_pct(c.change_h24)} · "
            f"volume {_fmt_big(c.volume_h24)} · liquidity {_fmt_big(c.liquidity_usd)}"
        )
        for code, reason in c.flags:
            lines.append(f"- **{code}:** {reason}")
        lines.append("")

    lines.append("## Full watchlist")
    lines.append("")
    lines.append("| # | Token / Pool | Price | 24h | Volume 24h | Liquidity | Score | Flags |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for i, c in enumerate(ranked, start=1):
        codes = ", ".join(code for code, _ in c.flags) or "—"
        lines.append(
            f"| {i} | {c.name} | {_fmt_usd(c.price_usd)} | {_fmt_pct(c.change_h24)} | "
            f"{_fmt_big(c.volume_h24)} | {_fmt_big(c.liquidity_usd)} | {c.score} | {codes} |"
        )
    lines.append("")
    lines.append("---")
    lines.append(
        "_TailScout is a research aid built for the Long Tail hackathon. "
        "Scores are a transparent heuristic, not a prediction, and nothing "
        "here is financial advice. Long-tail tokens can go to zero; verify "
        "contracts and liquidity yourself before any decision._"
    )
    lines.append("")
    return "\n".join(lines)
