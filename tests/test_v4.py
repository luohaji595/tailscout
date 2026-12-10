"""TailScout v4 regression tests — one class per review finding.

P0-1 CoinGecko authority state inversion ("no" read as ACTIVE)
P0-2 Token-2022 TLV parsed from the wrong offset with a shifted table
P0-3 one MissingMint tripping the RPC circuit breaker for the scan
P0-4 BOM .env unreadable + SOLANA_RPC_URL frozen at import time
P1-5 flag cap (49) must sit below the high-score bar (58)
P1-6 stale external analyst notes merged without a freshness check
P1-7 leaderboard purity: blocked universes + pool-only top boards
P1-8 agent layer crashes (list content, truncated responses, holders)
P1-10 demo/empty runs must not overwrite tracked README / docs files
"""
import http.client
import json
import os
import struct
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tailscout import agent, brief as brief_mod, checks, dashboard, envload  # noqa: E402
from tailscout import model, scoring, solana  # noqa: E402
from tailscout.model import Candidate  # noqa: E402
import main as main_mod  # noqa: E402

FIXTURE = json.loads((ROOT / "tailscout" / "demo_fixture.json")
                     .read_text(encoding="utf-8"))


def pool_candidate(name="POOLX / SOL", token="TokenX"):
    c = Candidate(name=name, source="trending_pool", address="PoolAddr",
                  token_address=token, price_usd=1.0, change_h24=10.0,
                  volume_h24=100_000.0, liquidity_usd=500_000.0,
                  created_at=datetime.now(timezone.utc) - timedelta(days=3))
    scoring.score_candidate(c)
    return c


# ---------------------------------------------------------------- P0-1

class TestAuthorityStateRealShape(unittest.TestCase):
    """CoinGecko's real wire shape is the literal strings "yes"/"no"
    or null — v3 treated any non-null string as an active authority."""

    def test_authority_state_mapping(self):
        self.assertFalse(checks._authority_state("no"))
        self.assertFalse(checks._authority_state("NO"))
        self.assertFalse(checks._authority_state("false"))
        self.assertTrue(checks._authority_state("yes"))
        self.assertTrue(checks._authority_state("true"))
        self.assertTrue(checks._authority_state("SomeAuthorityAddr111"))
        self.assertIsNone(checks._authority_state(None))
        self.assertIsNone(checks._authority_state(""))

    def _flags_for(self, addr):
        attrs = FIXTURE["token_info"][addr]

        class Stub:
            def token_info(self, a):
                return attrs, None

            def token_top_holders(self, a):
                return None, "unused"

        d = {"errors": []}
        checks._cg_token_extras(Stub(), addr, d)
        checks._resolve_unified(d)
        return d, [code for code, _ in checks.chain_flags(d)]

    def test_fixture_no_means_renounced_no_flags(self):
        no_addrs = [a for a, v in FIXTURE["token_info"].items()
                    if v.get("mint_authority") == "no"]
        self.assertTrue(no_addrs)  # fixture really carries "no" tokens
        for addr in no_addrs:
            d, codes = self._flags_for(addr)
            self.assertFalse(d["mint_authority_active"], addr)
            self.assertFalse(d["freeze_authority_active"], addr)
            self.assertNotIn("MINT_AUTHORITY_ACTIVE", codes, addr)
            self.assertNotIn("FREEZE_AUTHORITY_ACTIVE", codes, addr)

    def test_fixture_yes_means_active_flags(self):
        yes = [a for a, v in FIXTURE["token_info"].items()
               if v.get("mint_authority") == "yes"]
        self.assertTrue(yes)
        d, codes = self._flags_for(yes[0])
        self.assertTrue(d["mint_authority_active"])
        self.assertTrue(d["freeze_authority_active"])
        self.assertIn("MINT_AUTHORITY_ACTIVE", codes)
        self.assertIn("FREEZE_AUTHORITY_ACTIVE", codes)

    def test_fixture_null_means_unknown(self):
        nulls = [a for a, v in FIXTURE["token_info"].items()
                 if v.get("mint_authority") is None]
        self.assertTrue(nulls)
        d, codes = self._flags_for(nulls[0])
        # Both sources silent: the unified fields stay unset, which
        # every consumer reads as None == unknown.
        self.assertIsNone(d.get("mint_authority_active"))
        self.assertIsNone(d.get("freeze_authority_active"))
        self.assertNotIn("MINT_AUTHORITY_ACTIVE", codes)
        self.assertNotIn("FREEZE_AUTHORITY_ACTIVE", codes)

    def test_brief_prints_unknown_never_renounced_for_none(self):
        c = pool_candidate()
        c.checks = {"mint_authority_active": None,
                    "freeze_authority_active": None,
                    "top10_share": None, "errors": []}
        line = brief_mod._checks_line(c)
        self.assertIn("mint authority unknown", line)
        self.assertIn("freeze authority unknown", line)
        self.assertNotIn("renounced", line)

    def test_brief_prints_renounced_only_for_explicit_false(self):
        c = pool_candidate()
        c.checks = {"mint_authority_active": False,
                    "freeze_authority_active": True,
                    "top10_share": None, "errors": []}
        line = brief_mod._checks_line(c)
        self.assertIn("mint authority renounced", line)
        self.assertIn("freeze authority ACTIVE", line)


