"""Pure stdlib JSON-RPC 2.0 stdio MCP server for TailScout (protocol 2024-11-05).

Exposes 4 Solana long-tail research & verification tools over stdio:
  - tailscout_scan_demo:     offline scan on recorded fixture (ranked pools + risk alerts)
  - tailscout_inspect_mint:  live Solana RPC + Token-2022 + GeckoTerminal + Jupiter + RugCheck audit
  - tailscout_solana_checks: byte-level SPL / Token-2022 mint & top-10 holder RPC check
  - tailscout_build_blink:   Solana Actions v2 GET metadata + unsigned Memo v2 transaction
"""

from __future__ import annotations

import json
import sys
from typing import Any

from . import agent as agent_mod, blinks, checks as checks_mod, defi_checks, demo as demo_mod
from . import model as model_mod, scoring as scoring_mod, solana
from .client import CoinGeckoClient, CoinGeckoError

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "tailscout", "version": "0.5.0"}


def _candidate_summary(c: model_mod.Candidate) -> dict:
    """Serialize a scored Candidate into a concise JSON-safe dict."""
    ch = c.checks or {}
    return {
        "key": c.key,
        "name": c.name,
        "source": c.source,
        "score": c.score,
        "raw_score": c.raw_score,
        "breakdown": dict(c.breakdown),
        "price_usd": c.price_usd,
        "change_h1": c.change_h1,
        "change_h6": c.change_h6,
        "change_h24": c.change_h24,
        "volume_h1": c.volume_h1,
        "volume_h6": c.volume_h6,
        "volume_h24": c.volume_h24,
        "liquidity_usd": c.liquidity_usd,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "buys_h1": c.buys_h1,
        "sells_h1": c.sells_h1,
        "buys_h24": c.buys_h24,
        "sells_h24": c.sells_h24,
        "pool_address": c.address,
        "token_address": c.token_address,
        "coin_id": c.coin_id,
        "flags": [{"code": code, "reason": reason} for code, reason in c.flags],
        "flag_codes": [code for code, _ in c.flags],
        "checks": {
            "authority_source": ch.get("authority_source"),
            "slot": ch.get("slot"),
            "valid_mint": ch.get("valid_mint"),
            "mint_authority_active": ch.get("mint_authority_active"),
            "freeze_authority_active": ch.get("freeze_authority_active"),
            "top10_share": ch.get("top10_share") if ch.get("top10_share") is not None else ch.get("cg_top10_share"),
            "token2022": ch.get("token2022"),
            "extensions": ch.get("extensions") or [],
            "gt_score": ch.get("gt_score"),
            "exit_checked": ch.get("exit_checked"),
            "exit_routable": ch.get("exit_routable"),
            "exit_price_impact_pct": ch.get("exit_price_impact_pct"),
            "roundtrip_retention_pct": ch.get("roundtrip_retention_pct"),
            "lp_locked_pct": ch.get("lp_locked_pct"),
            "rugcheck_score": ch.get("rugcheck_score"),
        } if ch else {},
    }


def _pool_sort_key(c: model_mod.Candidate) -> tuple:
    verified = 1 if (c.checks or {}).get("authority_source") else 0
    return (verified, c.score)


def tool_scan_demo(limit: int = 10) -> dict:
    """Offline scan on recorded fixture returning ranked top verified pools + risk alerts."""
    try:
        cap = max(1, min(int(limit), 50))
    except (TypeError, ValueError):
        cap = 10
    client = demo_mod.DemoClient()
    trending, _ = client.trending_pools()
    new, _ = client.new_pools()
    markets, _ = client.solana_markets()
    sol, _ = client.sol_price()

    candidates = model_mod.normalize(trending, new, markets)
    ranked = scoring_mod.score_all(candidates)
    meta_checks: dict = {}
    if ranked:
        meta_checks = checks_mod.run_checks(
            client, ranked, mint_checks_fn=demo_mod.demo_mint_checks(client.fixture)
        )
        for c in ranked:
            if c.checks:
                scoring_mod.apply_additional_flags(c, checks_mod.chain_flags(c.checks))
        ranked = sorted(ranked, key=lambda c: c.score, reverse=True)

    clean_pools = sorted(
        (c for c in ranked if not c.flags and c.source != "market"),
        key=_pool_sort_key,
        reverse=True,
    )
    flagged = [c for c in ranked if c.flags]
    return {
        "mode": "demo",
        "recorded_at": client.fixture.get("recorded_at"),
        "sol_price": sol,
        "total_candidates": len(ranked),
        "unflagged_pools_count": len(clean_pools),
        "flagged_count": len(flagged),
        "checks_summary": meta_checks,
        "top_verified_pools": [_candidate_summary(c) for c in clean_pools[:cap]],
        "risk_alerts": [_candidate_summary(c) for c in flagged[:cap]],
    }


