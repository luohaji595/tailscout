"""TailScout v5 comprehensive test suite (offline, real HTTP sockets, real specs).

Covers all v5 modules and specs:
1. model.py        - Ondo ETF/bridged/mcap<=0 blocking, pool blocking, dedupe, parse_ts
2. client.py       - public GeckoTerminal rewriting, multi-page, NaN/Inf, sol_price/ohlcv
3. solana.py       - owner/init/tag mint validation, local JSON-RPC server + retries/errors
4. blinks.py       - base58 roundtrip, legacy Memo v2 tx wire-byte verification, risk gate
5. defi_checks.py  - Jupiter round-trip exitability, RugCheck LP risks, checks flags
6. agent.py        - 7-tool trace, sanitize_untrusted, LLM providers, cg_top10 fallback,
                     dynamic authority_source, shortlist, agent-notes freshness, tool loop
7. core reporting  - archive is_demo + defi checks, reportcard naive ts & sol parity,
                     replay naive ts & public mode, state escaping, brief escaping/links,
                     dashboard missing ts, agent trace & attribution links
8. servers & CLI   - mcp_server JSON-RPC, server.py HTTP + Blinks CORS/POST, main.py guards
"""

from __future__ import annotations

import base64
import contextlib
import http.server
import importlib
import io
import json
import os
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import main as main_mod  # noqa: E402
from test_scoring import pool_fixture, scored  # noqa: E402
from tailscout import agent, archive, blinks, brief, checks  # noqa: E402
from tailscout import client as client_mod  # noqa: E402
from tailscout import dashboard, defi_checks, model, readme_sync, replay, reportcard  # noqa: E402
from tailscout import scoring, solana, state  # noqa: E402


# ---------------------------------------------------------------- helpers --

def _start_server(handler_cls):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, srv.server_address[1]


def _make_mint_bytes(mint_active=True, freeze_active=False, supply=1_000_000,
                     decimals=6, is_initialized=1, mint_tag=None, freeze_tag=None,
                     token2022=False, extensions=()):
    m_tag = (1 if mint_active else 0) if mint_tag is None else mint_tag
    f_tag = (1 if freeze_active else 0) if freeze_tag is None else freeze_tag
    size = 166 if token2022 else 82
    data = bytearray(size)
    struct.pack_into("<I", data, 0, m_tag)
    struct.pack_into("<Q", data, 36, supply)
    data[44] = decimals
    data[45] = is_initialized
    struct.pack_into("<I", data, 46, f_tag)
    if token2022:
        data[165] = 1
        for ext_type, payload in extensions:
            data += struct.pack("<HH", ext_type, len(payload)) + payload
    return bytes(data)


def _read_compact_u16(buf: bytes, idx: int) -> tuple[int, int]:
    val = 0
    shift = 0
    while True:
        b = buf[idx]
        idx += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, idx
        shift += 7


# ---------------------------------------------------------- 1. model.py ----

class TestModelV5(unittest.TestCase):
    def _mkt(self, cid, sym, name, price=10.0, mcap=25_000_000, rank=300):
        return {
            "id": cid, "symbol": sym, "name": name,
            "current_price": price, "price_change_percentage_24h": 4.2,
            "total_volume": 1_200_000, "market_cap": mcap,
            "market_cap_rank": rank,
        }

    def test_ondo_etfs_and_bridged_wrappers_blocked(self):
        blocked = [
            self._mkt("ishares-china-large-cap-etf-ondo-tokenized", "fxion",
                      "iShares China Large-Cap ETF (Ondo Tokenized)", price=32.0),
            self._mkt("invesco-qqq-etf-ondo-tokenized-etf", "qqqon",
                      "Invesco QQQ ETF (Ondo Tokenized ETF)", price=515.0),
            self._mkt("wormhole-bridged-hype", "hype",
                      "Wormhole Bridged HYPE", price=25.0),
            self._mkt("omnibridge-bridged-zcash", "zec",
                      "OmniBridge Bridged Zcash", price=45.0),
            self._mkt("random-bridged-asset", "xyz",
                      "Portal Bridged Token", price=2.0),
        ]
        for item in blocked:
            self.assertIsNone(model.market_to_candidate(item), item["id"])

    def test_mcap_zero_and_negative_rejected(self):
        self.assertIsNone(model.market_to_candidate(
            self._mkt("zero-cap", "zcap", "Zero Cap", mcap=0)))
        self.assertIsNone(model.market_to_candidate(
            self._mkt("neg-cap", "ncap", "Neg Cap", mcap=-100)))

    def test_pool_level_blocking_and_market_dedupe(self):
        usdc_pool = pool_fixture(name="USDC / SOL", price="1.0")
        lst_pool = pool_fixture(name="JITOSOL / SOL", price="190.0")
        stock_pool = pool_fixture(name="TSLAX / USDC", price="250.0")
        rwa_quote_pool = pool_fixture(name="SI / NVDAx", price="1.0")
        real_pool = pool_fixture(name="BONKX / SOL", price="1.0")
        real_pool["attributes"]["address"] = "RealPool1111"
        punch_pool = pool_fixture(name="PUNCH / SOL", price="1.0")
        punch_pool["attributes"]["address"] = "PunchPool111"
        punch_pool["relationships"]["base_token"]["data"]["id"] = "solana_PunchMint111"
        test_usdc_pool = pool_fixture(name="TEST / USDC", price="1.0")
        test_usdc_pool["attributes"]["address"] = "TestUsdcPool111"
        test_usdc_pool["relationships"]["base_token"]["data"]["id"] = "solana_TestMint111"

        self.assertTrue(model._is_pool_blocked(model.Candidate(name="SI / NVDAx", source="trending_pool")))
        self.assertFalse(model._is_pool_blocked(model.Candidate(name="PUNCH / SOL", source="trending_pool")))
        self.assertFalse(model._is_pool_blocked(model.Candidate(name="TEST / USDC", source="trending_pool")))

        same_asset_mkt = self._mkt("bonkx", "bonkx", "BonkX", price=1.05)
        diff_price_mkt = self._mkt("bonkx-other", "bonkx", "BonkX2", price=2.50)

        out = model.normalize(
            {"data": [usdc_pool, lst_pool, stock_pool, rwa_quote_pool,
                      real_pool, punch_pool, test_usdc_pool]},
            {"data": []},
            [same_asset_mkt, diff_price_mkt],
        )
        keys = [c.key for c in out]
        self.assertIn("RealPool1111", keys)
        self.assertIn("PunchPool111", keys)
        self.assertIn("TestUsdcPool111", keys)
        self.assertNotIn("bonkx", keys)         # within 15% of pool -> deduped
        self.assertIn("bonkx-other", keys)      # >15% diff -> distinct asset kept
        self.assertEqual(len(out), 4)

    def test_parse_ts_naive_z_and_invalid(self):
        dt_naive = model.parse_ts("2026-12-09T10:00:00")
        dt_z = model.parse_ts("  2026-12-09T10:00:00Z ")
        self.assertEqual(dt_naive.tzinfo, timezone.utc)
        self.assertEqual(dt_z.tzinfo, timezone.utc)
        self.assertEqual(dt_naive, dt_z)
        self.assertIsNone(model.parse_ts("not-a-timestamp"))
        self.assertIsNone(model.parse_ts(None))
        self.assertIsNone(model.parse_ts(12345))  # type: ignore[arg-type]