# ---------------------------------------------------------------- P0-2

def spec_mint_bytes(extensions=(), account_type=1):
    """82-byte base + zero padding, AccountType at byte 165, TLV from 166."""
    data = bytearray(82)
    struct.pack_into("<I", data, 0, 0)          # mint authority: none
    struct.pack_into("<Q", data, 36, 1_000_000)
    data[44] = 6
    data[45] = 1
    struct.pack_into("<I", data, 46, 0)         # freeze authority: none
    data += bytes(166 - len(data))
    data[165] = account_type
    for ext_type, payload in extensions:
        data += struct.pack("<HH", ext_type, len(payload)) + payload
    return bytes(data)


class TestToken2022TLVSpec(unittest.TestCase):
    def test_permanent_delegate_and_non_transferable_detected(self):
        parsed = solana.parse_mint_account(
            spec_mint_bytes(extensions=[(12, b"\x00" * 32), (9, b"")]),
            solana.TOKEN2022_PROGRAM)
        self.assertTrue(parsed["token2022"])
        self.assertIn("PermanentDelegate", parsed["extensions"])
        self.assertIn("NonTransferable", parsed["extensions"])
        codes = [c for c, _ in checks.chain_flags(parsed)]
        self.assertIn("PERMANENT_DELEGATE", codes)
        self.assertIn("NON_TRANSFERABLE", codes)

    def test_plain_82_byte_mint_has_no_extensions(self):
        data = bytearray(82)
        struct.pack_into("<Q", data, 36, 5)
        data[44] = 6
        data[45] = 1
        parsed = solana.parse_mint_account(bytes(data), solana.TOKEN_PROGRAM)
        self.assertEqual(parsed["extensions"], [])
        self.assertFalse(parsed["token2022"])

    def test_tlv_requires_account_type_byte(self):
        # A Token-2022 account too short to hold byte 165, or whose
        # byte 165 is not AccountType=Mint, yields no extensions.
        short = solana.parse_mint_account(spec_mint_bytes()[:120],
                                          solana.TOKEN2022_PROGRAM)
        self.assertEqual(short["extensions"], [])
        wrong = solana.parse_mint_account(
            spec_mint_bytes(extensions=[(12, b"\x00" * 32)], account_type=2),
            solana.TOKEN2022_PROGRAM)
        self.assertEqual(wrong["extensions"], [])


# ---------------------------------------------------------------- P0-3

