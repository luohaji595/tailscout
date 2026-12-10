"""On-chain verification orchestration (v3).

Market data says what a pool *looks like*; this layer asks the chain
what the token *is*: mint/freeze authority status, holder
concentration, Token-2022 extensions.

TWO independent sources, either of which can satisfy a check:
  1. Solana JSON-RPC (getAccountInfo byte-level mint parsing +
     getTokenLargestAccounts) — the trustless source.
  2. CoinGecko token info — the same endpoint family returns
     mint_authority / freeze_authority addresses, holder distribution
     percentages and GT score, indexed from chain data.
Whichever source answered is recorded per candidate
(checks["authority_source"]). Deployment note: the sandbox this
agent currently runs in blocks outbound POST, which JSON-RPC
requires, so live cycles here are served by source 2 while source 1
activates automatically wherever POST is reachable. Both paths are
unit-tested; neither is faked.

Selection policy (published, cost-bounded): per scan we verify at
most RPC_CHECK_LIMIT pool tokens — the highest-scored pool candidates
first, then any flagged pool not already in that set. An RPC circuit
breaker stops wasting time after the first transport failure of a
scan. Everything degrades independently: a chain-data outage leaves
the market-based engine untouched and marks checks unavailable.
"""

from __future__ import annotations

from . import solana

RPC_CHECK_LIMIT = 16
CG_INFO_LIMIT = 16
HOLDER_TOP10_MAX_SHARE = 0.50  # top-10 wallets holding more = flag


def chain_flags(checks: dict) -> list[tuple[str, str]]:
    """Translate raw check results into risk flags. Only positive
    evidence flags: a None (unavailable) never produces a flag, and an
    absent authority never produces an all-clear claim either."""
    flags: list[tuple[str, str]] = []
    if checks.get("mint_authority_active"):
        flags.append((
            "MINT_AUTHORITY_ACTIVE",
            "the mint authority is still active on-chain — the creator "
            "can mint new supply at will and dilute every holder",
        ))
    if checks.get("freeze_authority_active"):
        flags.append((
            "FREEZE_AUTHORITY_ACTIVE",
            "the freeze authority is still active on-chain — the creator "
            "can freeze holder accounts and block selling",
        ))
    share = checks.get("top10_share")
    if share is None:
        share = checks.get("cg_top10_share")
    if share is not None and share >= HOLDER_TOP10_MAX_SHARE:
        flags.append((
            "HOLDER_CONCENTRATION",
            f"the 10 largest wallets hold {share:.0%} of the supply — "
            "a handful of insiders can crash the price by exiting",
        ))
    if checks.get("is_honeypot"):
        flags.append((
            "HONEYPOT_SUSPECT",
            "CoinGecko's token info marks this token as a suspected "
            "honeypot — buying may work while selling is blocked",
        ))
    exts = checks.get("extensions") or []
    if "PermanentDelegate" in exts:
        flags.append((
            "PERMANENT_DELEGATE",
            "Token-2022 mint carries a PermanentDelegate extension — a "
            "delegate can move or burn tokens from ANY holder account",
        ))
    if "NonTransferable" in exts:
        flags.append((
            "NON_TRANSFERABLE",
            "Token-2022 mint is NonTransferable — tokens cannot be "
            "transferred between wallets, so a normal exit is impossible",
        ))
    return flags


def _authority_state(value) -> bool:
    """CoinGecko token info reports authority as an address string or
    null — and the caller only invokes this when the KEY IS PRESENT in
    the payload, so: present address = active; explicit null (or empty)
    = renounced. Absent keys never reach here and stay unknown."""
    if isinstance(value, str):
        return len(value) > 0
    if value is None:
        return False
    return bool(value)


