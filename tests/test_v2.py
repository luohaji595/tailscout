"""v2 tests: deepened risk flags, snapshot archive, report-card engine.

No network, no API key: the report card is exercised against a fake
client, and honesty rules (vanished != invented loss, failed batch !=
vanished, no matured samples -> "accumulating", never a number) are
tested as first-class behaviour.
"""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_scoring import pool_fixture, scored  # noqa: E402
from tailscout import archive, reportcard  # noqa: E402


def mutated(**changes):
    """pool_fixture with raw attribute overrides, e.g.
    mutated(**{'volume_usd.h1': '900000', 'transactions.h24.buys': 200})."""
    fx = pool_fixture()
    attrs = fx["attributes"]
    for dotted, value in changes.items():
        parts = dotted.split(".")
        node = attrs
        for p in parts[:-1]:
            node = node[p]
        node[parts[-1]] = value
    return fx


def codes(c):
    return [code for code, _ in c.flags]


class TestNewFlags(unittest.TestCase):
    def test_healthy_pool_has_no_v2_flags(self):
        c = scored(pool_fixture())
        for code in ("MOMENTUM_DIVERGENCE", "HOURLY_CHURN", "SELL_PRESSURE", "TX_FRENZY"):
            self.assertNotIn(code, codes(c))

    def test_momentum_divergence_spike_on_flat_day(self):
        c = scored(mutated(**{"price_change_percentage.h1": "40.0",
                              "price_change_percentage.h24": "3.0"}))
        self.assertIn("MOMENTUM_DIVERGENCE", codes(c))

    def test_momentum_divergence_rollover(self):
        c = scored(mutated(**{"price_change_percentage.h1": "-30.0",
                              "price_change_percentage.h24": "40.0"}))
        self.assertIn("MOMENTUM_DIVERGENCE", codes(c))

    def test_no_divergence_when_trend_is_consistent(self):
        c = scored(mutated(**{"price_change_percentage.h1": "10.0",
                              "price_change_percentage.h24": "60.0"}))
        self.assertNotIn("MOMENTUM_DIVERGENCE", codes(c))

    def test_hourly_churn(self):
        c = scored(mutated(**{"volume_usd.h1": "900000"}))  # reserve is $800k
        self.assertIn("HOURLY_CHURN", codes(c))

    def test_sell_pressure(self):
        c = scored(mutated(**{"transactions.h24.buys": 200,
                              "transactions.h24.sells": 800}))
        self.assertIn("SELL_PRESSURE", codes(c))

    def test_sell_pressure_ignored_when_tx_count_tiny(self):
        c = scored(mutated(**{"transactions.h24.buys": 2,
                              "transactions.h24.sells": 8}))
        self.assertNotIn("SELL_PRESSURE", codes(c))

    def test_tx_frenzy_on_newborn_pool(self):
        fx = pool_fixture(age_days=0.05)  # ~1.2h old
        fx["attributes"]["transactions"]["h24"] = {"buys": 2600, "sells": 2400}
        c = scored(fx)
        self.assertIn("TX_FRENZY", codes(c))

    def test_every_v2_flag_has_plain_english_reason(self):
        c = scored(mutated(**{"price_change_percentage.h1": "40.0",
                              "price_change_percentage.h24": "3.0",
                              "volume_usd.h1": "900000",
                              "transactions.h24.buys": 200,
                              "transactions.h24.sells": 800}))
        for _code, reason in c.flags:
            self.assertTrue(len(reason) > 20)


class TestArchive(unittest.TestCase):
    def test_append_and_load_roundtrip(self):
        c = scored(pool_fixture())
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
            path = archive.append_snapshot(rt, [c], {"usd": 140.0}, now=now)
            self.assertTrue(path.exists())
            records = archive.load_snapshots(rt)
            self.assertEqual(len(records), 1)
            rec = records[0]
            self.assertEqual(rec["key"], c.key)
            self.assertEqual(rec["sol_price_usd"], 140.0)
            self.assertEqual(rec["score"], c.score)
            self.assertIn("momentum", rec["breakdown"])
            self.assertIsInstance(rec["flags"], list)


class FakeClient:
    """Prices dicts keyed by pool address / coin id; can simulate failure."""

    def __init__(self, pool_prices=None, coin_prices=None, sol=150.0, fail_pools=False):
        self.pool_prices = pool_prices or {}
        self.coin_prices = coin_prices or {}
        self.sol = sol
        self.fail_pools = fail_pools

    def pools_multi(self, addresses):
        if self.fail_pools:
            return {}, "simulated outage"
        return {a: self.pool_prices[a] for a in addresses if a in self.pool_prices}, None

    def simple_prices(self, ids):
        return {i: self.coin_prices[i] for i in ids if i in self.coin_prices}, None

    def sol_price(self):
        return {"usd": self.sol, "change_24h": 0.0}, None