# ---------------------------------------------------------- 2. client.py ---

class TestClientV5(unittest.TestCase):
    def setUp(self):
        self._orig_gap = client_mod.REQUEST_GAP_SECONDS
        client_mod.REQUEST_GAP_SECONDS = 0.0

    def tearDown(self):
        client_mod.REQUEST_GAP_SECONDS = self._orig_gap

    def test_public_client_routing_and_endpoints_over_http(self):
        seen_requests = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen_requests.append((self.path, dict(self.headers)))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                if self.path.startswith("/simple/networks/solana/token_price/"):
                    body = {"data": {"attributes": {
                        "token_prices": {client_mod.WSOL_MINT: "142.35"}}}}
                elif self.path.startswith("/networks/solana/trending_pools"):
                    q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    pg = q.get("page", ["1"])[0]
                    body = {"data": [{"id": f"p{pg}", "attributes": {"name": f"T{pg}/SOL"}}]}
                elif self.path.startswith("/networks/solana/tokens/Tok1/pools"):
                    body = {"data": [{"id": "pool1"}]}
                elif self.path.startswith("/networks/solana/pools/Pool1/ohlcv/hour"):
                    body = {"data": {"attributes": {"ohlcv_list": [[1700000000, 1, 2, 0.5, 1.5, 100]]}}}
                elif self.path.startswith("/networks/solana/pools/multi/"):
                    body = {"data": [
                        {"attributes": {"address": "Good", "base_token_price_usd": "1.23"}},
                        {"attributes": {"address": "NaNPool", "base_token_price_usd": "nan"}},
                        {"attributes": {"address": "InfPool", "base_token_price_usd": "inf"}},
                    ]}
                else:
                    body = {}
                self.wfile.write(json.dumps(body).encode())

            def log_message(self, *a):
                pass

        srv, port = _start_server(Handler)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

        cl = client_mod.CoinGeckoClient(public=True)
        self.assertEqual(cl.mode, "public")
        cl.base_url = f"http://127.0.0.1:{port}"

        self.assertEqual(cl._api_path("/onchain/networks/solana/trending_pools"),
                         "/networks/solana/trending_pools")
        self.assertEqual(cl.solana_markets(), ([], None))
        mega, mega_err = cl.megafilter_pools()
        self.assertEqual(mega, {"data": []})
        self.assertIn("skipped", mega_err)
        self.assertEqual(cl.token_top_holders("Tok1")[0], None)

        sol, err = cl.sol_price()
        self.assertIsNone(err)
        self.assertAlmostEqual(sol["usd"], 142.35)

        pools, err = cl.token_pools("Tok1")
        self.assertIsNone(err)
        self.assertEqual(len(pools["data"]), 1)

        ohlcv, err = cl.pool_ohlcv("Pool1", limit=10)
        self.assertIsNone(err)
        self.assertEqual(len(ohlcv), 1)

        multi, err = cl.trending_pools_multi(pages=(1, 2))
        self.assertIsNone(err)
        self.assertEqual(len(multi["data"]), 2)

        prices, err = cl.pools_multi(["Good", "NaNPool", "InfPool"])
        self.assertIsNone(err)
        self.assertEqual(prices, {"Good": 1.23})
        self.assertNotIn("NaNPool", prices)
        self.assertNotIn("InfPool", prices)

        # No Pro/Demo auth header sent in public mode
        for _path, hdrs in seen_requests:
            lower_keys = {k.lower() for k in hdrs}
            self.assertNotIn("x-cg-pro-api-key", lower_keys)
            self.assertNotIn("x-cg-demo-api-key", lower_keys)

    def test_simple_prices_rejects_nan_and_inf(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({
                    "ok": {"usd": 2.5},
                    "bad_nan": {"usd": "nan"},
                    "bad_inf": {"usd": float("inf")},
                }).encode())

            def log_message(self, *a):
                pass

        srv, port = _start_server(Handler)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        cl = client_mod.CoinGeckoClient(api_key="test-pro")
        cl.base_url = f"http://127.0.0.1:{port}"
        out, err = cl.simple_prices(["ok", "bad_nan", "bad_inf"])
        self.assertIsNone(err)
        self.assertEqual(out, {"ok": 2.5})

    def test_public_simple_prices_returns_error_and_reportcard_skips(self):
        pub = client_mod.CoinGeckoClient(public=True)
        prices, err = pub.simple_prices(["x"])
        self.assertEqual(prices, {})
        self.assertTrue(err)

        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            now = datetime.now(timezone.utc)
            old_ts = (now - timedelta(hours=30)).isoformat()
            snap = {
                "ts": old_ts, "scan_id": "s1", "key": "portal-2",
                "name": "Portal (PORTAL)", "source": "market",
                "coin_id": "portal-2", "price_usd": 0.02,
                "sol_price_usd": 100.0, "score": 58, "flags": [],
            }
            (rt / "snapshots-20261209.jsonl").write_text(json.dumps(snap) + "\n", encoding="utf-8")
            with mock.patch.object(pub, "sol_price", return_value=({"usd": 105.0}, None)):
                counts = reportcard.run_due_evaluations(pub, rt, now=now)
            self.assertEqual(counts["vanished"], 0)
            self.assertEqual(counts["skipped"], 1)


# ---------------------------------------------------------- 3. solana.py ---

