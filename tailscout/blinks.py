"""Solana Actions / Blinks v2 + unsigned Memo v2 attestation transaction builder (stdlib only).

Builds:
  1. Spec-compliant Solana Actions (`actions.json` + GET Action metadata)
     so wallets/Blinks clients can surface TailScout's risk-gated audit
     verdict and Jupiter swap warning directly.
  2. Real unsigned Solana Legacy Transaction invoking Memo v2
     (`MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr`) to anchor an audit
     attestation on-chain (`tailscout:v5:<mint>:score=<score>:slot=<slot>`).
     No private keys are ever requested or touched — the wallet signs client-side.
"""

from __future__ import annotations

import base64
import urllib.parse

MEMO_PROGRAM_ID = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"
DEFAULT_FEE_PAYER = "11111111111111111111111111111111"
_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {ch: i for i, ch in enumerate(_B58_ALPHABET)}


def b58decode(s: str) -> bytes:
    if not isinstance(s, str) or not s:
        raise ValueError("empty base58 string")
    num = 0
    for ch in s:
        if ch not in _B58_MAP:
            raise ValueError(f"invalid base58 char: {ch!r}")
        num = num * 58 + _B58_MAP[ch]
    pad = len(s) - len(s.lstrip("1"))
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    return b"\x00" * pad + raw


def b58encode(data: bytes) -> str:
    num = int.from_bytes(data, "big")
    chars = []
    while num:
        num, rem = divmod(num, 58)
        chars.append(_B58_ALPHABET[rem])
    pad = len(data) - len(data.lstrip(b"\x00"))
    return "1" * pad + "".join(reversed(chars))


def _encode_compact_u16(n: int) -> bytes:
    out = bytearray()
    val = n
    while True:
        elem = val & 0x7F
        val >>= 7
        if val == 0:
            out.append(elem)
            break
        out.append(elem | 0x80)
    return bytes(out)


def build_memo_text(mint: str, score: int | None, flags: list[str],
                    slot: int | None = None) -> str:
    flag_part = ",".join(flags[:5]) if flags else "CLEAN"
    sc = "na" if score is None else str(score)
    sl = str(slot) if slot is not None else "latest"
    return f"tailscout:v5:{mint}:score={sc}:flags={flag_part}:slot={sl}"[:220]


def build_unsigned_memo_tx(payer_pubkey: str, memo_text: str,
                           recent_blockhash: str) -> str:
    """Serialize a spec-valid unsigned Solana Legacy Transaction with 1 Memo v2 ix."""
    payer = b58decode(payer_pubkey)
    memo_prog = b58decode(MEMO_PROGRAM_ID)
    bh = b58decode(recent_blockhash)
    if len(payer) != 32:
        raise ValueError("payer pubkey must be 32 bytes")
    if len(bh) != 32:
        raise ValueError("recent_blockhash must be 32 bytes")
    memo_bytes = memo_text.encode("utf-8")

    # Header: 1 required signature, 0 readonly signed, 1 readonly unsigned (Memo program)
    header = bytes((1, 0, 1))
    account_keys = _encode_compact_u16(2) + payer + memo_prog
    # Instruction: program_id_index=1, 1 account index [0] (signer), data=memo_bytes
    ix = (
        bytes((1,))
        + _encode_compact_u16(1)
        + bytes((0,))
        + _encode_compact_u16(len(memo_bytes))
        + memo_bytes
    )
    message = header + account_keys + bh + _encode_compact_u16(1) + ix
    # 1 empty 64-byte signature slot for wallet signing
    tx = _encode_compact_u16(1) + (b"\x00" * 64) + message
    return base64.b64encode(tx).decode("ascii")


def build_actions_json() -> dict:
    return {
        "rules": [
            {"pathPattern": "/api/actions/*", "apiPath": "/api/actions/*"},
            {"pathPattern": "/actions/*", "apiPath": "/api/actions/*"},
        ]
    }


def build_action_get(mint: str, name: str, score: int | None,
                     flags: list[str], slot: int | None = None,
                     base_url: str = "") -> dict:
    """Solana Actions v2 GET metadata, risk-gated on audit flags."""
    prefix = base_url.rstrip("/")
    enc_mint = urllib.parse.quote(str(mint or ""), safe="")
    risk_status = "HIGH RISK — FLAGGED" if flags else "CLEAN — VERIFIED"
    flag_str = ", ".join(flags) if flags else "No risk flags fired"
    sc_txt = f"{score}/100" if score is not None else "N/A"
    slot_txt = f" · slot {slot}" if slot is not None else ""
    return {
        "type": "action",
        "icon": "https://raw.githubusercontent.com/solana-labs/token-list/main/assets/mainnet/So11111111111111111111111111111111111111112/logo.png",
        "title": f"TailScout Audit · {name} ({sc_txt})",
        "description": (
            f"Status: {risk_status}{slot_txt}. Flags: {flag_str}. "
            "Sign an unsigned Memo v2 transaction to anchor this TailScout "
            "on-chain verification receipt on Solana."
        ),
        "label": "Attest Audit On-Chain (Memo v2)",
        "disabled": False,
        "links": {
            "actions": [
                {
                    "type": "transaction",
                    "label": (
                        f"⚠ Anchor Risk Receipt ({len(flags)} flags)"
                        if flags else f"✓ Anchor Clean Audit ({sc_txt})"
                    ),
                    "href": f"{prefix}/api/actions/attest?mint={enc_mint}",
                }
            ]
        },
        "risk_gate": {
            "mint": mint,
            "score": score,
            "flags": flags,
            "safe_to_swap_default": len(flags) == 0,
            "jupiter_swap_url": f"https://jup.ag/swap/SOL-{enc_mint}",
        },
    }
