"""Solana on-chain verification via the public JSON-RPC (stdlib only).

What market data cannot tell you, the mint account can:
  - Is the mint authority still active? (creator can print new supply)
  - Is the freeze authority still active? (creator can freeze wallets)
  - How concentrated are the largest holders? (top-10 share of supply)
  - Is it a Token-2022 mint, and does it carry dangerous extensions
    (permanent delegate, non-transferable, ...)?

SPL Token mint account layout (82-byte base, little-endian):
  bytes  0.. 4  mint_authority COption tag (0 = none, 1 = some)
  bytes  4..36  mint_authority pubkey (when tag = 1)
  bytes 36..44  supply (u64, raw units)
  byte  44      decimals
  byte  45      is_initialized
  bytes 46..50  freeze_authority COption tag
  bytes 50..82  freeze_authority pubkey (when tag = 1)
Token-2022 mints append TLV extension entries after byte 82
(byte 82 = account type, entries from byte 83: u16 type, u16 length).

Every failure mode (RPC down, account missing, malformed data) returns
checks with None fields plus an error note — "unavailable" is a
first-class result and is NEVER silently read as "safe".
"""

from __future__ import annotations

import base64
import json
import os
import struct
import time
import urllib.error
import urllib.request

# Public endpoint by default; point SOLANA_RPC_URL at any mainnet RPC
# (private endpoints are faster and not rate-limited as hard).
RPC_URL = os.environ.get("SOLANA_RPC_URL",
                         "https://api.mainnet-beta.solana.com")
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
RPC_TIMEOUT = 12
_RPC_GAP = 0.15  # seconds between RPC calls; the public endpoint is shared

# Token-2022 extension type ids worth naming (full registry not needed —
# unknown ids are reported as their number, never dropped).
EXTENSION_NAMES = {
    0: "TransferFeeConfig", 1: "TransferFeeAmount", 2: "MintCloseAuthority",
    3: "ConfidentialTransferMint", 4: "DefaultAccountState",
    5: "ImmutableOwner", 6: "MemoTransfer", 7: "NonTransferable",
    8: "InterestBearingConfig", 9: "CpiGuard", 10: "PermanentDelegate",
    11: "NonTransferableAccount", 12: "TransferHook",
    13: "TransferHookAccount", 16: "MetadataPointer", 17: "TokenMetadata",
    18: "GroupPointer", 19: "TokenGroup", 20: "GroupMemberPointer",
    21: "TokenGroupMember", 22: "ScaledUiAmountConfig", 23: "PausableConfig",
}

_last_call = 0.0


class SolanaRPCError(Exception):
    pass


def _rpc(method: str, params: list, timeout: int = RPC_TIMEOUT):
    global _last_call
    elapsed = time.monotonic() - _last_call
    if elapsed < _RPC_GAP:
        time.sleep(_RPC_GAP - elapsed)
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                       "params": params}).encode()
    req = urllib.request.Request(
        RPC_URL, data=body,
        headers={"content-type": "application/json",
                 "user-agent": "tailscout/0.3 (hackathon research agent)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            _last_call = time.monotonic()
            payload = json.load(resp)
    except (urllib.error.URLError, TimeoutError, ConnectionError,
            json.JSONDecodeError) as e:
        raise SolanaRPCError(f"{method} failed: {e}") from e
    if isinstance(payload, dict) and payload.get("error"):
        raise SolanaRPCError(f"{method} RPC error: {payload['error']}")
    return (payload or {}).get("result")


def parse_mint_account(data: bytes, owner: str) -> dict:
    """Parse raw mint account bytes into check fields. Pure function —
    unit-tested against hand-built fixtures."""
    out = {
        "program": owner,
        "token2022": owner == TOKEN2022_PROGRAM,
        "mint_authority_active": None,
        "freeze_authority_active": None,
        "supply_raw": None,
        "decimals": None,
        "extensions": [],
    }
    if len(data) < 82:
        return out
    mint_tag = struct.unpack_from("<I", data, 0)[0]
    out["mint_authority_active"] = mint_tag == 1
    out["supply_raw"] = struct.unpack_from("<Q", data, 36)[0]
    out["decimals"] = data[44]
    freeze_tag = struct.unpack_from("<I", data, 46)[0]
    out["freeze_authority_active"] = freeze_tag == 1
    if out["token2022"] and len(data) > 83:
        # TLV entries after the account-type byte; padding is zeroed, so
        # a (0, 0) header after real entries ends the walk in practice —
        # guard by requiring forward progress and known-ish lengths.
        offset = 83
        seen = []
        while offset + 4 <= len(data):
            ext_type, ext_len = struct.unpack_from("<HH", data, offset)
            if ext_type == 0 and ext_len == 0 and not seen:
                break  # padding only
            if ext_len > len(data) - (offset + 4):
                break  # malformed; stop rather than guess
            seen.append(EXTENSION_NAMES.get(ext_type, f"Extension#{ext_type}"))
            offset += 4 + ext_len
            if ext_type == 0 and ext_len == 0:
                break
        out["extensions"] = seen
    return out


def get_mint_checks(mint_address: str) -> dict:
    """Full on-chain check for one mint: authorities, supply, holder
    concentration, Token-2022 extensions. Never raises."""
    checks: dict = {"errors": []}
    try:
        result = _rpc("getAccountInfo", [mint_address, {"encoding": "base64"}])
    except SolanaRPCError as e:
        checks["errors"].append(str(e))
        return checks
    value = (result or {}).get("value")
    if not value:
        checks["errors"].append("mint account not found on-chain")
        return checks
    try:
        raw = base64.b64decode((value.get("data") or [""])[0])
    except (ValueError, IndexError, TypeError) as e:
        checks["errors"].append(f"undecodable account data: {e}")
        return checks
    parsed = parse_mint_account(raw, value.get("owner") or "")
    checks.update(parsed)
    supply = parsed.get("supply_raw")
    if supply:
        try:
            largest = _rpc("getTokenLargestAccounts", [mint_address])
            accounts = (largest or {}).get("value") or []
            top10_raw = 0
            for acc in accounts[:10]:
                try:
                    top10_raw += int(acc.get("amount") or 0)
                except (TypeError, ValueError):
                    continue
            checks["top_holders_seen"] = len(accounts)
            checks["top10_share"] = round(top10_raw / supply, 4)
        except SolanaRPCError as e:
            checks["errors"].append(str(e))
    return checks
