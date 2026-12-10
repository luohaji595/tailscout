"""v3 tests: cold-start/bug sweep (P0-4), Solana chain checks (P0-2),
analyst layer + demo mode (P0-1), leaderboard discipline (P1-5),
long-tail universe (P1-6), report-card statistics policy (P1-7).

No network, no API keys: HTTP transports are monkeypatched, chain
parsing runs on hand-built account bytes, demo mode runs on the
recorded fixture that ships in the package.
"""

import io
import json
import struct
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_scoring import pool_fixture, scored  # noqa: E402
from tailscout import agent, archive, checks, dashboard, reportcard  # noqa: E402
from tailscout import replay, scoring, solana  # noqa: E402
from tailscout.brief import render_brief  # noqa: E402
from tailscout.client import CoinGeckoClient, CoinGeckoError  # noqa: E402
from tailscout.demo import DemoClient  # noqa: E402
from tailscout.envload import load_dotenv  # noqa: E402
from tailscout.model import Candidate, _f, _i, _parse_ts  # noqa: E402
from tailscout.model import market_to_candidate, normalize, pool_to_candidate  # noqa: E402


# -- P0-4: NaN / numeric hygiene -------------------------------------------

class TestNaNHygiene(unittest.TestCase):
    def test_f_rejects_nan_and_inf(self):
        self.assertIsNone(_f("nan"))
        self.assertIsNone(_f(float("nan")))
        self.assertIsNone(_f("inf"))
        self.assertIsNone(_f("-Infinity"))
        self.assertEqual(_f("1.5"), 1.5)
        self.assertEqual(_f(0), 0.0)

    def test_nan_payload_cannot_produce_high_score_or_hide(self):
        # The v2 bomb: "nan" strings disabled every flag comparison
        # (all False) while clamps saturated the score to 92/100.
        fx = pool_fixture()
        fx["attributes"]["base_token_price_usd"] = "nan"
        fx["attributes"]["price_change_percentage"] = {
            "h1": "nan", "h6": "nan", "h24": "nan"}
        fx["attributes"]["volume_usd"] = {"h1": "nan", "h6": "nan", "h24": "nan"}
        fx["attributes"]["reserve_in_usd"] = "nan"
        c = scored(fx)
        self.assertLess(c.score, 59)
        self.assertNotEqual(c.score, 92)
        self.assertIsNone(c.price_usd)
        self.assertIsNone(c.change_h24)
        self.assertIsNone(c.liquidity_usd)

    def test_string_tx_counts_coerced(self):
        fx = pool_fixture()
        fx["attributes"]["transactions"]["h24"] = {"buys": "900", "sells": "700"}
        c = pool_to_candidate(fx, "trending_pool")
        self.assertEqual(c.buys_h24, 900)
        self.assertEqual(c.tx_h24, 1600)
        self.assertEqual(_i("42"), 42)
        self.assertIsNone(_i("lots"))

    def test_naive_timestamp_read_as_utc(self):
        dt = _parse_ts("2026-12-01T10:00:00")
        self.assertIsNotNone(dt)
        self.assertEqual(dt.tzinfo, timezone.utc)
        fx = pool_fixture()
        fx["attributes"]["pool_created_at"] = "2026-12-01T10:00:00"  # no Z
        c = pool_to_candidate(fx, "trending_pool")
        self.assertIsNotNone(c.age_hours)  # must not raise


# -- P0-4: .env, URL encoding, error handling -------------------------------

class TestEnvLoad(unittest.TestCase):
    def test_dotenv_loads_without_overriding(self):
        import os
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / ".env"
            p.write_text('TAILSCOUT_TEST_A=from-file\n'
                         'TAILSCOUT_TEST_B="quoted"\n# comment\n\n')
            os.environ.pop("TAILSCOUT_TEST_A", None)
            os.environ["TAILSCOUT_TEST_B"] = "from-shell"
            import tailscout.envload as envload
            envload._LOADED = False  # test isolation: allow one load
            try:
                self.assertTrue(load_dotenv(p))
                self.assertEqual(os.environ.get("TAILSCOUT_TEST_A"), "from-file")
                self.assertEqual(os.environ.get("TAILSCOUT_TEST_B"), "from-shell")
            finally:
                envload._LOADED = True  # restore: real loads already done
                os.environ.pop("TAILSCOUT_TEST_A", None)
                os.environ.pop("TAILSCOUT_TEST_B", None)


