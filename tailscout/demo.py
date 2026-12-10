"""Offline demo mode (v3) — the full pipeline, zero keys, zero network.

Reviewers without a CoinGecko Analyst key (or a Solana RPC they trust)
can run the ENTIRE flow — scan, score, on-chain checks, brief,
dashboard — against payloads recorded from the live API on
2026-12-09 (tailscout/demo_fixture.json). Everything is labelled
demo/recorded wherever it surfaces; nothing here pretends to be live.

DemoClient mirrors the CoinGeckoClient surface the pipeline uses.
Re-pricing calls (pools_multi / simple_prices) answer with the SAME
recorded prices, so a demo report-card round honestly evaluates to
0% moves rather than inventing an outcome.
"""

from __future__ import annotations

import json
from pathlib import Path

FIXTURE_PATH = Path(__file__).resolve().parent / "demo_fixture.json"


def load_fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


class DemoClient:
    """Drop-in replacement for CoinGeckoClient backed by the fixture."""

    def __init__(self, fixture: dict | None = None):
        self.fixture = fixture or load_fixture()

    # -- scan sources ---------------------------------------------------
    def trending_pools(self, page: int = 1):
        return self.fixture["trending_pools"], None

    def new_pools(self, page: int = 1):
        return self.fixture["new_pools"], None

    def solana_markets(self, per_page: int = 250):
        return self.fixture["markets"], None

    def sol_price(self):
        return self.fixture["sol_price"], None

    def megafilter_pools(self):
        return {"data": []}, "megafilter not part of the recorded fixture"

    # -- token-level data -------------------------------------------------
    def token_info(self, token_address: str):
        attrs = self.fixture.get("token_info", {}).get(token_address)
        if attrs is None:
            return None, "not in recorded fixture (demo mode)"
        return attrs, None

    def token_top_holders(self, token_address: str):
        holders = self.fixture.get("top_holders", {}).get(token_address)
        if holders is None:
            return None, "not in recorded fixture (demo mode)"
        return holders, None

    # -- re-pricing -------------------------------------------------------
    def pools_multi(self, addresses: list[str]):
        prices = {}
        for payload in (self.fixture["trending_pools"],
                        self.fixture["new_pools"]):
            for item in payload.get("data") or []:
                attrs = item.get("attributes") or {}
                addr, price = attrs.get("address"), attrs.get("base_token_price_usd")
                if addr in addresses and price is not None:
                    try:
                        prices[addr] = float(price)
                    except (TypeError, ValueError):
                        pass
        return prices, None

    def simple_prices(self, coin_ids: list[str]):
        out = {}
        for item in self.fixture["markets"]:
            if item.get("id") in coin_ids and item.get("current_price") is not None:
                out[item["id"]] = float(item["current_price"])
        return out, None

    def get(self, path: str, params: dict | None = None):
        raise RuntimeError(f"demo mode: raw GET {path} is not recorded")


def demo_mint_checks(fixture: dict | None = None):
    """Return a mint_checks_fn replaying the recorded on-chain results."""
    fixture = fixture or load_fixture()
    recorded = fixture.get("mint_checks", {})

    def _fn(token_address: str) -> dict:
        checks = recorded.get(token_address)
        if checks is None:
            return {"errors": ["not in recorded fixture (demo mode)"]}
        return dict(checks)

    return _fn