class _CachedTokenClient:
    """Proxy client caching token_info so _cg_token_extras avoids duplicate HTTP calls."""

    def __init__(self, inner, cached_info: tuple[dict | None, str | None]):
        self._inner = inner
        self._cached_info = cached_info

    def token_info(self, token_address: str):
        return self._cached_info

    def token_top_holders(self, token_address: str):
        return self._inner.token_top_holders(token_address)


def _default_live_client(public: bool = True):
    if public:
        return CoinGeckoClient(public=True)
    try:
        return CoinGeckoClient()
    except CoinGeckoError:
        return CoinGeckoClient(public=True)


def inspect_mint(
    mint_address: str,
    client=None,
    public: bool = False,
    base_url: str = "",
    mint_checks_fn=None,
    exit_checks_fn=None,
    rugcheck_fn=None,
) -> dict:
    """Run deep single-token audit across Solana RPC, GeckoTerminal/CG, Jupiter, and RugCheck."""
    mint = (mint_address or "").strip()
    if not mint:
        raise ValueError("mint_address is required")

    if client is None:
        client = _default_live_client(public=public)

    mint_fn = mint_checks_fn or (lambda m: solana.get_mint_checks(m, include_slot=True))
    jup_fn = exit_checks_fn or defi_checks.check_jupiter_exit
    rug_fn = rugcheck_fn or defi_checks.check_rugcheck_summary

    rpc_checks = mint_fn(mint)
    checks = dict(rpc_checks)

    token_attrs, info_err = client.token_info(mint)
    if token_attrs or info_err:
        checks_mod._cg_token_extras(_CachedTokenClient(client, (token_attrs, info_err)), mint, checks)

    if hasattr(client, "token_pools"):
        pools_payload, pools_err = client.token_pools(mint)
    elif hasattr(client, "fixture") and isinstance(client.fixture, dict):
        matches = []
        for key in ("trending_pools", "new_pools", "megafilter_pools"):
            for item in (client.fixture.get(key) or {}).get("data") or []:
                rels = item.get("relationships") or {}
                base_id = ((rels.get("base_token") or {}).get("data") or {}).get("id", "")
                if base_id.endswith(f"_{mint}"):
                    matches.append(item)
        pools_payload, pools_err = {"data": matches}, None
    else:
        pools_payload, pools_err = {"data": []}, None
    pool_cands: list[model_mod.Candidate] = []
    for item in (pools_payload or {}).get("data") or []:
        c = model_mod.pool_to_candidate(item, "token_pool")
        if c:
            if not c.token_address:
                c.token_address = mint
            pool_cands.append(c)

    jup = jup_fn(mint)
    rug = rug_fn(mint)
    checks.update(jup)
    checks.update(rug)
    checks_mod._resolve_unified(checks)

    c_flags = checks_mod.chain_flags(checks)
    checks["flag_codes"] = [code for code, _ in c_flags]

    scored_pools = scoring_mod.score_all(pool_cands)
    for pc in scored_pools:
        pc.checks = dict(checks)
        scoring_mod.apply_additional_flags(pc, c_flags)
    scored_pools.sort(key=lambda c: c.score, reverse=True)

    top_pool = scored_pools[0] if scored_pools else None
    attrs_dict = token_attrs if isinstance(token_attrs, dict) else {}
    raw_name = attrs_dict.get("name") or (top_pool.name if top_pool else mint)
    symbol = attrs_dict.get("symbol") or ""
    display_name = agent_mod.sanitize_untrusted(
        f"{raw_name} ({symbol})" if symbol and symbol not in str(raw_name) else str(raw_name)
    ) or mint

    if top_pool is not None:
        score = top_pool.score
        raw_score = top_pool.raw_score
        all_flags = list(top_pool.flags)
    else:
        all_flags = list(c_flags)
        score = None
        raw_score = None

    flag_codes = [code for code, _ in all_flags]
    blink = blinks.build_action_get(
        mint,
        display_name,
        score,
        flag_codes,
        slot=checks.get("slot"),
        base_url=base_url,
    )

    return {
        "mint_address": mint,
        "name": display_name,
        "symbol": symbol,
        "data_mode": getattr(client, "mode", "demo" if client.__class__.__name__ == "DemoClient" else "unknown"),
        "slot": checks.get("slot"),
        "authority_source": checks.get("authority_source"),
        "score": score,
        "raw_score": raw_score,
        "flag_codes": flag_codes,
        "flags": [{"code": code, "reason": reason} for code, reason in all_flags],
        "checks": checks,
        "solana_checks": rpc_checks,
        "token_info": attrs_dict,
        "token_info_error": info_err,
        "pools": [_candidate_summary(pc) for pc in scored_pools[:5]],
        "pools_error": pools_err,
        "jupiter_exit": jup,
        "rugcheck": rug,
        "blink_action": blink,
        "links": {
            "solscan_token": f"https://solscan.io/token/{mint}",
            "geckoterminal_token": f"https://www.geckoterminal.com/solana/tokens/{mint}",
            "rugcheck": f"https://rugcheck.xyz/tokens/{mint}",
            "jupiter_swap": f"https://jup.ag/swap/SOL-{mint}",
        },
    }