class _FakeResp:
    def __init__(self, payload):
        self._buf = io.BytesIO(json.dumps(payload).encode())

    def __enter__(self):
        return self._buf

    def __exit__(self, *a):
        return False


class TestClientHardening(unittest.TestCase):
    def _client(self):
        return CoinGeckoClient(api_key="test-key")

    def test_query_params_percent_encoded(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            return _FakeResp({"ok": True})

        orig = scoring  # keep linters quiet; patch via client module ns
        import tailscout.client as client_mod
        old = client_mod.urllib.request.urlopen
        client_mod.urllib.request.urlopen = fake_urlopen
        try:
            self._client().get("/simple/price", {"ids": "a b,c", "x": "1&2"})
        finally:
            client_mod.urllib.request.urlopen = old
        self.assertIn("a%20b%2Cc", captured["url"])
        self.assertIn("x=1%262", captured["url"])
        self.assertNotIn("a b", captured["url"])

    def test_malformed_json_retried_then_raises(self):
        calls = {"n": 0}

        class BadResp:
            def __enter__(self):
                return io.BytesIO(b"{not json")

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            calls["n"] += 1
            return BadResp()

        import tailscout.client as client_mod
        old = client_mod.urllib.request.urlopen
        client_mod.urllib.request.urlopen = fake_urlopen
        try:
            with self.assertRaises(CoinGeckoError):
                self._client().get("/ping")
        finally:
            client_mod.urllib.request.urlopen = old
        self.assertEqual(calls["n"], 3)  # retried, then surfaced — not swallowed

    def test_429_retry_after_honoured_then_success(self):
        calls = {"n": 0}

        def fake_urlopen(req, timeout=None):
            calls["n"] += 1
            if calls["n"] == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 429, "rate limited",
                    {"Retry-After": "0"}, None)
            return _FakeResp({"ok": True})

        import tailscout.client as client_mod
        old = client_mod.urllib.request.urlopen
        client_mod.urllib.request.urlopen = fake_urlopen
        try:
            out = self._client().get("/ping")
        finally:
            client_mod.urllib.request.urlopen = old
        self.assertEqual(out, {"ok": True})
        self.assertEqual(calls["n"], 2)

    def test_pools_multi_chunks_beyond_30(self):
        client = self._client()
        seen = []

        def fake_get(path, params=None):
            seen.append(path)
            return {"data": []}

        client.get = fake_get
        addrs = [f"Addr{i:02d}" for i in range(45)]
        prices, err = client.pools_multi(addrs)
        self.assertIsNone(err)
        self.assertEqual(prices, {})
        self.assertEqual(len(seen), 2)  # 30 + 15: chunked, NOT truncated


# -- P0-4/P1-5: scoring fixes ------------------------------------------------