def _cg_token_extras(client, token_address: str, checks: dict) -> None:
    """Best-effort CoinGecko token info + top holders. Mutates `checks`;
    failures land in checks['errors'], values stay None.

    The info payload is a full second source for the chain checks: it
    carries mint_authority / freeze_authority, holder distribution
    (top-10 %), holder count, GT score and a honeypot marker."""
    attrs, err = client.token_info(token_address)
    if attrs:
        gt = attrs.get("gt_score")
        try:
            checks["gt_score"] = float(gt) if gt is not None else None
        except (TypeError, ValueError):
            checks["gt_score"] = None
        if "mint_authority" in attrs:
            checks["cg_mint_authority_active"] = _authority_state(
                attrs.get("mint_authority"))
        if "freeze_authority" in attrs:
            checks["cg_freeze_authority_active"] = _authority_state(
                attrs.get("freeze_authority"))
        if attrs.get("is_honeypot") is True:
            checks["is_honeypot"] = True
        dev = attrs.get("developer_holding_percentage")
        try:
            checks["dev_holding_pct"] = float(dev) if dev is not None else None
        except (TypeError, ValueError):
            checks["dev_holding_pct"] = None
        holders = attrs.get("holders")
        if isinstance(holders, dict):
            checks["holders_count"] = holders.get("count")
            dist = holders.get("distribution_percentage") or {}
            top10 = dist.get("top_10")
            try:
                if top10 is not None:
                    checks["cg_top10_share"] = round(float(top10) / 100.0, 4)
            except (TypeError, ValueError):
                pass
    elif err:
        checks.setdefault("errors", []).append(f"token_info: {err}")
    if checks.get("top10_share") is None and checks.get("cg_top10_share") is None:
        holders, err = client.token_top_holders(token_address)
        if holders:
            pct = 0.0
            seen = 0
            for h in holders[:10]:
                ha = (h or {}).get("attributes") or {}
                p = ha.get("percentage")
                try:
                    pct += float(p)
                    seen += 1
                except (TypeError, ValueError):
                    continue
            if seen:
                # endpoint percentages are 0-100; normalize to a share
                checks["cg_top10_share"] = round(pct / 100.0, 4)
        elif err:
            checks.setdefault("errors", []).append(f"top_holders: {err}")


def _resolve_unified(checks: dict) -> None:
    """Fill the unified fields chain_flags reads, preferring the
    trustless RPC values and falling back to CoinGecko's indexed ones.
    Records which source answered for auditability."""
    source = None
    for field, cg_field in (("mint_authority_active", "cg_mint_authority_active"),
                            ("freeze_authority_active", "cg_freeze_authority_active")):
        if checks.get(field) is not None:
            source = source or "solana_rpc"
        elif checks.get(cg_field) is not None:
            checks[field] = checks[cg_field]
            source = "coingecko_token_info"
    if checks.get("top10_share") is not None:
        source = source or "solana_rpc"
    elif checks.get("cg_top10_share") is not None:
        source = source or "coingecko_token_info"
    checks["authority_source"] = source


def select_for_checks(ranked: list) -> list:
    """Pool candidates to verify this scan, per the published policy."""
    pools = [c for c in ranked if c.token_address]
    chosen: list = []
    for c in pools:  # ranked is score-sorted already
        if len(chosen) >= RPC_CHECK_LIMIT:
            break
        chosen.append(c)
    if len(chosen) < RPC_CHECK_LIMIT:
        chosen_keys = {c.key for c in chosen}
        for c in pools:
            if len(chosen) >= RPC_CHECK_LIMIT:
                break
            if c.flags and c.key not in chosen_keys:
                chosen.append(c)
    return chosen


def run_checks(client, ranked: list, mint_checks_fn=None) -> dict:
    """Verify the selected candidates in place (fills c.checks).
    Returns a small summary dict. Never raises. `mint_checks_fn` is
    injectable so demo mode can replay recorded on-chain results."""
    mint_checks_fn = mint_checks_fn or solana.get_mint_checks
    chosen = select_for_checks(ranked)
    cg_budget = CG_INFO_LIMIT
    verified = 0
    rpc_dead = False  # circuit breaker: one transport failure per scan
    for c in chosen:  # is enough — do not burn minutes on a dead RPC
        if rpc_dead:
            checks = {"errors": ["solana RPC unreachable this scan "
                                 "(circuit breaker)"]}
        else:
            checks = mint_checks_fn(c.token_address)
            if checks.get("errors") and \
                    checks.get("mint_authority_active") is None:
                rpc_dead = True
        if cg_budget > 0 and client is not None:
            _cg_token_extras(client, c.token_address, checks)
            cg_budget -= 1
        _resolve_unified(checks)
        checks["flag_codes"] = [code for code, _ in chain_flags(checks)]
        c.checks = checks
        if checks.get("authority_source"):
            verified += 1
    return {"checked": len(chosen), "verified": verified,
            "rpc_dead": rpc_dead}