def tool_inspect_mint(mint_address: str, public: bool = True) -> dict:
    return inspect_mint(mint_address, public=public)


def tool_solana_checks(mint_address: str, include_slot: bool = True) -> dict:
    mint = (mint_address or "").strip()
    if not mint:
        raise ValueError("mint_address is required")
    res = solana.get_mint_checks(mint, include_slot=bool(include_slot))
    c_flags = checks_mod.chain_flags(res)
    return {
        **res,
        "mint_address": mint,
        "flag_codes": [code for code, _ in c_flags],
    }


def tool_build_blink(
    mint_address: str,
    name: str | None = None,
    score: int | None = None,
    flags: list[str] | None = None,
    slot: int | None = None,
    payer: str | None = None,
    blockhash: str | None = None,
    base_url: str = "",
) -> dict:
    mint = (mint_address or "").strip()
    if not mint:
        raise ValueError("mint_address is required")
    flag_list = [str(f) for f in (flags or [])]
    action = blinks.build_action_get(
        mint, name or mint, score, flag_list, slot=slot, base_url=base_url or ""
    )
    memo = blinks.build_memo_text(mint, score, flag_list, slot=slot)
    tx_b64 = None
    tx_error = None
    resolved_bh = blockhash
    resolved_payer = payer
    if payer or blockhash:
        resolved_payer = payer or blinks.DEFAULT_FEE_PAYER
        if not resolved_bh:
            resolved_bh = solana.get_latest_blockhash()
        if not resolved_bh:
            tx_error = "failed to fetch recent blockhash from Solana RPC"
        else:
            try:
                tx_b64 = blinks.build_unsigned_memo_tx(resolved_payer, memo, resolved_bh)
            except ValueError as e:
                tx_error = str(e)
    return {
        "mint_address": mint,
        "action": action,
        "memo": memo,
        "payer": resolved_payer,
        "blockhash": resolved_bh,
        "transaction": tx_b64,
        "tx_error": tx_error,
    }


