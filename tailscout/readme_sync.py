"""README auto-numbers (v3).

The README's live-status and replay numbers used to be hand-typed —
and drifted from the dashboard by 0.1% within a day. Now a single
generator (reportcard.build_report_data, the exact data the dashboard
renders) rewrites the marked block in README.md on every scan/report
cycle. Hand-written prose lives outside the markers; everything
between them is machine-owned and must never be edited by hand.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from .reportcard import build_report_data

BEGIN = "<!-- AUTO:NUMBERS -->"
END = "<!-- /AUTO:NUMBERS -->"


def _fmt(value, suffix="%"):
    return "—" if value is None else f"{value:+.1f}{suffix}"


def _pct_down_cell(cohort: dict) -> str:
    val = cohort.get("pct_down")
    return "—" if val is None else f"{val:.0f}%"


def render_block(rt: Path) -> str:
    data = build_report_data(rt)
    lines = [
        BEGIN,
        f"**Live record:** {data['snapshots_total']} snapshot entries "
        f"archived since {data['first_snapshot_at'] or '—'} · "
        f"{data['evaluations_total']} matured evaluations graded so far.",
    ]
    hz24 = (data.get("horizons") or {}).get("24") or {}
    if (hz24.get("flagged") or {}).get("n_total", 0) > 0 or (hz24.get("unflagged") or {}).get("n_total", 0) > 0:
        hit = (hz24.get("flagged") or {}).get("pct_down")
        hs = hz24.get("high_score") or {}
        high_sol = hs.get("sol_mean_return_pct")
        if high_sol is None:
            high_sol = hz24.get("sol_mean_return_pct")
        parts = []
        if hit is not None:
            parts.append(f"24h flag hit rate: {hit:.0f}%")
        if hs.get("excess_vs_sol_pct") is not None:
            parts.append(
                f"high-score excess vs SOL: {_fmt(hs['excess_vs_sol_pct'], '% pts')} "
                f"(SOL {_fmt(high_sol)})"
            )
        if parts:
            lines.append("**Matured 24h record:** " + " · ".join(parts))
    replay = data.get("replay")
    if replay and replay.get("summary"):
        s = replay["summary"]
        f24 = s.get("flagged_24h") or {}
        f72 = s.get("flagged_72h") or {}
        c24 = s.get("clean_24h") or {}
        c72 = s.get("clean_72h") or {}
        sol = replay.get("sol_forward_pct") or {}
        lines += [
            "",
            f"**Replay backtest (latest run):** {replay.get('pairs_scored')} "
            f"(pool, instant) pairs across {replay.get('pools_scored')} pools · "
            f"SOL same windows: +24h {_fmt(sol.get('24'))} · +72h {_fmt(sol.get('72'))}",
            "",
            "| Cohort at replay | n (+24h) | mean +24h | went down | mean +72h |",
            "|---|---|---|---|---|",
            f"| 🚩 Flagged | {f24.get('n', 0)} | {_fmt(f24.get('mean_pct'))} | "
            f"{_pct_down_cell(f24)} | {_fmt(f72.get('mean_pct'))} |",
            f"| Clean | {c24.get('n', 0)} | {_fmt(c24.get('mean_pct'))} | "
            f"{_pct_down_cell(c24)} | {_fmt(c72.get('mean_pct'))} |",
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
    begin_idx = text.find(BEGIN)
    if begin_idx == -1:
        return False
    end_idx = text.find(END, begin_idx + len(BEGIN))
    if end_idx == -1:
        return False
    block = render_block(rt)
    new_text = text[:begin_idx] + block + text[end_idx + len(END):]
    if new_text == text:
        return True
    tmp_path: str | None = None
    try:
        fd, tmp_path = tempfile.mkstemp(
            dir=str(readme_path.parent),
            prefix=readme_path.name + ".",
            suffix=".tmp",
        )
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(new_text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, readme_path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    return True
