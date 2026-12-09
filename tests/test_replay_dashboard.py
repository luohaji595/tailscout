"""Tests for the replay backtest candle math and the dashboard renderer.

Candle fixtures are synthetic and exact, so every expected number is
computed by hand. The dashboard test runs on a fabricated runtime dir
and checks both the honest "accumulating" state and HTML escaping.
"""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tailscout import dashboard, replay  # noqa: E402

T0 = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)


def candles(prices: dict[int, float], vol: float = 1000.0):
    """Ascending (ts, close, volume) tuples; keys are hours before T0."""
    return sorted((int((T0 - timedelta(hours=h)).timestamp()), p, vol)
                  for h, p in prices.items())


class TestCandleMath(unittest.TestCase):
    def test_price_at_uses_newest_candle_at_or_before(self):
        cs = candles({0: 110.0, 1: 100.0, 2: 90.0})
        self.assertEqual(replay.price_at(cs, T0, 6), 110.0)
        self.assertEqual(replay.price_at(cs, T0 - timedelta(minutes=30), 6), 100.0)

    def test_price_at_rejects_stale(self):
        cs = candles({10: 100.0})  # newest candle is 10h before T0
        self.assertIsNone(replay.price_at(cs, T0, 6))

    def test_pct_change_exact(self):
        cs = candles({0: 150.0, 24: 100.0})
        self.assertAlmostEqual(replay.pct_change(cs, T0, 24), 50.0)

    def test_window_volume_sums_only_inside_window(self):
        cs = candles({0: 1.0, 1: 1.0, 25: 1.0}, vol=700.0)
        self.assertEqual(replay.window_volume(cs, T0, 24), 1400.0)

    def test_forward_return_exact(self):
        cs = candles({0: 100.0, -24: 80.0})  # -24h key = 24h AFTER T0
        self.assertAlmostEqual(replay.forward_return(cs, T0, 24), -20.0)

    def test_build_features_none_when_history_missing(self):
        self.assertIsNone(replay.build_features([], T0))
        stale = candles({30: 100.0, 54: 90.0})  # nothing fresh at T0
        self.assertIsNone(replay.build_features(stale, T0))

    def test_build_features_computes_windows(self):
        cs = candles({0: 120.0, 1: 100.0, 6: 100.0, 24: 100.0}, vol=500.0)
        feats = replay.build_features(cs, T0)
        self.assertIsNotNone(feats)
        self.assertAlmostEqual(feats["change_h24"], 20.0)
        self.assertAlmostEqual(feats["change_h1"], 20.0)
        # window is (T-24h, T]: candles at 0h, 1h, 6h count; the one
        # exactly at T-24h is the boundary and is excluded by design
        self.assertEqual(feats["volume_h24"], 500.0 * 3)


class TestDashboard(unittest.TestCase):
    def _runtime(self, td: str) -> Path:
        rt = Path(td)
        now = datetime.now(timezone.utc)
        rec = {
            "ts": now.isoformat(), "scan_id": "s1", "key": "PoolX",
            "name": "EVIL <script> / SOL", "source": "trending_pool",
            "pool_address": "PoolX", "token_address": None, "coin_id": None,
            "price_usd": 1.5, "sol_price_usd": 140.0, "score": 42,
            "breakdown": {}, "flags": ["THIN_LIQUIDITY"],
            "change_h24": -12.0, "volume_h24": 50000, "liquidity_usd": 20000,
        }
        (rt / "snapshots-20261209.jsonl").write_text(json.dumps(rec) + "\n",
                                                     encoding="utf-8")
        return rt

    def test_dashboard_shows_accumulating_and_escapes_names(self):
        with tempfile.TemporaryDirectory() as td:
            rt = self._runtime(td)
            path = dashboard.write_dashboard(rt)
            text = path.read_text(encoding="utf-8")
            self.assertIn("Accumulating evidence", text)
            self.assertIn("EVIL &lt;script&gt;", text)
            self.assertNotIn("<script> / SOL", text)
            self.assertIn("THIN_LIQUIDITY", text)
            self.assertTrue((rt / "dashboard.html").exists())


if __name__ == "__main__":
    unittest.main()
