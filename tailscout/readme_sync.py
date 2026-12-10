"""README auto-numbers (v3).

The README's live-status and replay numbers used to be hand-typed —
and drifted from the dashboard by 0.1% within a day. Now a single
generator (reportcard.build_report_data, the exact data the dashboard
renders) rewrites the marked block in README.md on every scan/report
cycle. Hand-written prose lives outside the markers; everything
between them is machine-owned and must never be edited by hand.
"""

from __future__ import annotations

from pathlib import Path

from .reportcard import build_report_data

BEGIN = "<!-- AUTO:NUMBERS -->"
END = "<!-- /AUTO:NUMBERS -->"


def _fmt(value, suffix="%"):
    return "—" if value is None else f"{value:+.1f}{suffix}"


def render_block(rt: Path) -> str:
    data = build_report_data(rt)
    lines = [
        BEGIN,
        f"**Live record:** {data['snapshots_total']} snapshot entries "
        f"archived since {data['first_snapshot_at'] or '—'} · "
        f"{data['evaluations_total']} matured evaluations graded so far.",
    ]
    replay = data.get("replay")
    if replay and replay.get("summary"):
        s = replay["summary"]
        sol = replay.get("sol_forward_pct") or {}
        lines += [
            "",
            f"**Replay backtest (latest run):** {replay.get('pairs_scored')} "
            f"(pool, instant) pairs across {replay.get('pools_scored')} pools · "
            f"SOL same windows: +24h {_fmt(sol.get('24'))} · +72h {_fmt(sol.get('72'))}",
            "",
            "| Cohort at replay | n (+24h) | mean +24h | went down | mean +72h |",
            "|---|---|---|---|---|",
            f"| 🚩 Flagged | {s['flagged_24h']['n']} | {_fmt(s['flagged_24h']['mean_pct'])} | "
            f"{'—' if s['flagged_24h']['pct_down'] is None else format(s['flagged_24h']['pct_down'], '.0f') + '%'} | "
            f"{_fmt(s['flagged_72h']['mean_pct'])} |",
            f"| Clean | {s['clean_24h']['n']} | {_fmt(s['clean_24h']['mean_pct'])} | "
            f"{'—' if s['clean_24h']['pct_down'] is None else format(s['clean_24h']['pct_down'], '.0f') + '%'} | "
            f"{_fmt(s['clean_72h']['mean_pct'])} |",
        ]
    lines.append(END)
    return "\n".join(lines)


def sync_readme(readme_path: Path, rt: Path) -> bool:
    """Rewrite the marked block. Returns False (no-op) when the file or
    the markers are missing — sync must never corrupt a README it does
    not recognize."""
    try:
        text = readme_path.read_text(encoding="utf-8")
    except OSError:
        return False
    if BEGIN not in text or END not in text:
        return False
    head, _, rest = text.partition(BEGIN)
    _, _, tail = rest.partition(END)
    block = render_block(rt)
    new_text = head + block + tail
    if new_text == text:
        return True
    tmp = readme_path.with_name(readme_path.name + ".tmp")
    tmp.write_text(new_text, encoding="utf-8")
    tmp.replace(readme_path)
    return True