class TestSolanaV5(unittest.TestCase):
    def setUp(self):
        self._orig_gap = solana._RPC_GAP
        solana._RPC_GAP = 0.0

    def tearDown(self):
        solana._RPC_GAP = self._orig_gap

    def test_parse_mint_rejects_wrong_owner_uninit_and_bad_tags(self):
        # Wrong owner with all-zero bytes must NOT say valid or renounced
        bad_owner = solana.parse_mint_account(
            _make_mint_bytes(mint_active=False, freeze_active=False),
            "11111111111111111111111111111111",
        )
        self.assertFalse(bad_owner["valid_mint"])
        self.assertIsNone(bad_owner["mint_authority_active"])
        self.assertIsNone(bad_owner["freeze_authority_active"])

        # Uninitialized byte 45 == 0
        uninit = solana.parse_mint_account(
            _make_mint_bytes(is_initialized=0), solana.TOKEN_PROGRAM)
        self.assertFalse(uninit["valid_mint"])
        self.assertIsNone(uninit["mint_authority_active"])

        # Invalid COption tag (99)
        bad_tag = solana.parse_mint_account(
            _make_mint_bytes(mint_tag=99), solana.TOKEN_PROGRAM)
        self.assertFalse(bad_tag["valid_mint"])
        self.assertIsNone(bad_tag["mint_authority_active"])

    def test_local_rpc_slot_blockhash_429_retry_and_incomplete_read(self):
        state_box = {"mode": "ok", "429_hits": 0}
        b64_mint = base64.b64encode(_make_mint_bytes(
            mint_active=False, freeze_active=True, supply=2000,
            token2022=True, extensions=[(14, b"\x01" * 32)]
        )).decode("ascii")

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
                method = req.get("method")
                if state_box["mode"] == "429_once" and state_box["429_hits"] == 0:
                    state_box["429_hits"] += 1
                    self.send_response(429)
                    self.end_headers()
                    return
                if state_box["mode"] == "incomplete":
                    self.send_response(200)
                    self.send_header("Content-Length", "100")
                    self.end_headers()
                    self.wfile.write(b'{"jsonrpc":"2.0"')
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                if method == "getSlot":
                    res = 314159265
                elif method == "getLatestBlockhash":
                    res = {"value": {"blockhash": blinks.b58encode(b"\x22" * 32)}}
                elif method == "getAccountInfo":
                    res = {"context": {"slot": 314159265},
                           "value": {"owner": solana.TOKEN2022_PROGRAM,
                                     "data": [b64_mint, "base64"]}}
                elif method == "getTokenLargestAccounts":
                    res = {"value": [{"amount": "1200"}]}
                else:
                    res = None
                self.wfile.write(json.dumps({"jsonrpc": "2.0", "id": 1, "result": res}).encode())

            def log_message(self, *a):
                pass

        srv, port = _start_server(Handler)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        with mock.patch.dict(os.environ, {"SOLANA_RPC_URL": f"http://127.0.0.1:{port}"}), \
             mock.patch.object(solana.time, "sleep"):
            self.assertEqual(solana.get_slot(), 314159265)
            self.assertEqual(solana.get_latest_blockhash(), blinks.b58encode(b"\x22" * 32))

            state_box["mode"] = "429_once"
            chk = solana.get_mint_checks("MintT22")
            self.assertEqual(state_box["429_hits"], 1)
            self.assertTrue(chk["valid_mint"])
            self.assertEqual(chk["slot"], 314159265)
            self.assertFalse(chk["mint_authority_active"])
            self.assertTrue(chk["freeze_authority_active"])
            self.assertEqual(chk["extensions"], ["TransferHook"])
            self.assertEqual(chk["top10_share"], 0.6)

            state_box["mode"] = "incomplete"
            inc = solana.get_mint_checks("MintT22")
            self.assertTrue(inc.get("transport_error"))
            self.assertTrue(inc.get("errors"))

            # ssl.SSLError also maps cleanly to transport_error
            with mock.patch.object(solana.urllib.request, "urlopen",
                                   side_effect=ssl.SSLError("tls handshake failed")):
                ssl_res = solana.get_mint_checks("MintT22")
            self.assertTrue(ssl_res.get("transport_error"))


# ---------------------------------------------------------- 4. blinks.py ---

class TestBlinksV5(unittest.TestCase):
    def test_base58_roundtrip_and_invalid_chars(self):
        raw = b"\x00\x00hello-solana-v5\xff\x01"
        enc = blinks.b58encode(raw)
        self.assertTrue(enc.startswith("11"))
        self.assertEqual(blinks.b58decode(enc), raw)
        with self.assertRaises(ValueError):
            blinks.b58decode("0OIl")  # disallowed Base58 chars

    def test_unsigned_memo_tx_wire_layout(self):
        payer = blinks.b58encode(b"\x01" * 32)
        bh = blinks.b58encode(b"\xaa" * 32)
        memo = blinks.build_memo_text("Mint111", 57, ["THIN_LIQUIDITY"], slot=999)
        tx_b64 = blinks.build_unsigned_memo_tx(payer, memo, bh)
        raw = base64.b64decode(tx_b64)

        sig_count, pos = _read_compact_u16(raw, 0)
        self.assertEqual(sig_count, 1)
        self.assertEqual(raw[pos:pos + 64], b"\x00" * 64)
        pos += 64

        # Message header: 1 signer, 0 readonly signed, 1 readonly unsigned (Memo program)
        self.assertEqual(tuple(raw[pos:pos + 3]), (1, 0, 1))
        pos += 3

        key_count, pos = _read_compact_u16(raw, pos)
        self.assertEqual(key_count, 2)
        self.assertEqual(raw[pos:pos + 32], b"\x01" * 32)
        pos += 32
        self.assertEqual(raw[pos:pos + 32], blinks.b58decode(blinks.MEMO_PROGRAM_ID))
        pos += 32

        self.assertEqual(raw[pos:pos + 32], b"\xaa" * 32)
        pos += 32

        ix_count, pos = _read_compact_u16(raw, pos)
        self.assertEqual(ix_count, 1)
        self.assertEqual(raw[pos], 1)  # program_id_index = 1 (Memo v2)
        pos += 1
        acc_len, pos = _read_compact_u16(raw, pos)
        self.assertEqual(acc_len, 1)
        self.assertEqual(raw[pos], 0)  # signer index 0
        pos += 1
        data_len, pos = _read_compact_u16(raw, pos)
        self.assertEqual(raw[pos:pos + data_len], memo.encode("utf-8"))
        self.assertEqual(pos + data_len, len(raw))

    def test_build_action_get_risk_gating(self):
        clean = blinks.build_action_get("MintClean", "CLEAN / SOL", 57, [], slot=123)
        self.assertTrue(clean["risk_gate"]["safe_to_swap_default"])
        self.assertIn("Anchor Clean Audit", clean["links"]["actions"][0]["label"])

        risky = blinks.build_action_get("MintBad", "BAD / SOL", 49, ["NO_EXIT_ROUTE", "LP_UNLOCKED"])
        self.assertFalse(risky["risk_gate"]["safe_to_swap_default"])
        self.assertIn("Anchor Risk Receipt (2 flags)", risky["links"]["actions"][0]["label"])


# ------------------------------------------- 5. defi_checks.py & checks.py -

