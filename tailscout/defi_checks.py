"""Live DeFi exitability & LP-risk probes via Jupiter v1 and RugCheck (stdlib only).

Complements Solana JSON-RPC mint checks and CoinGecko pool telemetry with:
  1. Jupiter Quote API (lite-api.jup.ag/swap/v1/quote): tests whether a
     modest 0.1 SOL -> token -> SOL round-trip actually routes and measures
     real exit price impact (catches unsellable honeypots & fake liquidity).
  2. RugCheck Summary API (api.rugcheck.xyz/v1/tokens/{mint}/report/summary):
     surfaces LP lock/burn status and mutable-metadata warnings.
"""

from __future__ import annotations

import http.client
import json
import math
import ssl
import urllib.error
import urllib.parse
import urllib.request

WSOL_MINT = "So11111111111111111111111111111111111111112"
JUPITER_QUOTE_URL = "https://lite-api.jup.ag/swap/v1/quote"
RUGCHECK_SUMMARY_URL = "https://api.rugcheck.xyz/v1/tokens/{mint}/report/summary"
PROBE_SOL_LAMPORTS = 100_000_000  # 0.1 SOL
TIMEOUT = 5


def _get_json(url: str, timeout: int = TIMEOUT):
    req = urllib.request.Request(
        url,
        headers={
            "accept": "application/json",
            "user-agent": "tailscout/0.5 (hackathon research agent)",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def check_jupiter_exit(mint_address: str, amount_lamports: int = PROBE_SOL_LAMPORTS) -> dict:
    """Verify two-way swap routing (SOL -> token -> SOL) via Jupiter v1."""
    out: dict = {
        "exit_checked": False,
        "exit_routable": None,
        "exit_price_impact_pct": None,
        "roundtrip_retention_pct": None,
        "exit_error": None,
    }
    if not mint_address or mint_address == WSOL_MINT:
        return out
    try:
        buy_qs = urllib.parse.urlencode({
            "inputMint": WSOL_MINT,
            "outputMint": mint_address,
            "amount": amount_lamports,
            "slippageBps": 500,
        })
        buy_q = _get_json(f"{JUPITER_QUOTE_URL}?{buy_qs}")
        out_amt = int(buy_q.get("outAmount") or 0)
        if out_amt <= 0:
            out["exit_checked"] = True
            out["exit_routable"] = False
            out["exit_error"] = "zero buy quote output"
            return out

        sell_qs = urllib.parse.urlencode({
            "inputMint": mint_address,
            "outputMint": WSOL_MINT,
            "amount": out_amt,
            "slippageBps": 500,
        })
        sell_q = _get_json(f"{JUPITER_QUOTE_URL}?{sell_qs}")
        back_lamports = int(sell_q.get("outAmount") or 0)
        out["exit_checked"] = True
        out["exit_routable"] = back_lamports > 0
        raw_imp = sell_q.get("priceImpactPct")
        if raw_imp is not None:
            try:
                imp = abs(float(raw_imp)) * 100.0 if abs(float(raw_imp)) <= 1.0 else abs(float(raw_imp))
                if math.isfinite(imp):
                    out["exit_price_impact_pct"] = round(imp, 2)
            except (TypeError, ValueError):
                pass
        if back_lamports > 0:
            out["roundtrip_retention_pct"] = round(
                (back_lamports / amount_lamports) * 100.0, 2)
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            out["exit_checked"] = True
            out["exit_routable"] = False
            out["exit_error"] = f"no route (HTTP {e.code})"
        else:
            out["exit_error"] = f"jupiter HTTP {e.code}"
    except (urllib.error.URLError, TimeoutError, ConnectionError,
            http.client.HTTPException, ssl.SSLError,
            json.JSONDecodeError, UnicodeDecodeError, ValueError, TypeError) as e:
        out["exit_error"] = str(e)
    return out


def check_rugcheck_summary(mint_address: str) -> dict:
    """Query RugCheck summary for LP lock/burn & contract risk flags."""
    out: dict = {
        "rugcheck_score": None,
        "lp_locked_pct": None,
        "rugcheck_risks": [],
        "rugcheck_error": None,
    }
    if not mint_address or mint_address == WSOL_MINT:
        return out
    try:
        data = _get_json(RUGCHECK_SUMMARY_URL.format(
            mint=urllib.parse.quote(mint_address, safe="")))
    except (urllib.error.URLError, TimeoutError, ConnectionError,
            http.client.HTTPException, ssl.SSLError,
            json.JSONDecodeError, UnicodeDecodeError) as e:
        out["rugcheck_error"] = str(e)
        return out
    if not isinstance(data, dict):
        return out
    sc = data.get("score_normalised")
    if sc is None:
        sc = data.get("score")
    try:
        if sc is not None and math.isfinite(float(sc)):
            out["rugcheck_score"] = round(float(sc), 1)
    except (TypeError, ValueError):
        pass
    lp = data.get("lpLockedPct")
    try:
        if lp is not None and math.isfinite(float(lp)):
            out["lp_locked_pct"] = round(float(lp), 1)
    except (TypeError, ValueError):
        pass
    risks = []
    for r in data.get("risks") or []:
        if isinstance(r, dict) and r.get("name"):
            risks.append({
                "name": str(r["name"]),
                "level": str(r.get("level") or "warn"),
                "description": str(r.get("description") or "")[:160],
            })
    out["rugcheck_risks"] = risks[:8]
    return out