def write_snapshot(rt: Path, **over):
    now = datetime.now(timezone.utc)
    rec = {
        "ts": (now - timedelta(hours=25)).isoformat(),
        "scan_id": "test",
        "key": "PoolA",
        "name": "AAA / SOL",
        "source": "trending_pool",
        "pool_address": "PoolA",
        "token_address": None,
        "coin_id": None,
        "price_usd": 100.0,
        "sol_price_usd": 100.0,
        "score": 80,
        "breakdown": {"momentum": 20, "volume": 20, "liquidity": 20, "age": 20},
        "flags": [],
    }
    rec.update(over)
    path = archive.snapshot_path(rt, now)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


class TestReportCard(unittest.TestCase):
    def test_flagged_fell_unflagged_rose_and_sol_excess(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            write_snapshot(rt, key="PoolA", pool_address="PoolA",
                           price_usd=100.0, score=80, flags=[])
            write_snapshot(rt, key="PoolB", pool_address="PoolB",
                           price_usd=100.0, score=40, flags=["THIN_LIQUIDITY"])
            client = FakeClient(pool_prices={"PoolA": 150.0, "PoolB": 50.0}, sol=100.0)
            counts = reportcard.run_due_evaluations(client, rt)
            self.assertEqual(counts["evaluated"], 2)
            data = reportcard.build_report_data(rt)
            hz = data["horizons"]["24"]
            self.assertEqual(hz["unflagged"]["mean_return_pct"], 50.0)
            self.assertEqual(hz["flagged"]["mean_return_pct"], -50.0)
            self.assertEqual(hz["flagged"]["pct_down"], 100.0)  # hit rate
            # SOL flat (100 -> 100), so high-score excess = its own +50
            self.assertEqual(hz["high_score"]["excess_vs_sol_pct"], 50.0)
            md = reportcard.render_report(data)
            self.assertIn("Flag hit rate: 100%", md)

    def test_vanished_flagged_counts_as_hit_unflagged_excluded(self):
        # v3 policy (P1-7): a FLAGGED pool that vanishes is the outcome
        # the flag predicted — it enters the flagged cohort at -100%
        # and counts toward the hit rate, with n_vanished still
        # disclosed. A vanished UNFLAGGED pool stays excluded from
        # averages (disclosed only). This test replaces the v2 test of
        # the opposite policy, which the v3 spec explicitly reverses.
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            write_snapshot(rt, key="PoolGone", pool_address="PoolGone",
                           flags=["BRAND_NEW"])
            write_snapshot(rt, key="PoolGoneClean", pool_address="PoolGoneClean",
                           flags=[])
            client = FakeClient(pool_prices={}, sol=100.0)  # API returns nothing
            counts = reportcard.run_due_evaluations(client, rt)
            self.assertEqual(counts["vanished"], 2)
            self.assertEqual(counts["evaluated"], 0)
            hz = reportcard.build_report_data(rt)["horizons"]["24"]
            self.assertEqual(hz["flagged"]["n_vanished"], 1)
            self.assertEqual(hz["flagged"]["mean_return_pct"], -100.0)
            self.assertEqual(hz["flagged"]["pct_down"], 100.0)
            self.assertEqual(hz["unflagged"]["n_vanished"], 1)
            self.assertIsNone(hz["unflagged"]["mean_return_pct"])

    def test_failed_batch_is_skipped_not_vanished(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            write_snapshot(rt)
            client = FakeClient(fail_pools=True)
            counts = reportcard.run_due_evaluations(client, rt)
            self.assertEqual(counts["skipped"], 1)
            self.assertEqual(counts["vanished"], 0)
            self.assertEqual(reportcard.load_evaluations(rt), [])

    def test_evaluations_are_deduped(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            write_snapshot(rt)
            client = FakeClient(pool_prices={"PoolA": 110.0}, sol=100.0)
            reportcard.run_due_evaluations(client, rt)
            counts2 = reportcard.run_due_evaluations(client, rt)
            self.assertEqual(counts2["evaluated"], 0)
            self.assertEqual(len(reportcard.load_evaluations(rt)), 1)

    def test_immature_snapshot_reports_accumulating(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            now = datetime.now(timezone.utc)
            rec = write_snapshot(rt, ts=now.isoformat())  # just taken
            counts = reportcard.run_due_evaluations(
                FakeClient(pool_prices={"PoolA": 110.0}), rt)
            self.assertEqual(counts["evaluated"], 0)
            md = reportcard.render_report(reportcard.build_report_data(rt))
            self.assertIn("Accumulating", md)


if __name__ == "__main__":
    unittest.main()
