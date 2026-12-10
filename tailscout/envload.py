"""Minimal .env loading (stdlib only).

Looks for a `.env` file at the repository root (the parent of this
package) and loads KEY=VALUE lines into os.environ WITHOUT overriding
variables that are already set — an explicit shell export or a cron
job sourcing a secrets file always wins over the repo-local file.
Values are never printed or logged anywhere.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
_LOADED = False


def load_dotenv(path: Path | None = None) -> bool:
    """Load `path` (default: <repo root>/.env) once. Returns True when a
    file was found and parsed."""
    global _LOADED
    if _LOADED:
        return False
    _LOADED = True
    path = path or (REPO_ROOT / ".env")
    try:
        # utf-8-sig: a .env saved by a Windows editor often starts with
        # a BOM, which plain utf-8 keeps glued to the first key name
        # (v3 bug — the first variable silently never loaded).
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return False
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
    return True