class TestDefiAndChainChecksV5(unittest.TestCase):
    def test_jupiter_and_rugcheck_over_local_http_and_flags(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                q = urllib.parse.parse_qs(u.query)
                if u.path == "/quote":
                    out_mint = q.get("outputMint", [""])[0]
                    in_mint = q.get("inputMint", [""])[0]
                    if out_mint == "NoRouteMint":
                        self.send_response(404)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    if out_mint == "HighImpactMint" and in_mint == defi_checks.WSOL_MINT:
                        body = {"outAmount": "1000000"}
                    elif in_mint == "HighImpactMint":
                        body = {"outAmount": "60000000", "priceImpactPct": "0.35"}  # 35%
                    elif in_mint == defi_checks.WSOL_MINT:
                        body = {"outAmount": "500000"}
                    else:
                        body = {"outAmount": "95000000", "priceImpactPct": "0.015"}  # 1.5%
                    self.wfile.write(json.dumps(body).encode())
                    return
                if u.path.startswith("/rugcheck/"):
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({
                        "score_normalised": 18,
                        "lpLockedPct": 0.0,
                        "risks": [{"name": "LP Unlocked", "level": "danger",
                                   "description": "100% LP unlocked"}],
                    }).encode())
                    return
                self.send_response(404)
                self.end_headers()

            def log_message(self, *a):
                pass

        srv, port = _start_server(Handler)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

        with mock.patch.object(defi_checks, "JUPITER_QUOTE_URL", f"http://127.0.0.1:{port}/quote"), \
             mock.patch.object(defi_checks, "RUGCHECK_SUMMARY_URL", f"http://127.0.0.1:{port}/rugcheck/{{mint}}"):
            ok = defi_checks.check_jupiter_exit("GoodMint")
            self.assertTrue(ok["exit_checked"])
            self.assertTrue(ok["exit_routable"])
            self.assertEqual(ok["exit_price_impact_pct"], 1.5)
            self.assertEqual(ok["roundtrip_retention_pct"], 95.0)

            no_route = defi_checks.check_jupiter_exit("NoRouteMint")
            self.assertTrue(no_route["exit_checked"])
            self.assertFalse(no_route["exit_routable"])

            hi = defi_checks.check_jupiter_exit("HighImpactMint")
            self.assertEqual(hi["exit_price_impact_pct"], 35.0)

            rc = defi_checks.check_rugcheck_summary("HighImpactMint")
            self.assertEqual(rc["lp_locked_pct"], 0.0)
            self.assertEqual(rc["rugcheck_score"], 18.0)

            merged = {
                **no_route, **rc,
                "extensions": ["TransferHook"],
                "is_honeypot": True,
            }
            codes = [c for c, _ in checks.chain_flags(merged)]
            self.assertIn("NO_EXIT_ROUTE", codes)
            self.assertIn("LP_UNLOCKED", codes)
            self.assertIn("TRANSFER_HOOK", codes)
            self.assertIn("HONEYPOT_SUSPECT", codes)
            hi_codes = [c for c, _ in checks.chain_flags(hi)]
            self.assertIn("SEVERE_EXIT_SLIPPAGE", hi_codes)

    def test_cg_is_honeypot_string_yes(self):
        class StubCG:
            def __init__(self, hp_val):
                self.hp_val = hp_val

            def token_info(self, a):
                return {"mint_authority": "no", "freeze_authority": "no",
                        "is_honeypot": self.hp_val}, None

            def token_top_holders(self, a):
                return None, "unused"

        for affirmative in ("yes", "true", "1", True):
            d = {"errors": []}
            checks._cg_token_extras(StubCG(affirmative), "TokHP", d)
            checks._resolve_unified(d)
            self.assertTrue(d.get("is_honeypot"), f"expected honeypot for {affirmative!r}")
            self.assertFalse(d.get("mint_authority_active"))
            self.assertIn("HONEYPOT_SUSPECT", [c for c, _ in checks.chain_flags(d)])

    def test_cg_is_honeypot_unknown_and_none_not_flagged(self):
        class StubCG:
            def __init__(self, hp_val):
                self.hp_val = hp_val

            def token_info(self, a):
                return {"mint_authority": "no", "freeze_authority": "no",
                        "is_honeypot": self.hp_val}, None

            def token_top_holders(self, a):
                return None, "unused"

        for neutral in ("unknown", "Unknown", "none", "null", "n/a", "na", "no", "false", "", None):
            self.assertNotEqual(
                checks._authority_state(neutral), True,
                f"_authority_state({neutral!r}) must not be True",
            )
            d = {"errors": []}
            checks._cg_token_extras(StubCG(neutral), "TokClean", d)
            checks._resolve_unified(d)
            self.assertFalse(d.get("is_honeypot"), f"false positive honeypot on {neutral!r}")
            self.assertNotIn("HONEYPOT_SUSPECT", [c for c, _ in checks.chain_flags(d)],
                             f"HONEYPOT_SUSPECT fired on {neutral!r}")


# ---------------------------------------------------------- 6. agent.py ----