class TestScoringFixes(unittest.TestCase):
    def test_zero_liquidity_means_zero_volume_points(self):
        fx = pool_fixture(reserve="0", vol_h24="5000000")
        c = pool_to_candidate(fx, "trending_pool")
        self.assertEqual(scoring._volume_points(c), 0.0)

    def test_extreme_churn_decays_volume_points(self):
        c = Candidate(name="X / SOL", source="trending_pool",
                      volume_h24=610_000.0, liquidity_usd=10_000.0)
        self.assertEqual(scoring._volume_points(c), 25 * 0.3)  # floor
        c2 = Candidate(name="Y / SOL", source="trending_pool",
                       volume_h24=20_000.0, liquidity_usd=10_000.0)
        self.assertEqual(scoring._volume_points(c2), 25.0)  # ratio 2: full

    def test_capped_label_only_when_cap_bites(self):
        # v4: FLAG_SCORE_CAP is 49 (below HIGH_SCORE=58). raw <= 49
        # with a flag: must NOT claim "capped"
        c = scored(pool_fixture(reserve="50000", vol_h24="50000"))
        self.assertTrue(c.flags)  # THIN_LIQUIDITY
        self.assertLessEqual(c.raw_score, scoring.FLAG_SCORE_CAP)
        joined = " ".join(c.reasons)
        self.assertNotIn("capped at", joined)
        self.assertIn("flagged:", joined)
        # raw > 49 with a flag: the cap label appears, with the raw score
        hot = Candidate(
            name="HOT / SOL", source="trending_pool", price_usd=1.0,
            change_h1=20.0, change_h24=600.0, volume_h24=2_000_000.0,
            liquidity_usd=1_000_000.0,
            created_at=datetime.now(timezone.utc) - timedelta(days=3))
        scoring.score_candidate(hot)
        self.assertGreater(hot.raw_score, scoring.FLAG_SCORE_CAP)
        self.assertEqual(hot.score, scoring.FLAG_SCORE_CAP)
        self.assertIn(f"capped at {scoring.FLAG_SCORE_CAP} (raw {hot.raw_score})",
                      " ".join(hot.reasons))

    def test_high_score_single_source(self):
        self.assertEqual(reportcard.HIGH_SCORE, scoring.HIGH_SCORE)
        self.assertEqual(replay.HIGH_SCORE, scoring.HIGH_SCORE)
        self.assertEqual(scoring.HIGH_SCORE, 58)  # calibrated, see scoring.py


# -- P0-2: Solana chain checks ------------------------------------------------

def _mint_bytes(mint_active=True, freeze_active=False, supply=1_000_000,
                decimals=6, token2022=False, extensions=()):
    """Spec-conformant mint account bytes (v4): 82-byte base; Token-2022
    accounts pad with zeros up to byte 165, carry AccountType=1 (Mint)
    AT byte 165, and TLV entries start at byte 166."""
    data = bytearray(82)
    struct.pack_into("<I", data, 0, 1 if mint_active else 0)
    struct.pack_into("<Q", data, 36, supply)
    data[44] = decimals
    data[45] = 1
    struct.pack_into("<I", data, 46, 1 if freeze_active else 0)
    if token2022:
        data += bytes(166 - len(data))  # zero padding to byte 165
        data[165] = 1  # AccountType: Mint
        for ext_type, payload in extensions:
            data += struct.pack("<HH", ext_type, len(payload)) + payload
    return bytes(data)


