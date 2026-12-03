"""Unit tests for the scoring model and risk flags.

Pure stdlib unittest, no network, no API key: candidates are built from
fixture dicts shaped like the CoinGecko onchain pool payloads.
Run:  python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tailscout.model import pool_to_candidate  # noqa: E402
from tailscout.scoring import FLAG_SCORE_CAP, score_candidate  # noqa: E402


def pool_fixture(name="TEST / SOL", price="1.50", h1="2.0", h24="25.0",
                 vol_h24="400000", reserve="800000", age_days=3):
    created = datetime.now(timezone.utc) - timedelta(days=age_days)
    return {
        "attributes": {
            "name": name,
            "address": "PoolAddr1111111111111111111111111111111111",
            "base_token_price_usd": price,
            "price_change_percentage": {"m5": "0.5", "m15": "1.0", "m30": "1.5",
                                        "h1": h1, "h6": "8.0", "h24": h24},
            "volume_usd": {"h1": "20000", "h6": "120000", "h24": vol_h24},
            "reserve_in_usd": reserve,
            "pool_created_at": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "transactions": {"h24": {"buys": 900, "sells": 700}},
        },
        "relationships": {
            "base_token": {"data": {"id": "solana_TokenAddr111111111111111111111111111111111"}},
            "quote_token": {"data": {"id": "solana_So11111111111111111111111111111111111111112"}},
            "dex": {"data": {"id": "raydium"}},
        },
    }


def scored(fixture):
    c = pool_to_candidate(fixture, "trending_pool")
    assert c is not None
    return score_candidate(c)


class TestHealthyPool(unittest.TestCase):
    def test_healthy_pool_scores_high_no_flags(self):
        c = scored(pool_fixture())
        self.assertEqual(c.flags, [])
        # momentum 20*0.25+10*0.1=6 -> 5+1=6... components: h24 25% -> 5,
        # h1 2% -> 1; volume ratio 0.5 -> 6; liquidity $800k -> ~16; age 3d -> 20
        self.assertGreaterEqual(c.score, 45)
        self.assertEqual(c.score, sum(c.breakdown.values()))

    def test_breakdown_components_within_maxima(self):
        c = scored(pool_fixture())
        self.assertLessEqual(c.breakdown["momentum"], 30)
        self.assertLessEqual(c.breakdown["volume"], 25)
        self.assertLessEqual(c.breakdown["liquidity"], 25)
        self.assertLessEqual(c.breakdown["age"], 20)


class TestMoonshot(unittest.TestCase):
    def test_thin_liquidity_moonshot_flagged_and_capped(self):
        # +1600% in 24h on $83k of liquidity, 5h old: exciting and dangerous.
        c = scored(pool_fixture(h24="1639.3", vol_h24="2000000",
                                reserve="83003", age_days=0.2))
        codes = [code for code, _ in c.flags]
        self.assertIn("THIN_LIQUIDITY", codes)
        self.assertIn("OVERHEATED", codes)
        self.assertIn("HIGH_CHURN", codes)
        self.assertIn("BRAND_NEW", codes)
        self.assertLessEqual(c.score, FLAG_SCORE_CAP)
        # every flag must carry a plain-English reason
        for _code, reason in c.flags:
            self.assertTrue(len(reason) > 20)


class TestCrash(unittest.TestCase):
    def test_crashed_pool_flagged(self):
        c = scored(pool_fixture(h1="-15.0", h24="-72.5"))
        codes = [code for code, _ in c.flags]
        self.assertIn("CRASH", codes)
        self.assertLessEqual(c.score, FLAG_SCORE_CAP)
        self.assertEqual(c.breakdown["momentum"], 0)


class TestMomentumCap(unittest.TestCase):
    def test_absurd_move_cannot_max_momentum(self):
        c = scored(pool_fixture(h1="900.0", h24="5000.0", reserve="5000000",
                                vol_h24="5000000", age_days=10))
        self.assertEqual(c.breakdown["momentum"], 30)  # capped, not 30 * huge


if __name__ == "__main__":
    unittest.main()