class TestCircuitBreaker(unittest.TestCase):
    def _run(self, fn, n=4):
        cands = [Candidate(name=f"C{i} / SOL", source="trending_pool",
                           token_address=f"Tok{i}") for i in range(n)]
        summary = checks.run_checks(None, cands, mint_checks_fn=fn)
        return summary, cands

    def test_missing_mint_never_trips_breaker(self):
        calls = []

        def missing(addr):
            calls.append(addr)
            return {"errors": ["mint account not found on-chain"]}

        summary, _ = self._run(missing)
        self.assertEqual(len(calls), 4)          # every candidate checked
        self.assertFalse(summary["rpc_dead"])
        self.assertEqual(summary["checked"], 4)

    def test_consecutive_transport_failures_trip_breaker(self):
        calls = []

        def dead(addr):
            calls.append(addr)
            return {"errors": ["RPC request failed: timeout"],
                    "transport_error": True}

        summary, _ = self._run(dead)
        self.assertTrue(summary["rpc_dead"])
        self.assertEqual(len(calls), checks.TRANSPORT_FAILURE_LIMIT)

    def test_intermittent_transport_failures_do_not_trip(self):
        seq = iter([True, False, True, False])

        def flaky(addr):
            if next(seq):
                return {"errors": ["timeout"], "transport_error": True}
            return {"errors": [], "mint_authority_active": False}

        summary, _ = self._run(flaky)
        self.assertFalse(summary["rpc_dead"])
        self.assertEqual(summary["checked"], 4)


# ---------------------------------------------------------------- P0-4