class TestSolanaParsing(unittest.TestCase):
    def test_classic_mint_authorities(self):
        parsed = solana.parse_mint_account(
            _mint_bytes(mint_active=True, freeze_active=False),
            solana.TOKEN_PROGRAM)
        self.assertTrue(parsed["mint_authority_active"])
        self.assertFalse(parsed["freeze_authority_active"])
        self.assertEqual(parsed["supply_raw"], 1_000_000)
        self.assertFalse(parsed["token2022"])
        self.assertEqual(parsed["extensions"], [])

    def test_token2022_extensions_named(self):
        # Official ExtensionType ids: 12 = PermanentDelegate,
        # 9 = NonTransferable (v3's table had both wrong).
        parsed = solana.parse_mint_account(
            _mint_bytes(token2022=True,
                        extensions=[(12, b"\x00" * 32), (9, b"")]),
            solana.TOKEN2022_PROGRAM)
        self.assertTrue(parsed["token2022"])
        self.assertIn("PermanentDelegate", parsed["extensions"])
        self.assertIn("NonTransferable", parsed["extensions"])

    def test_chain_flags_from_checks(self):
        codes = [c for c, _ in checks.chain_flags({
            "mint_authority_active": True, "freeze_authority_active": False,
            "top10_share": 0.72, "extensions": ["PermanentDelegate"]})]
        self.assertIn("MINT_AUTHORITY_ACTIVE", codes)
        self.assertIn("HOLDER_CONCENTRATION", codes)
        self.assertIn("PERMANENT_DELEGATE", codes)
        self.assertNotIn("FREEZE_AUTHORITY_ACTIVE", codes)

    def test_unavailable_checks_never_flag(self):
        self.assertEqual(checks.chain_flags({"errors": ["rpc down"]}), [])
        self.assertEqual(checks.chain_flags({}), [])

    def test_coingecko_info_is_a_full_second_source(self):
        # The info payload carries authorities + distribution in the
        # REAL wire shape (v4): literal "yes" = authority held, "no" =
        # renounced, null = unknown; top_10 % parsed.
        class FakeCG:
            def token_info(self, addr):
                return {"gt_score": 42.0, "mint_authority": "yes",
                        "freeze_authority": "no",
                        "holders": {"count": 1234,
                                    "distribution_percentage":
                                        {"top_10": "63.5"}}}, None

            def token_top_holders(self, addr):
                return None, "unused"

        checks_dict = {"errors": ["rpc blocked"]}
        checks._cg_token_extras(FakeCG(), "TokenX", checks_dict)
        checks._resolve_unified(checks_dict)
        self.assertTrue(checks_dict["mint_authority_active"])
        self.assertFalse(checks_dict["freeze_authority_active"])
        self.assertEqual(checks_dict["cg_top10_share"], 0.635)
        self.assertEqual(checks_dict["authority_source"], "coingecko_token_info")
        codes = [c for c, _ in checks.chain_flags(checks_dict)]
        self.assertIn("MINT_AUTHORITY_ACTIVE", codes)
        self.assertIn("HOLDER_CONCENTRATION", codes)
        self.assertNotIn("FREEZE_AUTHORITY_ACTIVE", codes)

    def test_chain_flags_merge_and_recap(self):
        c = scored(pool_fixture())
        before = c.score
        scoring.apply_additional_flags(
            c, [("MINT_AUTHORITY_ACTIVE", "mint is live")])
        self.assertIn("MINT_AUTHORITY_ACTIVE", [x for x, _ in c.flags])
        self.assertLessEqual(c.score, scoring.FLAG_SCORE_CAP)
        self.assertEqual(c.raw_score, before)  # raw preserved honestly


# -- P1-6: long-tail universe ---------------------------------------------------

def _market_item(id_, symbol, rank, price=2.0, change=5.0, mcap=50_000_000):
    return {"id": id_, "symbol": symbol, "name": id_.title(),
            "current_price": price, "price_change_percentage_24h": change,
            "total_volume": 1_000_000, "market_cap": mcap,
            "market_cap_rank": rank}


class TestLongTailUniverse(unittest.TestCase):
    def test_bluechips_and_stables_excluded(self):
        self.assertIsNone(market_to_candidate(_market_item("solana", "sol", 3)))
        self.assertIsNone(market_to_candidate(_market_item("aave", "aave", 40)))
        self.assertIsNone(market_to_candidate(
            _market_item("global-dollar", "usdg", 60, price=1.0, change=0.02)))
        self.assertIsNone(market_to_candidate(
            _market_item("sofi-usd", "sofid", 300, price=0.999, change=0.01)))

    def test_top100_rank_excluded_rank101_kept(self):
        self.assertIsNone(market_to_candidate(_market_item("big", "big", 100)))
        self.assertIsNotNone(market_to_candidate(_market_item("small", "sml", 450)))

    def test_peg_price_band_excluded_even_with_unknown_symbol(self):
        item = _market_item("some-peg", "xpeg", 500, price=1.005, change=0.1)
        self.assertIsNone(market_to_candidate(item))
        item2 = _market_item("real-token", "real", 500, price=1.005, change=3.0)
        self.assertIsNotNone(market_to_candidate(item2))  # moves: not a peg

    def test_stablecoin_pool_screened_in_normalize(self):
        fx = pool_fixture(name="USDC / SOL")
        out = normalize({"data": [fx]}, {"data": []}, [])
        self.assertEqual(out, [])


# -- P1-5: leaderboard discipline ----------------------------------------------

