"""On-chain verification orchestration (v5).

Combines three complementary verification layers:
  1. Solana JSON-RPC (byte-level mint & Token-2022 TLV parsing + top-10 holders)
  2. CoinGecko / GeckoTerminal token info (mint/freeze authority, GT score, honeypot)
  3. Live DeFi exitability & LP probes (Jupiter v1 two-way quote + RugCheck summary)

Whichever source answered is recorded per candidate (checks["authority_source"]).
Unavailable checks stay None ("unknown") and NEVER silently read as safe.
"""

from __future__ import annotations

import concurrent.futures
import time

from . import defi_checks, solana

RPC_CHECK_LIMIT = 16
CG_INFO_LIMIT = 16
DEFI_CHECK_LIMIT = 8
HOLDER_TOP10_MAX_SHARE = 0.50
EXIT_SLIPPAGE_MAX_PCT = 25.0


def chain_flags(checks: dict) -> list[tuple[str, str]]:
    """Translate verified on-chain/exit check results into risk flags."""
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
            "CoinGecko token info marks this token as a suspected "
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
    if "TransferHook" in exts:
        flags.append((
            "TRANSFER_HOOK",
            "Token-2022 mint carries a TransferHook extension — an arbitrary "
            "custom program executes on every transfer and can block sells",
        ))
    if checks.get("exit_checked") and checks.get("exit_routable") is False:
        flags.append((
            "NO_EXIT_ROUTE",
            "Jupiter v1 returned no exit swap route back to SOL — holders "
            "may be unable to exit",
        ))
    imp = checks.get("exit_price_impact_pct")
    if imp is not None and imp >= EXIT_SLIPPAGE_MAX_PCT:
        flags.append((
            "SEVERE_EXIT_SLIPPAGE",
            f"0.1 SOL round-trip quote on Jupiter shows {imp:.1f}% exit "
            "price impact — liquidity depth is severely thin",
        ))
    for rk in checks.get("rugcheck_risks") or []:
        name = (rk.get("name") or "").lower()
        level = (rk.get("level") or "").lower()
        if level == "danger" and ("lp" in name or "unlocked" in name or "liquidity" in name):
            flags.append((
                "LP_UNLOCKED",
                f"RugCheck flagged high liquidity risk ({rk.get('name')}): "
                "unlocked LP can be pulled at any moment",
            ))
            break
    return flags