TOOLS: dict[str, dict[str, Any]] = {
    "tailscout_scan_demo": {
        "fn": tool_scan_demo,
        "description": "Run an offline TailScout scan on the recorded Solana fixture and return ranked verified pools plus risk alerts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "Maximum top verified pools and risk alerts to return (default 10).",
                    "default": 10,
                }
            },
        },
    },
    "tailscout_inspect_mint": {
        "fn": tool_inspect_mint,
        "description": "Run a live audit on a Solana token mint using Solana RPC, GeckoTerminal, Jupiter v1 exit quotes, and RugCheck.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mint_address": {
                    "type": "string",
                    "description": "Solana token mint address (base58).",
                },
                "public": {
                    "type": "boolean",
                    "description": "Use keyless GeckoTerminal public mode (default true).",
                    "default": True,
                },
            },
            "required": ["mint_address"],
        },
    },
    "tailscout_solana_checks": {
        "fn": tool_solana_checks,
        "description": "Run byte-level SPL / Token-2022 mint account parsing and top-10 holder concentration check via Solana JSON-RPC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mint_address": {
                    "type": "string",
                    "description": "Solana token mint address (base58).",
                },
                "include_slot": {
                    "type": "boolean",
                    "description": "Include Solana slot timestamp (default true).",
                    "default": True,
                },
            },
            "required": ["mint_address"],
        },
    },
    "tailscout_build_blink": {
        "fn": tool_build_blink,
        "description": "Build Solana Actions v2 GET metadata and an optional unsigned Memo v2 attestation transaction.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mint_address": {"type": "string", "description": "Solana token mint address."},
                "name": {"type": "string", "description": "Optional token display name."},
                "score": {"type": ["integer", "null"], "description": "Optional audit score (0-100)."},
                "flags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Risk flag codes for risk-gating.",
                },
                "slot": {"type": ["integer", "null"], "description": "Solana slot."},
                "payer": {"type": "string", "description": "Optional base58 fee-payer pubkey to build an unsigned Memo v2 tx."},
                "blockhash": {"type": "string", "description": "Optional base58 recent blockhash (fetched via RPC if omitted when payer is set)."},
                "base_url": {"type": "string", "description": "Optional Actions server base URL."},
            },
            "required": ["mint_address"],
        },
    },
}


def _rpc_result(msg_id: Any, result: Any) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _rpc_error(msg_id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def handle_message(msg: dict) -> dict | None:
    """Process a single JSON-RPC 2.0 MCP message; return None for notifications."""
    if not isinstance(msg, dict):
        return _rpc_error(None, -32600, "Invalid Request")
    msg_id = msg.get("id")
    method = msg.get("method")
    if not isinstance(method, str):
        return None if msg_id is None else _rpc_error(msg_id, -32600, "Invalid Request")

    if method == "notifications/initialized" or (method.startswith("notifications/") and msg_id is None):
        return None

    if msg_id is None:
        return None

    if method == "initialize":
        return _rpc_result(
            msg_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        )

    if method == "ping":
        return _rpc_result(msg_id, {})

    if method == "tools/list":
        return _rpc_result(
            msg_id,
            {
                "tools": [
                    {
                        "name": name,
                        "description": spec["description"],
                        "inputSchema": spec["inputSchema"],
                    }
                    for name, spec in TOOLS.items()
                ]
            },
        )

    if method == "tools/call":
        params = msg.get("params") or {}
        if not isinstance(params, dict):
            return _rpc_error(msg_id, -32602, "Invalid params")
        name = params.get("name")
        spec = TOOLS.get(name)
        if spec is None:
            return _rpc_error(msg_id, -32602, f"Unknown tool: {name}")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return _rpc_error(msg_id, -32602, "Tool arguments must be an object")
        try:
            payload = spec["fn"](**args)
            is_error = False
        except (TypeError, ValueError) as e:
            payload = {"error": str(e)}
            is_error = True
        except Exception as e:
            payload = {"error": f"tool execution failed: {e}"}
            is_error = True
        return _rpc_result(
            msg_id,
            {
                "content": [
                    {"type": "text", "text": json.dumps(payload, indent=2, ensure_ascii=False, default=str)}
                ],
                "isError": is_error,
            },
        )

    return _rpc_error(msg_id, -32601, f"Method not found: {method}")


def run_stdio() -> None:
    """Run the newline-delimited JSON-RPC 2.0 MCP server over stdin/stdout."""
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as e:
            resp = _rpc_error(None, -32700, f"Parse error: {e}")
        else:
            resp = handle_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False, default=str) + "\n")
            sys.stdout.flush()