class TestLeaderboards(unittest.TestCase):
    def _pair(self):
        clean = scored(pool_fixture(name="CLEAN / SOL"))
        hotfx = pool_fixture(name="TRAP / SOL", h24="900.0",
                             reserve="50000", vol_h24="3000000")
        trap = scored(hotfx)
        assert clean.flags == [] and trap.flags
        return clean, trap

    def test_brief_top_opportunities_excludes_flagged(self):
        clean, trap = self._pair()
        brief = render_brief([trap, clean], {"usd": 100.0, "change_24h": 1.0}, {},
                             now=datetime(2026, 12, 9, tzinfo=timezone.utc))
        top_section = brief.split("## Risk alerts")[0]
        self.assertIn("CLEAN / SOL", top_section)
        self.assertNotIn("TRAP / SOL", top_section.split("## Analyst notes")[0]
                         if "## Analyst notes" in top_section else top_section)
        self.assertIn("TRAP / SOL", brief.split("## Risk alerts")[1])
        self.assertIn("geckoterminal.com/solana/pools/", brief)  # clickable links

    def test_dashboard_top_board_excludes_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            now = datetime.now(timezone.utc)
            recs = []
            for name, score, flags in (("CLEAN / SOL", 55, []),
                                       ("TRAP / SOL", 59, ["OVERHEATED"])):
                recs.append({
                    "ts": now.isoformat(), "scan_id": "t1", "key": name,
                    "name": name, "source": "trending_pool",
                    "pool_address": "PoolX", "token_address": None,
                    "coin_id": None, "price_usd": 1.0, "sol_price_usd": 100.0,
                    "score": score, "breakdown": {}, "flags": flags,
                    "change_h24": 5.0, "volume_h24": 1000.0,
                    "liquidity_usd": 5000.0, "checks": None,
                })
            path = archive.snapshot_path(rt, now)
            with path.open("w", encoding="utf-8") as fh:
                for r in recs:
                    fh.write(json.dumps(r) + "\n")
            html_text = dashboard.render_dashboard(dashboard.build_dashboard_data(rt))
            top_board = html_text.split("Risk board")[0]
            self.assertIn("CLEAN / SOL", top_board)
            self.assertNotIn("TRAP / SOL", top_board)
            self.assertIn("TRAP / SOL", html_text.split("Risk board")[1])
            self.assertIn("not\nCoinGecko fields", html_text.replace("\n", " ")
                          .replace("  ", " ") if False else html_text)
            self.assertIn("CoinGecko", html_text)
            self.assertIn("GeckoTerminal", html_text)


# -- P1-7: report-card dedupe ----------------------------------------------------

