"""Solana on-chain verification via public/custom JSON-RPC (stdlib only).

Verifies SPL Token and Token-2022 mint accounts byte-by-byte:
  - Confirms account owner is TOKEN_PROGRAM or TOKEN2022_PROGRAM
  - Confirms initialized flag (byte 45 == 1) and valid COption tags (0 or 1)
  - Extracts mint/freeze authority status, raw supply, decimals
  - Decodes Token-2022 TLV extensions starting at byte 166 (AccountType byte 165)
  - Queries getTokenLargestAccounts for top-10 holder concentration
  - Queries getSlot & getLatestBlockhash for cryptographic timestamping & Blinks
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import ssl
import struct
import threading
import time
import urllib.error
import urllib.request

from .envload import load_dotenv

DEFAULT_RPC_URL = "https://api.mainnet-beta.solana.com"


def rpc_url() -> str:
    load_dotenv()
    return os.environ.get("SOLANA_RPC_URL") or DEFAULT_RPC_URL


TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
VALID_MINT_OWNERS = {TOKEN_PROGRAM, TOKEN2022_PROGRAM}

RPC_TIMEOUT = 6
_RPC_GAP = 0.08

EXTENSION_NAMES = {
    0: "Uninitialized", 1: "TransferFeeConfig", 2: "TransferFeeAmount",
    3: "MintCloseAuthority", 4: "ConfidentialTransferMint",
    5: "ConfidentialTransferAccount", 6: "DefaultAccountState",
    7: "ImmutableOwner", 8: "MemoTransfer", 9: "NonTransferable",
    10: "InterestBearingConfig", 11: "CpiGuard", 12: "PermanentDelegate",
    13: "NonTransferableAccount", 14: "TransferHook",
    15: "TransferHookAccount", 16: "ConfidentialTransferFeeConfig",
    17: "ConfidentialTransferFeeAmount", 18: "MetadataPointer",
    19: "TokenMetadata", 20: "GroupPointer", 21: "TokenGroup",
    22: "GroupMemberPointer", 23: "TokenGroupMember",
    25: "ScaledUiAmountConfig", 26: "PausableConfig",
    27: "PausableAccount",
}

ACCOUNT_TYPE_OFFSET = 165
TLV_START_OFFSET = 166
ACCOUNT_TYPE_MINT = 1

_last_call = 0.0
_rpc_lock = threading.Lock()


class SolanaRPCError(Exception):
    pass


def _throttle_rpc() -> None:
    global _last_call
    with _rpc_lock:
        elapsed = time.monotonic() - _last_call
        if elapsed < _RPC_GAP:
            time.sleep(_RPC_GAP - elapsed)
        _last_call = time.monotonic()


def _rpc(method: str, params: list, timeout: int = RPC_TIMEOUT, retries: int = 2):
    global _last_call
    last_err: Exception | None = None
    for attempt in range(max(1, retries)):
        _throttle_rpc()
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                           "params": params}).encode()
        req = urllib.request.Request(
            rpc_url(), data=body,
            headers={"content-type": "application/json",
                     "user-agent": "tailscout/0.5 (hackathon research agent)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.load(resp)
            if isinstance(payload, dict) and payload.get("error"):
                raise SolanaRPCError(f"{method} RPC error: {payload['error']}")
            return (payload or {}).get("result")
        except urllib.error.HTTPError as e:
            last_err = e
            # Retry once on 429 rate-limit (skip sleep when RPC timeout <= 6);
            # let 5xx propagate to breaker promptly
            if e.code == 429 and attempt + 1 < retries:
                if timeout > 6:
                    time.sleep(0.5)
                continue
            raise SolanaRPCError(f"{method} failed: {e}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError,
                json.JSONDecodeError, http.client.HTTPException,
                ssl.SSLError, UnicodeDecodeError) as e:
            raise SolanaRPCError(f"{method} failed: {e}") from e
        finally:
            with _rpc_lock:
                _last_call = time.monotonic()
    raise SolanaRPCError(f"{method} failed: {last_err}")


def get_slot() -> int | None:
    try:
        res = _rpc("getSlot", [])
        return int(res) if res is not None else None
    except (SolanaRPCError, TypeError, ValueError):
        return None


def get_latest_blockhash() -> str | None:
    try:
        res = _rpc("getLatestBlockhash", [{"commitment": "finalized"}])
        return ((res or {}).get("value") or {}).get("blockhash")
    except SolanaRPCError:
        return None


def parse_mint_account(data: bytes, owner: str) -> dict:
    """Parse raw SPL / Token-2022 mint account bytes.

    Rejects accounts not owned by TOKEN_PROGRAM / TOKEN2022_PROGRAM,
    uninitialized mints (byte 45 != 1), or invalid COption tags so a
    random non-mint account can never falsely report "renounced".
    """
    out = {
        "program": owner,
        "token2022": owner == TOKEN2022_PROGRAM,
        "valid_mint": False,
        "mint_authority_active": None,
        "freeze_authority_active": None,
        "supply_raw": None,
        "decimals": None,
        "extensions": [],
    }
    if owner not in VALID_MINT_OWNERS or len(data) < 82:
        return out
    mint_tag = struct.unpack_from("<I", data, 0)[0]
    is_initialized = data[45]
    freeze_tag = struct.unpack_from("<I", data, 46)[0]
    if is_initialized != 1 or mint_tag not in (0, 1) or freeze_tag not in (0, 1):
        return out

    out["valid_mint"] = True
    out["mint_authority_active"] = mint_tag == 1
    out["supply_raw"] = struct.unpack_from("<Q", data, 36)[0]
    out["decimals"] = data[44]
    out["freeze_authority_active"] = freeze_tag == 1
    if out["token2022"] and len(data) > ACCOUNT_TYPE_OFFSET \
            and data[ACCOUNT_TYPE_OFFSET] == ACCOUNT_TYPE_MINT:
        offset = TLV_START_OFFSET
        seen = []
        while offset + 4 <= len(data):
            ext_type, ext_len = struct.unpack_from("<HH", data, offset)
            if ext_type == 0 and ext_len == 0:
                break
            if ext_len > len(data) - (offset + 4):
                break
            seen.append(EXTENSION_NAMES.get(ext_type, f"Extension#{ext_type}"))
            offset += 4 + ext_len
        out["extensions"] = seen
    return out


def get_mint_checks(mint_address: str, include_slot: bool = False) -> dict:
    """Full on-chain check for one mint. Never raises."""
    checks: dict = {"errors": []}
    try:
        result = _rpc("getAccountInfo", [mint_address, {"encoding": "base64"}])
    except SolanaRPCError as e:
        checks["errors"].append(str(e))
        checks["transport_error"] = True
        return checks
    ctx_slot = ((result or {}).get("context") or {}).get("slot")
    if ctx_slot is not None:
        checks["slot"] = int(ctx_slot)
    elif include_slot:
        checks["slot"] = get_slot()

    value = (result or {}).get("value")
    if not value:
        checks["errors"].append("mint account not found on-chain")
        return checks
    try:
        raw = base64.b64decode((value.get("data") or [""])[0])
    except (ValueError, IndexError, TypeError) as e:
        checks["errors"].append(f"undecodable account data: {e}")
        return checks
    owner = value.get("owner") or ""
    parsed = parse_mint_account(raw, owner)
    checks.update(parsed)
    if not parsed.get("valid_mint"):
        checks["errors"].append(f"invalid or uninitialized mint account (owner={owner})")
        return checks

    supply = parsed.get("supply_raw")
    if supply:
        try:
            largest = _rpc(
                "getTokenLargestAccounts",
                [mint_address],
                timeout=min(RPC_TIMEOUT, 3),
                retries=1 if RPC_TIMEOUT <= 6 else 2,
            )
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
            # getAccountInfo already succeeded above, so RPC is reachable;
            # a rate-limit/error on getTokenLargestAccounts must not trip the
            # whole-scan RPC circuit breaker or discard verified mint checks.
            checks["errors"].append(str(e))
    return checks