class TestConfigLoading(unittest.TestCase):
    def test_bom_env_file_loads(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / ".env"
            path.write_bytes(b"\xef\xbb\xbfTAILSCOUT_BOM_KEY=from-bom\n")
            was_loaded = envload._LOADED
            envload._LOADED = False  # one-shot flag: reset for this test
            try:
                envload.load_dotenv(path)
                self.assertEqual(os.environ.get("TAILSCOUT_BOM_KEY"),
                                 "from-bom")
            finally:
                os.environ.pop("TAILSCOUT_BOM_KEY", None)
                envload._LOADED = was_loaded

    def test_rpc_url_is_lazy(self):
        old = os.environ.pop("SOLANA_RPC_URL", None)
        try:
            self.assertEqual(solana.rpc_url(), solana.DEFAULT_RPC_URL)
            os.environ["SOLANA_RPC_URL"] = "https://example.invalid/rpc"
            # Set AFTER import: a module-level frozen constant would
            # still return the default here.
            self.assertEqual(solana.rpc_url(), "https://example.invalid/rpc")
        finally:
            os.environ.pop("SOLANA_RPC_URL", None)
            if old is not None:
                os.environ["SOLANA_RPC_URL"] = old


# ---------------------------------------------------------------- P1-5

class TestCapBelowHighScore(unittest.TestCase):
    def test_cap_strictly_below_high_score(self):
        self.assertEqual(scoring.FLAG_SCORE_CAP, 49)
        self.assertLess(scoring.FLAG_SCORE_CAP, scoring.HIGH_SCORE)


# ---------------------------------------------------------------- P1-6

class TestExternalNotesFreshness(unittest.TestCase):
    def _write(self, rt: Path, generated_at):
        payload = {"notes": [{"name": "X", "key": "k",
                              "text": "External verdict.",
                              "citations": ["src"]}]}
        if generated_at is not None:
            payload["generated_at"] = generated_at
            payload["scan_id"] = "scan-1"
        (rt / "analyst_notes.json").write_text(json.dumps(payload),
                                               encoding="utf-8")

    def test_fresh_notes_merge_with_source_stamp(self):
        c = pool_candidate()
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            self._write(rt, datetime.now(timezone.utc).isoformat())
            payload = agent.build_notes([c], rt, use_llm=False)
            self.assertEqual(payload["mode"], agent.MODE_EXTERNAL)
            self.assertEqual(payload["source_scan_id"], "scan-1")
            self.assertTrue(payload["source_generated_at"])

    def test_stale_notes_fall_back_to_template(self):
        c = pool_candidate()
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            stale = datetime.now(timezone.utc) - timedelta(hours=3)
            self._write(rt, stale.isoformat())
            payload = agent.build_notes([c], rt, use_llm=False)
            self.assertEqual(payload["mode"], agent.MODE_TEMPLATE)

    def test_notes_without_timestamp_are_ignored(self):
        c = pool_candidate()
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            self._write(rt, None)
            payload = agent.build_notes([c], rt, use_llm=False)
            self.assertEqual(payload["mode"], agent.MODE_TEMPLATE)

    def test_load_notes_skips_stale_external(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            stale = datetime.now(timezone.utc) - timedelta(hours=5)
            self._write(rt, stale.isoformat())
            (rt / "agent-notes.json").write_text(json.dumps(
                {"mode": agent.MODE_TEMPLATE, "generated_at": "x",
                 "notes": [{"name": "T", "key": "", "text": "Template.",
                            "citations": []}]}), encoding="utf-8")
            loaded = agent.load_notes(rt)
            self.assertEqual(loaded["mode"], agent.MODE_TEMPLATE)
            self.assertEqual(loaded["notes"][0]["text"], "Template.")


# ---------------------------------------------------------------- P1-7

def market_item(coin_id, symbol, name, price=1.0, **kw):
    item = {"id": coin_id, "symbol": symbol, "name": name,
            "current_price": price, "market_cap": 10_000_000,
            "total_volume": 500_000, "price_change_percentage_24h": 5.0}
    item.update(kw)
    return item


class TestUniverseV4(unittest.TestCase):
    def test_tokenized_stocks_blocked(self):
        for item in (market_item("robinhood-xstock", "hoodx",
                                 "Robinhood xStock", 55.0),
                     market_item("coinbase-xstock", "coinx",
                                 "Coinbase xStock", 300.0),
                     market_item("tesla-xstock", "tslax", "Tesla xStock", 250.0),
                     market_item("whatever", "NVDAX", "NVIDIA tokenized", 130.0)):
            self.assertIsNone(model.market_to_candidate(item), item["id"])

    def test_yield_stables_lst_and_ftt_blocked(self):
        for item in (market_item("ethena-staked-usde", "susde",
                                 "Ethena Staked USDe", 1.26),
                     market_item("resolv-usd", "reusd", "Resolv USD", 1.12),
                     market_item("jito-staked-sol", "jitosol",
                                 "Jito Staked SOL", 190.0),
                     market_item("marinade-staked-sol", "msol",
                                 "Marinade staked SOL", 185.0),
                     market_item("ftx-token", "ftt", "FTX Token", 1.5)):
            self.assertIsNone(model.market_to_candidate(item), item["id"])

    def test_plain_longtail_coin_still_passes(self):
        item = market_item("some-meme", "meme", "Some Meme", 0.02)
        self.assertIsNotNone(model.market_to_candidate(item))


class TestLeaderboardPurity(unittest.TestCase):
    def _market_candidate(self):
        c = Candidate(name="BigCoin (BIG)", source="market",
                      coin_id="bigcoin", price_usd=3.0, change_h24=10.0,
                      volume_h24=1_000_000.0, market_cap_usd=50_000_000.0)
        scoring.score_candidate(c)
        assert not c.flags
        return c

    def test_brief_top_board_is_pool_only(self):
        pool = pool_candidate()
        market = self._market_candidate()
        md = brief_mod.render_brief(
            [market, pool], sol={"price_usd": 150.0}, source_errors={},
            notes=None)
        top, _, listed = md.partition("## Listed coins (no pool checks)")
        self.assertIn("POOLX / SOL", top)
        self.assertNotIn("BigCoin", top)
        self.assertIn("BigCoin (BIG)", listed)
        self.assertIn("listed coin — no pool checks", listed)

    def test_dashboard_top_board_is_pool_only(self):
        def rec(name, source, score):
            return {"name": name, "source": source, "score": score,
                    "ts": "2026-12-10T00:00:00+00:00",
                    "price_usd": 1.0, "change_h24": 1.0,
                    "volume_h24": 1000.0, "liquidity_usd": 5000.0,
                    "flags": [], "risk": "low", "verified": False,
                    "checks_summary": ""}
        data = {"generated_at": "t", "sol_usd": 150.0,
                "snapshots_total": 2, "rounds": 1,
                "latest": [rec("BigCoin (BIG)", "market", 90),
                           rec("POOLX / SOL", "trending_pool", 50)],
                "series": [], "report": {"evaluations_total": 0},
                "first_snapshot_at": "—", "first_24h_maturity": "—",
                "notes": None, "replay": None}
        html = dashboard.render_dashboard(data)
        top, _, listed = html.partition("Listed coins — no pool checks")
        self.assertIn("POOLX / SOL", top)
        self.assertNotIn("BigCoin", top)
        self.assertIn("BigCoin (BIG)", listed)


# ---------------------------------------------------------------- P1-8

class TestAgentRobustness(unittest.TestCase):
    def _ctx(self):
        cands = [pool_candidate("Alpha / SOL", "TokA"),
                 pool_candidate("Beta / SOL", "TokB")]
        return agent.ToolContext(cands), cands

    def test_list_format_content_is_joined(self):
        ctx, cands = self._ctx()
        reply = {"choices": [{"message": {"role": "assistant", "content": [
            {"type": "text", "text": "Alpha / SOL looks liquid."},
            {"type": "text", "text": "Beta / SOL is thinner."}]}}]}
        with mock.patch.object(agent, "llm_config",
                               return_value={"base": "x", "key": "k",
                                             "model": "m"}), \
             mock.patch.object(agent, "_chat_completion",
                               return_value=reply):
            notes = agent.run_llm_analysis(ctx, cands)
        self.assertIsNotNone(notes)
        joined = " ".join(n["text"] for n in notes)
        self.assertIn("Alpha / SOL looks liquid.", joined)

    def test_incomplete_read_degrades_to_none(self):
        ctx, cands = self._ctx()
        with mock.patch.object(agent, "llm_config",
                               return_value={"base": "x", "key": "k",
                                             "model": "m"}), \
             mock.patch.object(agent, "_chat_completion",
                               side_effect=http.client.IncompleteRead(b"x")):
            self.assertIsNone(agent.run_llm_analysis(ctx, cands))

    def test_unsplittable_text_goes_to_first_candidate_only(self):
        ctx, cands = self._ctx()
        reply = {"choices": [{"message": {"role": "assistant",
                                           "content": "One generic essay "
                                                      "about the market."}}]}
        with mock.patch.object(agent, "llm_config",
                               return_value={"base": "x", "key": "k",
                                             "model": "m"}), \
             mock.patch.object(agent, "_chat_completion",
                               return_value=reply):
            notes = agent.run_llm_analysis(ctx, cands)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["name"], "Alpha / SOL")

    def test_holders_prefers_cached_cg_share(self):
        c = pool_candidate()
        c.checks = {"cg_top10_share": 0.42}
        ctx = agent.ToolContext([c])
        with mock.patch.object(solana, "get_mint_checks",
                               side_effect=AssertionError("RPC must not run")):
            out = agent._tool_get_holders(ctx, "TokenX")
        self.assertEqual(out["top10_share"], 0.42)
        self.assertIn("CoinGecko", out["source"])


# ---------------------------------------------------------------- P1-10

class TestPublishGuards(unittest.TestCase):
    def test_publish_tracked_rules(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            self.assertFalse(main_mod.publish_tracked(rt))       # empty
            self.assertFalse(main_mod.publish_tracked(rt, demo=True))
            (rt / "snapshots-2026-12-10.jsonl").write_text("{}\n",
                                                           encoding="utf-8")
            self.assertTrue(main_mod.publish_tracked(rt))        # has data
            self.assertFalse(main_mod.publish_tracked(rt, demo=True))

    def test_demo_scan_does_not_touch_tracked_files(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rt = root / "runtime"
            rt.mkdir()
            readme = root / "README.md"
            readme.write_text("SENTINEL", encoding="utf-8")
            args = type("A", (), {"runtime": str(rt), "demo": True,
                                  "no_llm": True})()
            with mock.patch.object(main_mod, "ROOT", root), \
                 mock.patch.object(main_mod, "README_FILE", readme):
                rc = main_mod.cmd_scan(args)
            self.assertEqual(rc, 0)
            self.assertEqual(readme.read_text(encoding="utf-8"), "SENTINEL")
            self.assertFalse((root / "docs" / "index.html").exists())


if __name__ == "__main__":
    unittest.main()
