"""Persistent scan state + material-change detection for watch mode.

state.json (gitignored) remembers every pool we have scored. On each new
scan we diff against it and emit alert strings ONLY for material changes:
  - a pool newly entering the top scores,
  - a pool gaining a risk flag it did not have,
  - a pool's score moving by >= SCORE_MOVE_THRESHOLD points.
Quiet scans append nothing — an alert file that cries wolf is useless.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

SCORE_MOVE_THRESHOLD = 15
TOP_N = 5


def _esc_alert(s) -> str:
    """Escape untrusted token names so Markdown/HTML cannot be injected into ALERTS.md."""
    text = re.sub(r"[\r\n\x00-\x1f\x7f]+", " ", str(s if s is not None else "")).strip()
    text = text.replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\\[\]\*_`|])", r"\\\1", text)


def load_state(path: Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {"pools": {}}
    return {"pools": {}}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def diff_and_update(state: dict, ranked: list, now: datetime | None = None) -> list[str]:
    """Compare `ranked` candidates against state, update state in place,
    and return human-readable alert strings for material changes."""
    now = now or datetime.now(timezone.utc)
    ts = now.strftime("%Y-%m-%d %H:%M UTC")
    pools = state.setdefault("pools", {})
    top_keys = {c.key for c in ranked[:TOP_N]}
    prev_top = {k for k, v in pools.items() if v.get("was_top")}
    alerts: list[str] = []

    for c in ranked:
        prev = pools.get(c.key)
        flag_codes = [code for code, _ in c.flags]
        safe_name = _esc_alert(c.name)
        if prev is not None:
            new_flags = [f for f in flag_codes if f not in prev.get("flags", [])]
            for f in new_flags:
                reason = _esc_alert(dict(c.flags)[f])
                alerts.append(f"- [{ts}] 🚩 **{safe_name}** gained risk flag **{f}**: {reason}")
            delta = c.score - prev.get("score", c.score)
            if abs(delta) >= SCORE_MOVE_THRESHOLD:
                arrow = "▲" if delta > 0 else "▼"
                alerts.append(
                    f"- [{ts}] {arrow} **{safe_name}** score moved {delta:+d} "
                    f"({prev.get('score')} → {c.score})"
                )
        pools[c.key] = {
            "name": c.name,
            "score": c.score,
            "flags": flag_codes,
            "was_top": c.key in top_keys,
            "last_seen": now.isoformat(),
        }

    # Announce pools entering the top set — but not on the very first scan,
    # when the state is empty and the whole table would be "new".
    if state.get("initialized"):
        for key in sorted(top_keys - prev_top):
            c = next(x for x in ranked if x.key == key)
            alerts.append(
                f"- [{ts}] ⭐ **{_esc_alert(c.name)}** entered the top {TOP_N} with score {c.score}"
            )

    state["initialized"] = True
    state["updated_at"] = now.isoformat()
    return alerts


def append_alerts(alerts_path: Path, alerts: list[str]) -> None:
    if not alerts:
        return
    alerts_path.parent.mkdir(parents=True, exist_ok=True)
    header_needed = not alerts_path.exists()
    with alerts_path.open("a", encoding="utf-8") as fh:
        if header_needed:
            fh.write("# TailScout Alerts\n\nMaterial changes only: new top-score entries, "
                     "new risk flags, score moves ≥ 15.\n\n")
        for a in alerts:
            fh.write(a + "\n")