def _authority_state(value) -> bool | None:
    """Map CoinGecko/RPC authority strings ("no"/"yes"/addr/bool/None) cleanly."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        v = value.strip().lower()
        if not v or v in ("unknown", "null", "none", "n/a", "na"):
            return None
        if v in ("no", "false"):
            return False
        return True
    return bool(value)


def _is_affirmative(value) -> bool:
    if value is True:
        return True
    if isinstance(value, str):
        return value.strip().lower() in ("yes", "true", "1")
    return False


def _cg_token_extras(client, token_address: str, checks: dict) -> None:
    """Best-effort CoinGecko/GeckoTerminal token info + top holders."""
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
        if _is_affirmative(attrs.get("is_honeypot")):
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
                checks["cg_top10_share"] = round(pct / 100.0, 4)
        elif err and "requires Pro key" not in str(err):
            checks.setdefault("errors", []).append(f"top_holders: {err}")


def _resolve_unified(checks: dict) -> None:
    """Fill unified fields preferring Solana RPC over CoinGecko fallback."""
    source = None
    for field, cg_field in (("mint_authority_active", "cg_mint_authority_active"),
                            ("freeze_authority_active", "cg_freeze_authority_active")):
        if checks.get(field) is not None:
            source = source or "solana_rpc"
        elif checks.get(cg_field) is not None:
            checks[field] = checks[cg_field]
            source = source or "coingecko_token_info"
    if checks.get("top10_share") is not None:
        source = source or "solana_rpc"
    elif checks.get("cg_top10_share") is not None:
        source = source or "coingecko_token_info"
    checks["authority_source"] = source


def select_for_checks(ranked: list, limit: int | None = None) -> list:
    """Pool candidates to verify on-chain this scan."""
    cap = RPC_CHECK_LIMIT if limit is None else limit
    pools = [c for c in ranked if c.token_address]
    chosen: list = []
    for c in pools:
        if len(chosen) >= cap:
            break
        chosen.append(c)
    if len(chosen) < cap:
        chosen_keys = {c.key for c in chosen}
        for c in pools:
            if len(chosen) >= cap:
                break
            if c.flags and c.key not in chosen_keys:
                chosen.append(c)
    return chosen


TRANSPORT_FAILURE_LIMIT = 2


def run_checks(client, ranked: list, mint_checks_fn=None,
               exit_checks_fn=None, rugcheck_fn=None) -> dict:
    """Verify selected candidates in place (fills c.checks). Never raises.

    When `mint_checks_fn` is None (live run), also invokes live Jupiter
    exitability and RugCheck summary probes on the top DEFI_CHECK_LIMIT
    candidates (or 5 in public mode) concurrently via ThreadPoolExecutor,
    unless custom hooks are provided.
    """
    is_live_rpc = mint_checks_fn is None
    mint_checks_fn = mint_checks_fn or solana.get_mint_checks
    if exit_checks_fn is None and is_live_rpc:
        exit_checks_fn = defi_checks.check_jupiter_exit
    if rugcheck_fn is None and is_live_rpc:
        rugcheck_fn = defi_checks.check_rugcheck_summary

    is_public = getattr(client, "mode", None) == "public"
    chosen = select_for_checks(ranked, limit=10 if is_public else RPC_CHECK_LIMIT)
    cg_budget = 8 if is_public else CG_INFO_LIMIT
    defi_budget = 5 if is_public else DEFI_CHECK_LIMIT

    defi_targets = (
        chosen[:defi_budget]
        if (exit_checks_fn is not None or rugcheck_fn is not None)
        else []
    )
    defi_target_keys = {c.key for c in defi_targets}

    verified = 0
    rpc_verified = 0
    rpc_dead = False
    consec_transport = 0
    latest_slot = None

    defi_futures: dict[str, list] = {}
    defi_results: dict[str, dict] = {}
    rpc_futures: dict[str, concurrent.futures.Future] = {}
    executor: concurrent.futures.ThreadPoolExecutor | None = None
    rpc_executor: concurrent.futures.ThreadPoolExecutor | None = None
    if defi_targets:
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=4)
        for c in defi_targets:
            tok = c.token_address
            if not tok or tok in defi_futures:
                continue
            futs = []
            if exit_checks_fn is not None:
                futs.append(executor.submit(exit_checks_fn, tok))
            if rugcheck_fn is not None:
                futs.append(executor.submit(rugcheck_fn, tok))
            defi_futures[tok] = futs

    cg_consec_err = 0
    cg_deadline = time.monotonic() + 18.0 if is_public else None

    def _run_cg(c, checks: dict) -> None:
        nonlocal cg_budget, cg_consec_err
        if cg_budget <= 0 or client is None:
            return
        if is_public and getattr(client, "_saw_rate_limit", False):
            cg_budget = 0
            return
        if cg_deadline is not None and cg_budget <= 4 and time.monotonic() > cg_deadline:
            cg_budget = 0
            return
        if is_public and cg_budget <= 4 \
                and checks.get("mint_authority_active") is not None \
                and checks.get("top10_share") is not None:
            return
        before_errs = len(checks.get("errors") or [])
        _cg_token_extras(client, c.token_address, checks)
        cg_budget -= 1
        errs = checks.get("errors") or []
        if is_public and getattr(client, "_saw_rate_limit", False):
            cg_budget = 0
            return
        if is_public and len(errs) > before_errs:
            new_errs = errs[before_errs:]
            if any("429" in str(e) or "Too Many Requests" in str(e) for e in new_errs):
                cg_budget = 0
                return
            cg_consec_err += 1
            if cg_consec_err >= 2:
                cg_budget = 0
        else:
            cg_consec_err = 0

    try:
        raw_checks_list: list[tuple[object, dict]] = []
        if is_live_rpc and len(chosen) > 1:
            # Probe chosen[0] (and chosen[1] only if chosen[0] failed) sequentially
            # so a dead Solana RPC trips TRANSPORT_FAILURE_LIMIT deterministically.
            probe_count = 1
            first_checks = mint_checks_fn(chosen[0].token_address)
            if first_checks.get("slot") is not None:
                latest_slot = first_checks["slot"]
            if first_checks.get("transport_error"):
                consec_transport += 1
                second_checks = mint_checks_fn(chosen[1].token_address)
                probe_count = 2
                if second_checks.get("slot") is not None:
                    latest_slot = second_checks["slot"]
                if second_checks.get("transport_error"):
                    consec_transport += 1
                    if consec_transport >= TRANSPORT_FAILURE_LIMIT:
                        rpc_dead = True
                else:
                    consec_transport = 0
                raw_checks_list.append((chosen[0], first_checks))
                raw_checks_list.append((chosen[1], second_checks))
            else:
                raw_checks_list.append((chosen[0], first_checks))

            if not rpc_dead and probe_count < len(chosen):
                rpc_executor = concurrent.futures.ThreadPoolExecutor(max_workers=9)
                for c in chosen[probe_count:]:
                    tok = c.token_address
                    if tok and tok not in rpc_futures:
                        rpc_futures[tok] = rpc_executor.submit(mint_checks_fn, tok)

            # Run top-4 CoinGecko token_info calls concurrently with the RPC pool.
            for c, checks in raw_checks_list:
                _run_cg(c, checks)
            top_cg_deferred: list[tuple[object, dict]] = []
            for idx, c in enumerate(chosen[probe_count:], start=probe_count):
                if rpc_dead:
                    checks = {"errors": ["solana RPC unreachable this scan (circuit breaker)"]}
                else:
                    checks = {}
                if idx < 4 and cg_budget > 0 and client is not None:
                    _run_cg(c, checks)
                top_cg_deferred.append((c, checks))

            for c, checks in top_cg_deferred:
                if not rpc_dead and c.token_address in rpc_futures:
                    try:
                        rpc_res = rpc_futures[c.token_address].result()
                    except Exception as e:
                        rpc_res = {"errors": [f"solana RPC failed: {e}"], "transport_error": True}
                    if rpc_res.get("slot") is not None and latest_slot is None:
                        latest_slot = rpc_res["slot"]
                    elif rpc_res.get("slot") is not None:
                        latest_slot = rpc_res["slot"]
                    if rpc_res.get("transport_error"):
                        consec_transport += 1
                        if consec_transport >= TRANSPORT_FAILURE_LIMIT:
                            rpc_dead = True
                    else:
                        consec_transport = 0
                    merged_errs = list(rpc_res.get("errors") or []) + list(checks.get("errors") or [])
                    checks.update({k: v for k, v in rpc_res.items() if k != "errors"})
                    if merged_errs:
                        checks["errors"] = merged_errs
                raw_checks_list.append((c, checks))

            for idx, (c, checks) in enumerate(raw_checks_list):
                if idx >= 4:
                    _run_cg(c, checks)
        else:
            for c in chosen:
                if rpc_dead:
                    checks = {"errors": ["solana RPC unreachable this scan (circuit breaker)"]}
                else:
                    checks = mint_checks_fn(c.token_address)
                    if checks.get("slot") is not None:
                        latest_slot = checks["slot"]
                    if checks.get("transport_error"):
                        consec_transport += 1
                        if consec_transport >= TRANSPORT_FAILURE_LIMIT:
                            rpc_dead = True
                    else:
                        consec_transport = 0
                _run_cg(c, checks)
                raw_checks_list.append((c, checks))

        for tok, futs in defi_futures.items():
            merged: dict = {}
            for fut in futs:
                try:
                    res = fut.result()
                    if isinstance(res, dict):
                        merged.update(res)
                except Exception as e:
                    merged.setdefault("errors", []).append(f"defi probe failed: {e}")
            defi_results[tok] = merged

        for c, checks in raw_checks_list:
            if c.key in defi_target_keys and c.token_address in defi_results:
                for k, v in defi_results[c.token_address].items():
                    if k == "errors":
                        if v:
                            checks.setdefault("errors", []).extend(v)
                    else:
                        checks[k] = v
            _resolve_unified(checks)
            checks["flag_codes"] = [code for code, _ in chain_flags(checks)]
            c.checks = checks
            if checks.get("authority_source"):
                verified += 1
                if checks.get("authority_source") == "solana_rpc":
                    rpc_verified += 1
    finally:
        if rpc_executor is not None:
            rpc_executor.shutdown(wait=True)
        if executor is not None:
            executor.shutdown(wait=True)

    return {
        "checked": len(chosen),
        "verified": verified,
        "rpc_verified": rpc_verified,
        "rpc_dead": rpc_dead,
        "slot": latest_slot,
    }