class TestReportCardDedupe(unittest.TestCase):
    def _write_evals(self, rt, entries):
        path = reportcard.evaluations_path(rt)
        with path.open("w", encoding="utf-8") as fh:
            for e in entries:
                fh.write(json.dumps(e) + "\n")

    def _eval(self, ts, ret, sol_ret=0.0):
        return {"key": "PoolA", "name": "A / SOL", "snapshot_ts": ts,
                "horizon_h": 24, "evaluated_at": ts, "score": 50,
                "flagged": False, "flags": [], "price_then": 100.0,
                "status": "ok", "price_now": 100.0 + ret,
                "return_pct": ret, "sol_return_pct": sol_ret}

    def test_same_pool_same_day_counts_once(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            day = datetime.now(timezone.utc) - timedelta(hours=30)
            t1 = day.replace(hour=1).isoformat()
            t2 = day.replace(hour=9).isoformat()  # same UTC date
            self._write_evals(rt, [self._eval(t1, 10.0), self._eval(t2, 90.0)])
            hz = reportcard.build_report_data(rt)["horizons"]["24"]
            self.assertEqual(hz["unflagged"]["n_ok"], 1)
            self.assertEqual(hz["unflagged"]["mean_return_pct"], 10.0)  # earliest

    def test_sol_benchmark_uses_same_priced_sample(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            day = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()
            gone = self._eval(day, 0.0, sol_ret=50.0)
            gone.update({"key": "PoolGone", "status": "vanished",
                         "return_pct": None, "price_now": None})
            self._write_evals(rt, [self._eval(day, 10.0, sol_ret=2.0), gone])
            hz = reportcard.build_report_data(rt)["horizons"]["24"]
            # vanished entry's sol return (50) must NOT enter the benchmark
            self.assertEqual(hz["sol_mean_return_pct"], 2.0)


# -- P0-1: analyst layer ---------------------------------------------------------

class TestAnalystLayer(unittest.TestCase):
    def test_tool_registry_calls_local_functions(self):
        c = scored(pool_fixture())
        ctx = agent.ToolContext([c])
        out = agent.call_tool(ctx, "get_pool_metrics", {"key": c.key})
        self.assertEqual(out["name"], c.name)
        self.assertIn("source", out)
        self.assertIn("error", agent.call_tool(ctx, "nope", {}))

    def test_no_llm_config_means_template_mode(self):
        import os
        for var in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
            os.environ.pop(var, None)
        self.assertIsNone(agent.llm_config())
        c = scored(pool_fixture())
        with tempfile.TemporaryDirectory() as td:
            payload = agent.build_notes([c], Path(td), use_llm=True)
        self.assertEqual(payload["mode"], agent.MODE_TEMPLATE)
        self.assertTrue(payload["notes"])
        self.assertTrue(payload["notes"][0]["citations"])

    def test_external_notes_win(self):
        # v4: external notes must carry a FRESH generated_at to win.
        c = scored(pool_fixture())
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            (rt / "analyst_notes.json").write_text(json.dumps({
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "scan_id": "20261209T000000Z",
                "notes": [{"name": "X", "key": "k", "text": "External verdict.",
                           "citations": ["Solana RPC getAccountInfo"]}],
            }), encoding="utf-8")
            payload = agent.build_notes([c], rt, use_llm=False)
            self.assertEqual(payload["mode"], agent.MODE_EXTERNAL)
            self.assertEqual(payload["notes"][0]["text"], "External verdict.")
            self.assertEqual(payload["source_scan_id"], "20261209T000000Z")
            loaded = agent.load_notes(rt)
            self.assertEqual(loaded["mode"], agent.MODE_EXTERNAL)


# -- P0-1: demo mode runs the whole pipeline offline ------------------------------

class TestDemoMode(unittest.TestCase):
    def test_demo_scan_offline(self):
        import main as main_mod
        client = DemoClient()
        ranked, sol, errors, meta = main_mod.run_scan(client, demo=True)
        self.assertGreater(len(ranked), 10)
        self.assertEqual(errors, {})
        self.assertGreater(meta["checks"]["checked"], 0)
        checked = [c for c in ranked if c.checks]
        self.assertTrue(checked)  # recorded chain checks replayed
        brief = render_brief(ranked, sol, errors,
                             notes={"mode": agent.MODE_TEMPLATE,
                                    "generated_at": "demo", "notes": []})
        self.assertIn("Top opportunities (unflagged only)", brief)

    def test_total_failure_detection(self):
        import main as main_mod
        errs = {k: "boom" for k in main_mod.CORE_SOURCES}
        self.assertTrue(main_mod.total_failure([], errs))
        self.assertFalse(main_mod.total_failure([object()], errs))


# -- replay stale window -----------------------------------------------------------

class TestReplayStaleWindow(unittest.TestCase):
    def test_h1_window_start_staleness_capped_at_2h(self):
        self.assertLessEqual(replay.STALE_H1_START_HOURS, 2)
        # candles: dense until t-6h, then a gap, then at t
        t = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
        candles = []
        base = t - timedelta(hours=30)
        for i in range(25):  # t-30h .. t-6h hourly
            ts = (base + timedelta(hours=i)).timestamp()
            candles.append((int(ts), 100.0, 10.0))
        candles.append((int(t.timestamp()), 110.0, 10.0))
        candles.sort()
        # window start (t-1h) newest candle is 5h stale -> rejected at 2h cap
        self.assertIsNone(replay.pct_change(
            candles, t, 1, stale_start=replay.STALE_H1_START_HOURS))
        # ...but would have been (wrongly) accepted under the old 12h cap
        self.assertIsNotNone(replay.pct_change(
            candles, t, 1, stale_start=12))


if __name__ == "__main__":
    unittest.main()
