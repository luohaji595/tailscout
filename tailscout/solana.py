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
Token-2022 mints extend the account past the 82-byte base: bytes
82..165 are zero padding, byte 165 is the AccountType (1 = Mint),
and TLV extension entries start at byte 166 (u16 type, u16 length,
then the value). Parsing TLV from any earlier offset reads padding
as extensions — v3 did exactly that (offset 83) and detected nothing.

Every failure mode (RPC down, account missing, malformed data) returns
checks with None fields plus an error note — "unavailable" is a
first-class result and is NEVER silently read as "safe".
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import struct
import time
import urllib.error
import urllib.request

# Public endpoint by default; point SOLANA_RPC_URL at any mainnet RPC
# (private endpoints are faster and not rate-limited as hard). Read
# LAZILY, inside each call — v3 froze it at import time, before
# load_dotenv() ran, so a .env-configured endpoint never took effect.
DEFAULT_RPC_URL = "https://api.mainnet-beta.solana.com"


def rpc_url() -> str:
    return os.environ.get("SOLANA_RPC_URL") or DEFAULT_RPC_URL
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
RPC_TIMEOUT = 12
_RPC_GAP = 0.15  # seconds between RPC calls; the public endpoint is shared

# Token-2022 extension type ids — the official SPL ExtensionType enum
# (spl-token-2022 ExtensionType). v3's table was shifted by several
# positions (it called 7 NonTransferable and 10 PermanentDelegate;
# the real ids are 9 and 12), so even a correctly-located extension
# would have been misnamed. Unknown ids are reported as their number,
# never dropped.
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

# Token-2022 mint account geometry: 82-byte base, padding up to the
# AccountType byte at offset 165 (1 = Mint), TLV entries from 166.
ACCOUNT_TYPE_OFFSET = 165
TLV_START_OFFSET = 166
ACCOUNT_TYPE_MINT = 1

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
        rpc_url(), data=body,
        headers={"content-type": "application/json",
                 "user-agent": "tailscout/0.3 (hackathon research agent)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            _last_call = time.monotonic()
            payload = json.load(resp)
    except (urllib.error.URLError, TimeoutError, ConnectionError,
            json.JSONDecodeError, http.client.HTTPException) as e:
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
    if out["token2022"] and len(data) > ACCOUNT_TYPE_OFFSET \
            and data[ACCOUNT_TYPE_OFFSET] == ACCOUNT_TYPE_MINT:
        # TLV entries start at byte 166, after the padding region and
        # the AccountType byte. A (0, 0) header is the Uninitialized /
        # padding terminator; a length running past the buffer is
        # malformed — stop rather than guess in both cases.
        offset = TLV_START_OFFSET
        seen = []
        while offset + 4 <= len(data):
            ext_type, ext_len = struct.unpack_from("<HH", data, offset)
            if ext_type == 0 and ext_len == 0:
                break  # padding / end of extensions
            if ext_len > len(data) - (offset + 4):
                break  # malformed; stop rather than guess
            seen.append(EXTENSION_NAMES.get(ext_type, f"Extension#{ext_type}"))
            offset += 4 + ext_len
        out["extensions"] = seen
    return out


def get_mint_checks(mint_address: str) -> dict:
    """Full on-chain check for one mint: authorities, supply, holder
    concentration, Token-2022 extensions. Never raises.

    Failure taxonomy (v4): transport-level failures (timeout,
    connection, RPC transport error) set checks["transport_error"] —
    only those feed the circuit breaker in checks.run_checks. A mint
    account that does not exist (value: null) is a successful round
    trip with a negative answer and is NOT a transport error."""
    checks: dict = {"errors": []}
    try:
        result = _rpc("getAccountInfo", [mint_address, {"encoding": "base64"}])
    except SolanaRPCError as e:
        checks["errors"].append(str(e))
        checks["transport_error"] = True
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
            checks["transport_error"] = True
    return checks