class TestAgentV5(unittest.TestCase):
    def test_sanitize_untrusted_and_llm_config_detection(self):
        dirty = "EVIL\n<script>alert(1)</script> `inject`\x07"
        clean = agent.sanitize_untrusted(dirty, max_len=30)
        self.assertNotIn("\n", clean)
        self.assertNotIn("<", clean)
        self.assertNotIn(">", clean)
        self.assertNotIn("`", clean)
        self.assertLessEqual(len(clean), 30)

        with mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch.object(agent, "load_dotenv"):
            self.assertIsNone(agent.llm_config())
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "gem-123"}, clear=True), \
             mock.patch.object(agent, "load_dotenv"):
            cfg = agent.llm_config()
            self.assertIn("generativelanguage.googleapis.com", cfg["base_url"])
            self.assertEqual(cfg["api_key"], "gem-123")
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-123"}, clear=True), \
             mock.patch.object(agent, "load_dotenv"):
            cfg = agent.llm_config()
            self.assertEqual(cfg["base_url"], "https://api.openai.com/v1")

    def test_all_7_tools_trace_and_deterministic_notes_accuracy(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            # Seed 1 matured evaluation for reportcard memory tool
            (rt / "evaluations.jsonl").write_text(json.dumps({
                "key": "OldPool", "snapshot_ts": "2026-12-08T00:00:00+00:00",
                "horizon_h": 24, "score": 60, "flagged": False, "flags": [],
                "status": "ok", "return_pct": 12.0, "sol_return_pct": 2.0,
            }) + "\n", encoding="utf-8")

            c_cg = scored(pool_fixture(name="CG / SOL"))
            c_cg.token_address = "TokCG"
            c_cg.checks = {
                "authority_source": "coingecko_token_info",
                "mint_authority_active": False,
                "freeze_authority_active": False,
                "top10_share": None,
                "cg_top10_share": 0.42,
                "gt_score": 88.0,
                "exit_checked": True,
                "exit_routable": True,
                "exit_price_impact_pct": 1.25,
                "roundtrip_retention_pct": 98.5,
            }

            class StubCG:
                def pool_ohlcv(self, addr, limit=24):
                    return [[1700000000, 1.0, 1.2, 0.9, 1.1, 5000]], None

            ctx = agent.ToolContext([c_cg], client=StubCG(), rt=rt)
            for tname, targs in (
                ("get_pool_metrics", {"key": c_cg.key}),
                ("get_pool_ohlcv", {"pool_address": c_cg.address}),
                ("get_token_info", {"token_address": "TokCG"}),
                ("get_holders", {"token_address": "TokCG"}),
                ("get_solana_checks", {"token_address": "TokCG"}),
                ("check_exit_liquidity", {"token_address": "TokCG"}),
                ("get_track_record_memory", {}),
            ):
                res = agent.call_tool(ctx, tname, targs)
                self.assertIn("call_id", res, tname)
            self.assertEqual(len(ctx.trace), 7)

            notes = agent.deterministic_notes([c_cg], ctx=ctx)
            txt = notes[0]["text"]
            cites = " ".join(notes[0]["citations"])
            self.assertIn("42%", txt)                  # uses cg_top10_share fallback
            self.assertNotIn("share None", txt)
            self.assertIn("CoinGecko / GeckoTerminal", cites)
            self.assertNotIn("Solana RPC getAccountInfo", cites)
            self.assertIn("1 matured eval", cites)

    def test_duplicate_token_address_prefers_checked_pool_no_live_rpc(self):
        fx1 = pool_fixture(name="CHECKED / SOL")
        fx1["attributes"]["address"] = "PoolDupA"
        fx1["relationships"]["base_token"]["data"]["id"] = "solana_DupMint111"
        c_checked = scored(fx1)
        c_checked.score = 55
        c_checked.flags = [("CRASH", "test flag")]
        c_checked.checks = {
            "authority_source": "coingecko_token_info",
            "mint_authority_active": False,
            "freeze_authority_active": False,
            "cg_top10_share": 0.25,
        }
        fx2 = pool_fixture(name="UNCHECKED / SOL")
        fx2["attributes"]["address"] = "PoolDupB"
        fx2["relationships"]["base_token"]["data"]["id"] = "solana_DupMint111"
        c_unchecked = scored(fx2)
        c_unchecked.score = 10
        c_unchecked.checks = {}

        with mock.patch.object(
            solana, "get_mint_checks",
            return_value={"errors": ["should not reach live RPC"]},
        ) as mock_rpc, mock.patch.object(
            defi_checks, "check_jupiter_exit",
            return_value={"exit_checked": True},
        ) as mock_jup:
            ctx = agent.ToolContext([c_checked, c_unchecked])
            notes = agent.deterministic_notes([c_checked, c_unchecked], ctx=ctx)
            self.assertTrue(notes)
            mock_rpc.assert_not_called()
            self.assertTrue(all(t["ok"] for t in ctx.trace), ctx.trace)

            demo_mod = importlib.import_module("tailscout.demo")
            dc = demo_mod.DemoClient({"mint_checks": {"RecMint": {"valid_mint": True}}})
            ctx_demo = agent.ToolContext([], client=dc)
            self.assertTrue(ctx_demo.mint_checks("RecMint").get("valid_mint"))
            self.assertIn("errors", ctx_demo.mint_checks("UnrecordedMint"))
            agent.call_tool(ctx_demo, "check_exit_liquidity", {"token_address": "UnrecordedMint"})
            mock_rpc.assert_not_called()
            mock_jup.assert_not_called()

    def test_select_shortlist_and_agent_notes_freshness(self):
        mkt = model.Candidate(name="MKT", source="market", coin_id="mkt", score=58)
        unv_pool = model.Candidate(name="UNV / SOL", source="trending_pool", address="P1", score=57)
        ver_pool = model.Candidate(name="VER / SOL", source="trending_pool", address="P2",
                                   token_address="T2", score=50,
                                   checks={"authority_source": "solana_rpc"})
        picked = agent.select_shortlist([mkt, unv_pool, ver_pool], limit=2)
        self.assertEqual([c.name for c in picked], ["VER / SOL", "UNV / SOL"])

        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            old_ts = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
            agent.write_notes(rt, {"mode": agent.MODE_LLM, "generated_at": old_ts,
                                    "notes": [{"name": "X", "text": "stale"}]})
            now_iso = datetime.now(timezone.utc).isoformat()
            self.assertIsNone(agent.load_notes(rt, latest_scan_ts=now_iso))
            fresh_ts = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
            agent.write_notes(rt, {"mode": agent.MODE_LLM, "generated_at": fresh_ts,
                                    "scan_id": "scan-old",
                                    "notes": [{"name": "X", "text": "fresh"}]})
            self.assertIsNotNone(agent.load_notes(rt, latest_scan_ts=now_iso, latest_scan_id="scan-old"))
            self.assertIsNone(agent.load_notes(rt, latest_scan_ts=now_iso, latest_scan_id="scan-new"))

            future_ts = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
            agent.write_notes(rt, {"mode": agent.MODE_LLM, "generated_at": future_ts,
                                    "scan_id": "scan-new",
                                    "notes": [{"name": "X", "text": "future"}]})
            self.assertIsNone(agent.load_notes(rt, latest_scan_ts=now_iso, latest_scan_id="scan-new"))

    def test_multi_round_llm_tool_loop(self):
        c = scored(pool_fixture(name="ALPHA / SOL"))
        c.token_address = "TokAlpha"
        ctx = agent.ToolContext([c])
        rounds = {"n": 0}

        def fake_chat(cfg, messages, tools):
            rounds["n"] += 1
            if rounds["n"] == 1:
                return {"choices": [{"message": {
                    "role": "assistant", "content": None,
                    "tool_calls": [
                        {"id": "1", "function": {"name": "get_pool_metrics",
                                                 "arguments": json.dumps({"key": c.key})}},
                        {"id": "2", "function": {"name": "get_track_record_memory",
                                                 "arguments": "{}"}},
                    ],
                }}]}
            return {"choices": [{"message": {
                "role": "assistant",
                "content": "ALPHA / SOL holds 57/100 [tc-01 | CoinGecko].",
            }}]}

        with mock.patch.object(agent, "llm_config",
                               return_value={"base_url": "http://x", "api_key": "k", "model": "m"}), \
             mock.patch.object(agent, "_chat_completion", side_effect=fake_chat):
            out = agent.run_llm_analysis(ctx, [c])
        self.assertEqual(rounds["n"], 2)
        self.assertEqual(len(ctx.trace), 2)
        self.assertEqual(len(out), 1)
        self.assertTrue(any("tc-01" in cit for cit in out[0]["citations"]))


# ------------------------------ 7. core reporting (builder-core / web) ----

class TestCoreReportingV5(unittest.TestCase):
    def test_archive_is_demo_and_defi_check_fields(self):
        c = scored(pool_fixture(name="DEMO / SOL"))
        c.checks = {
            "slot": 123456, "valid_mint": True, "exit_checked": True,
            "exit_routable": True, "exit_price_impact_pct": 1.1,
            "roundtrip_retention_pct": 98.9, "lp_locked_pct": 95.0,
            "rugcheck_score": 12.0, "rugcheck_risks": [],
        }
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            archive.append_snapshot(rt, [c], {"usd": 140.0}, is_demo=True)
            recs = archive.load_snapshots(rt)
            self.assertEqual(len(recs), 1)
            self.assertTrue(recs[0].get("demo"))
            self.assertEqual(recs[0]["checks"].get("slot"), 123456)
            self.assertTrue(recs[0]["checks"].get("exit_routable"))
            self.assertEqual(recs[0]["checks"].get("lp_locked_pct"), 95.0)

    def test_reportcard_naive_ts_and_high_score_sol_parity(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            now = datetime.now(timezone.utc)
            naive_ts = (now - timedelta(hours=30)).replace(tzinfo=None).isoformat()
            # High-score pool (clean >= 58) with SOL ret +5%, and low-score pool with SOL ret +50%
            snaps = [
                {"ts": naive_ts, "scan_id": "s1", "key": "HighP", "name": "HIGH / SOL",
                 "source": "trending_pool", "pool_address": "HighP", "price_usd": 100.0,
                 "sol_price_usd": 100.0, "score": 60, "flags": []},
                {"ts": naive_ts, "scan_id": "s1", "key": "LowP", "name": "LOW / SOL",
                 "source": "trending_pool", "pool_address": "LowP", "price_usd": 100.0,
                 "sol_price_usd": 200.0, "score": 30, "flags": []},
            ]
            (rt / "snapshots-20261209.jsonl").write_text(
                "\n".join(json.dumps(s) for s in snaps) + "\n", encoding="utf-8")

            class StubC:
                def pools_multi(self, a): return {"HighP": 120.0, "LowP": 90.0}, None
                def simple_prices(self, i): return {}, None
                def sol_price(self): return {"usd": 105.0}, None

            counts = reportcard.run_due_evaluations(StubC(), rt, now=now)
            self.assertEqual(counts["evaluated"], 2)
            rep = reportcard.build_report_data(rt, now=now)
            hs = rep["horizons"]["24"]["high_score"]
            # HighP had sol_then=100 -> sol_now=105 => sol_return_pct = +5.0%
            # LowP had sol_then=200 -> sol_now=105 => sol_return_pct = -47.5% (must NOT enter high_score!)
            self.assertEqual(hs.get("sol_mean_return_pct"), 5.0)
            self.assertEqual(hs.get("excess_vs_sol_pct"), 15.0)

    def test_replay_naive_ts_and_public_mode(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            now = datetime.now(timezone.utc)
            naive_ts = (now - timedelta(hours=10)).replace(tzinfo=None).isoformat()
            rec = {
                "ts": naive_ts, "scan_id": "s1", "key": "P1", "name": "P1 / SOL",
                "pool_address": "P1", "age_hours": 150.0, "liquidity_usd": 500_000.0,
                "tx_h24": 1000,
            }
            (rt / "snapshots-20261209.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")

            class PublicStub:
                mode = "public"
                def pool_ohlcv(self, addr, limit=1000):
                    return [], None
                def get(self, path, params=None):
                    raise AssertionError("market_chart/range must be skipped in public mode")

            res = replay.run_replay(PublicStub(), rt, now=now)
            self.assertEqual(res["pools_attempted"], 1)
            self.assertIsNone(res["sol_error"])

    def test_state_and_brief_markdown_escaping_and_links(self):
        evil_name = "EVIL [click](http://x) <img src=x> | `code`\nHACK / SOL"
        c = scored(pool_fixture(name=evil_name))
        c.token_address = "MintEvil111"
        c.checks = {
            "authority_source": "solana_rpc", "slot": 777,
            "mint_authority_active": False, "freeze_authority_active": False,
            "top10_share": 0.25, "exit_checked": True, "exit_routable": True,
            "exit_price_impact_pct": 1.2, "roundtrip_retention_pct": 98.8,
            "lp_locked_pct": 99.0,
        }
        st = {"pools": {"PoolAddr1111111111111111111111111111111111": {
            "name": "x", "score": 10, "flags": [], "was_top": True}}, "initialized": True}
        alerts = state.diff_and_update(st, [c])
        self.assertTrue(alerts)
        self.assertNotIn("[click]", alerts[0])
        self.assertNotIn("<img", alerts[0])

        md = brief.render_brief(
            [c], {"usd": 140.0, "change_24h": 1.0}, {},
            notes={"mode": "test", "generated_at": "now", "notes": [
                {"name": evil_name, "text": "Look [phish](http://x)", "citations": ["c <bad>"]}
            ]},
        )
        self.assertIn("https://solscan.io/token/MintEvil111", md)
        self.assertIn("Solana JSON-RPC", md)
        self.assertIn("slot 777", md)
        self.assertIn("99", md)
        self.assertNotIn("[click](http://x)", md)
        self.assertNotIn("<img", md)

    def test_dashboard_missing_ts_trace_and_attribution(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            now = datetime.now(timezone.utc).isoformat()
            # Include one corrupted snapshot lacking "ts"
            rows = [
                {"key": "bad_no_ts", "name": "BROKEN"},
                {"ts": now, "scan_id": "s1", "key": "P1", "name": "GOOD / SOL",
                 "source": "trending_pool", "pool_address": "Pool1",
                 "token_address": "Mint1", "price_usd": 1.0, "sol_price_usd": 140.0,
                 "score": 55, "flags": [], "change_h24": 5.0,
                 "volume_h24": 100000.0, "liquidity_usd": 500000.0,
                 "checks": {"authority_source": "solana_rpc", "slot": 888,
                            "lp_locked_pct": 90.0}},
            ]
            (rt / "snapshots-20261209.jsonl").write_text(
                "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
            agent.write_notes(rt, {
                "mode": agent.MODE_TEMPLATE, "generated_at": now,
                "notes": [{"name": "GOOD / SOL", "key": "P1", "text": "Solid.", "citations": ["tc-01"]}],
                "trace": [{"call_id": "tc-01", "tool": "get_solana_checks",
                           "source": "Solana JSON-RPC", "ok": True}],
            })
            data = dashboard.build_dashboard_data(rt)
            html_out = dashboard.render_dashboard(data)
            self.assertIn("Accumulating evidence", html_out)
            self.assertNotIn("Listed coins — no pool checks", html_out)
            self.assertIn("Risk board", html_out)
            self.assertIn("tc-01", html_out)
            self.assertIn("get_solana_checks", html_out)
            # Top & bottom CoinGecko + GeckoTerminal links
            top_header = html_out.split("<div class=\"chips\">")[0]
            self.assertIn("coingecko.com", top_header)
            self.assertIn("geckoterminal.com", top_header)

            # With a "market" row present, Listed coins section IS rendered
            rows.append({
                "ts": now, "scan_id": "s1", "key": "mktcoin", "name": "MKTCOIN (MKT)",
                "source": "market", "coin_id": "mktcoin", "price_usd": 0.5,
                "sol_price_usd": 140.0, "score": 50, "flags": [], "change_h24": 10.0,
                "volume_h24": 1_000_000.0, "market_cap_usd": 5_000_000.0,
            })
            (rt / "snapshots-20261209.jsonl").write_text(
                "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
            html_with_market = dashboard.render_dashboard(dashboard.build_dashboard_data(rt))
            self.assertIn("Listed coins — no pool checks", html_with_market)
            self.assertIn("MKTCOIN", html_with_market)

    def test_readme_sync_ordered_markers_and_report_alignment(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            ts = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
            fx = pool_fixture(name="SYNC / SOL")
            fx["attributes"]["address"] = "SyncPool1"
            archive.append_snapshot(
                rt,
                [scored(fx)],
                {"usd": 100.0},
                now=datetime.fromisoformat(ts),
            )
            bad_readme = rt / "BAD_README.md"
            bad_orig = f"{readme_sync.END}\nbetween\n{readme_sync.BEGIN}\n"
            bad_readme.write_text(bad_orig, encoding="utf-8")
            self.assertFalse(readme_sync.sync_readme(bad_readme, rt))
            self.assertEqual(bad_readme.read_text(encoding="utf-8"), bad_orig)

            good_readme = rt / "GOOD_README.md"
            good_readme.write_text(
                f"Header\n{readme_sync.BEGIN}\nold\n{readme_sync.END}\nFooter\n",
                encoding="utf-8",
            )
            self.assertTrue(readme_sync.sync_readme(good_readme, rt))
            updated = good_readme.read_text(encoding="utf-8")
            self.assertIn("1 snapshot entries", updated)
            self.assertTrue(updated.startswith("Header\n"))
            self.assertTrue(updated.endswith("\nFooter\n"))


# -------------------------------------------- 8. mcp_server, server, main --

class TestServersAndCliV5(unittest.TestCase):
    def test_mcp_server_protocol_and_tools(self):
        mcp_server = importlib.import_module("tailscout.mcp_server")
        init_res = mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init_res["result"]["protocolVersion"], "2024-11-05")
        self.assertIsNone(mcp_server.handle_message(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}))

        list_res = mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tool_names = {t["name"] for t in list_res["result"]["tools"]}
        self.assertIn("tailscout_scan_demo", tool_names)
        self.assertIn("tailscout_build_blink", tool_names)

        scan_res = mcp_server.handle_message({
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "tailscout_scan_demo", "arguments": {}},
        })
        self.assertFalse(scan_res["result"].get("isError", False))

        bh = blinks.b58encode(b"\x55" * 32)
        blink_res = mcp_server.handle_message({
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {"name": "tailscout_build_blink", "arguments": {
                "mint_address": "MintTest111", "payer": blinks.DEFAULT_FEE_PAYER,
                "blockhash": bh, "score": 57, "flags": [],
            }},
        })
        payload = json.loads(blink_res["result"]["content"][0]["text"])
        self.assertIn("transaction", payload)

    def test_http_server_routes_and_blinks_actions(self):
        server_mod = importlib.import_module("tailscout.server")
        bh = blinks.b58encode(b"\x77" * 32)
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            srv = server_mod.create_server(host="127.0.0.1", port=0, rt=rt)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("TailScout", r.read().decode("utf-8"))

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/actions.json", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertEqual(r.headers.get("Access-Control-Allow-Origin"), "*")
                self.assertIn("rules", json.loads(r.read()))

            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/actions/attest?mint=MintBlink1", timeout=5
            ) as r:
                self.assertEqual(r.status, 200)
                act = json.loads(r.read())
                self.assertEqual(act["type"], "action")

            # Host header spoofing must NOT be reflected in action hrefs
            host_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/actions/attest?mint=MintBlink1",
                headers={"Host": "evil.attacker.com"},
            )
            with urllib.request.urlopen(host_req, timeout=5) as r:
                self.assertEqual(r.status, 200)
                spoof_body = r.read().decode("utf-8")
                self.assertNotIn("evil.attacker.com", spoof_body)
                self.assertIn(f"127.0.0.1:{port}", spoof_body)

            with mock.patch.object(solana, "get_latest_blockhash", return_value=bh):
                # Client-supplied score/flags/slot spoofing must be ignored (falls back to UNVERIFIED)
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/actions/attest?mint=MintBlink1",
                    data=json.dumps({
                        "account": blinks.DEFAULT_FEE_PAYER,
                        "score": 99, "flags": [], "slot": 999999,
                    }).encode(),
                    headers={"content-type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    tx_res = json.loads(r.read())
                    self.assertEqual(tx_res["type"], "transaction")
                    self.assertTrue(tx_res["transaction"])
                    self.assertIn("score=na:flags=UNVERIFIED", tx_res["message"])
                    self.assertNotIn("score=99", tx_res["message"])

                # Non-iterable flags=123 must NOT raise TypeError
                req_int_flags = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/actions/attest?mint=MintBlink1",
                    data=json.dumps({
                        "account": blinks.DEFAULT_FEE_PAYER, "flags": 123,
                    }).encode(),
                    headers={"content-type": "application/json"},
                )
                with urllib.request.urlopen(req_int_flags, timeout=5) as r:
                    self.assertEqual(r.status, 200)

                # Invalid bodies / accounts return clean 400 JSON
                for bad_payload in (b"[]", b'{"account": 123}', b'{"account": "bad"}'):
                    bad_req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/actions/attest?mint=MintBlink1",
                        data=bad_payload,
                        headers={"content-type": "application/json"},
                    )
                    with self.assertRaises(urllib.error.HTTPError) as cm:
                        urllib.request.urlopen(bad_req, timeout=5)
                    self.assertEqual(cm.exception.code, 400)
                    cm.exception.close()

    def test_main_publish_guards_and_cli_subcommands(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            (rt / "snapshots-20261210.jsonl").write_text(
                json.dumps({"ts": "2026-12-10T00:00:00+00:00", "demo": True}) + "\n",
                encoding="utf-8",
            )
            self.assertFalse(main_mod.publish_tracked(rt))  # demo-only runtime blocked

        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            # watch --interval 0 and -1 must exit 2 immediately
            for bad_int in ("0", "-1"):
                p = subprocess.run(
                    [sys.executable, str(ROOT / "main.py"), "watch", "--demo",
                     "--watch", "2", "--interval", bad_int, "--runtime", str(rt)],
                    capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(p.returncode, 2, f"interval={bad_int}: {p.stdout} {p.stderr}")

            # watch --interval 1 isolates state.json / ALERTS.md inside rt
            had_root_state = (ROOT / "state.json").exists()
            p_ok = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), "watch", "--demo",
                 "--watch", "0", "--interval", "1", "--runtime", str(rt)],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(p_ok.returncode, 0, p_ok.stderr)
            self.assertTrue((rt / "state.json").exists())
            if not had_root_state:
                self.assertFalse((ROOT / "state.json").exists())

            # brief --demo --stdout prints a pool in Top unflagged, NEVER Portal
            p_brief = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), "brief", "--demo",
                 "--stdout", "--runtime", str(rt)],
                capture_output=True, text=True, encoding="utf-8", timeout=15,
            )
            self.assertEqual(p_brief.returncode, 0, p_brief.stderr)
            self.assertIn("Top unflagged:", p_brief.stdout)
            top_line = [ln for ln in p_brief.stdout.splitlines() if "Top unflagged:" in ln][-1]
            self.assertNotIn("Portal", top_line)

            # blink CLI check (offline using explicit --blockhash or mocked rpc)
            bh = blinks.b58encode(b"\x33" * 32)
            with mock.patch.object(solana, "get_latest_blockhash", return_value=bh), \
                 mock.patch.object(solana, "get_mint_checks",
                                   return_value={"errors": [], "valid_mint": True,
                                                 "mint_authority_active": False,
                                                 "freeze_authority_active": False}):
                args = type("A", (), {
                    "mint": "MintCLI111", "payer": blinks.DEFAULT_FEE_PAYER,
                    "post": True, "blockhash": bh, "runtime": str(rt),
                })()
                self.assertTrue(hasattr(main_mod, "cmd_blink"), "main.cmd_blink is not implemented")
                buf_blink = io.StringIO()
                with contextlib.redirect_stdout(buf_blink):
                    self.assertEqual(main_mod.cmd_blink(args), 0)
                blink_out = json.loads(buf_blink.getvalue())
                self.assertEqual(blink_out["type"], "transaction")
                self.assertTrue(blink_out["transaction"])

                # inspect CLI check (offline with mocked CoinGeckoClient & defi_checks)
                self.assertTrue(hasattr(main_mod, "cmd_inspect"), "main.cmd_inspect is not implemented")
                class FakeInspectClient:
                    mode = "public"
                    def token_info(self, a): return {"gt_score": 82.0, "mint_authority": "no", "freeze_authority": "no"}, None
                    def token_pools(self, a, page=1): return {"data": [pool_fixture(name="INSP / SOL", age_days=0.05)]}, None
                    def token_top_holders(self, a): return None, "n/a"
                    def pool_ohlcv(self, a, limit=24): return [], None
                with mock.patch.object(main_mod, "CoinGeckoClient", return_value=FakeInspectClient()), \
                     mock.patch.object(defi_checks, "check_jupiter_exit",
                                       return_value={"exit_checked": True, "exit_routable": True,
                                                     "exit_price_impact_pct": 1.2, "roundtrip_retention_pct": 98.8}), \
                     mock.patch.object(defi_checks, "check_rugcheck_summary",
                                       return_value={"rugcheck_score": 15.0, "lp_locked_pct": 95.0, "rugcheck_risks": []}):
                    mcp_server = importlib.import_module("tailscout.mcp_server")
                    mcp_audit = mcp_server.inspect_mint("MintCLI111", client=FakeInspectClient())
                    self.assertIn("BRAND_NEW", mcp_audit["flag_codes"])
                    i_args = type("A", (), {"mint": "MintCLI111", "public": True, "no_llm": True,
                                            "json": True, "runtime": str(rt)})()
                    buf_insp = io.StringIO()
                    with contextlib.redirect_stdout(buf_insp):
                        self.assertEqual(main_mod.cmd_inspect(i_args), 0)
                    cli_audit = json.loads(buf_insp.getvalue())
                    self.assertEqual(cli_audit["score"], mcp_audit["score"])
                    self.assertIn("BRAND_NEW", cli_audit["flag_codes"])
                    self.assertTrue(cli_audit["agent_notes"])
                    self.assertIn("BRAND_NEW", cli_audit["agent_notes"][0]["text"])
                    i_args_md = type("A", (), {"mint": "MintCLI111", "public": True, "no_llm": True,
                                               "json": False, "runtime": str(rt)})()
                    buf_insp_md = io.StringIO()
                    with contextlib.redirect_stdout(buf_insp_md):
                        self.assertEqual(main_mod.cmd_inspect(i_args_md), 0)
                    self.assertIn("TailScout Mint Audit", buf_insp_md.getvalue())
                    self.assertIn("INSP / SOL", buf_insp_md.getvalue())

            # Subprocess CLI checks for demo inspect, blink --post, and mcp stdio
            demo_mint = "2j5SaS7xy776qCBpyPQbZjyQSAtKiFgrwjfErthnW2ZM"
            p_insp = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), "inspect", demo_mint,
                 "--demo", "--json", "--no-llm", "--runtime", str(rt)],
                capture_output=True, text=True, encoding="utf-8", timeout=15,
            )
            self.assertEqual(p_insp.returncode, 0, p_insp.stderr)
            insp_json = json.loads(p_insp.stdout)
            self.assertEqual(insp_json["mint_address"], demo_mint)
            self.assertFalse(insp_json["checks"].get("is_honeypot"))

            p_blk = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), "blink", demo_mint,
                 "--demo", "--post", "--blockhash", bh, "--runtime", str(rt)],
                capture_output=True, text=True, encoding="utf-8", timeout=15,
            )
            self.assertEqual(p_blk.returncode, 0, p_blk.stderr)
            self.assertEqual(json.loads(p_blk.stdout)["type"], "transaction")

            mcp_stdin = "\n".join([
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"}),
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
            ]) + "\n"
            p_mcp = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), "mcp"],
                input=mcp_stdin, capture_output=True, text=True, encoding="utf-8", timeout=15,
            )
            self.assertEqual(p_mcp.returncode, 0, p_mcp.stderr)
            mcp_lines = [json.loads(ln) for ln in p_mcp.stdout.strip().splitlines() if ln.strip()]
            self.assertEqual(len(mcp_lines), 2)
            self.assertEqual(mcp_lines[0]["result"]["protocolVersion"], "2024-11-05")

            # cmd_replay with demo-only rt AND 0 pairs_scored must NOT clobber tracked docs/README
            (rt / "snapshots-20261210.jsonl").write_text(
                json.dumps({"ts": "2026-12-10T00:00:00+00:00", "demo": True}) + "\n",
                encoding="utf-8",
            )
            readme_before = (ROOT / "README.md").read_text(encoding="utf-8")
            docs_before = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
            with mock.patch.object(main_mod, "make_client") as mk, \
                 mock.patch.object(replay, "run_replay", return_value={
                     "replay_instants_utc": {"72": "x"}, "pairs_scored": 0,
                     "pools_scored": 0, "pools_skipped": [],
                     "summary": {"flagged_24h": {"n": 0, "mean_pct": None},
                                 "clean_24h": {"n": 0, "mean_pct": None}},
                 }):
                mk.return_value = object()
                r_args = type("A", (), {"runtime": str(rt), "demo": False, "no_llm": True, "public": False})()
                buf_rep = io.StringIO()
                with contextlib.redirect_stdout(buf_rep):
                    rc = main_mod.cmd_replay(r_args)
                self.assertEqual(rc, 0)
            self.assertEqual((ROOT / "README.md").read_text(encoding="utf-8"), readme_before)
            self.assertEqual((ROOT / "docs" / "index.html").read_text(encoding="utf-8"), docs_before)

    def test_pyproject_pep517_metadata_build(self):
        setuptools_bm = importlib.import_module("setuptools.build_meta")
        orig_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            try:
                os.chdir(ROOT)
                dist_info = setuptools_bm.prepare_metadata_for_build_wheel(td)
            finally:
                os.chdir(orig_cwd)
            self.assertTrue(dist_info.startswith("tailscout-"))
            self.assertTrue((Path(td) / dist_info / "METADATA").exists())


if __name__ == "__main__":
    unittest.main()
