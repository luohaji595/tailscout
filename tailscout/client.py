"""CoinGecko Pro API client (stdlib only).

The API key is read from the COINGECKO_API_KEY environment variable and is
never logged, printed, or written to disk by this module.

Endpoints used (all CoinGecko Pro, base https://pro-api.coingecko.com/api/v3):
  - GET /ping
  - GET /onchain/networks/solana/trending_pools
  - GET /onchain/networks/solana/new_pools
  - GET /coins/markets?category=solana-ecosystem
  - GET /simple/price?ids=solana
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

BASE_URL = "https://pro-api.coingecko.com/api/v3"
REQUEST_GAP_SECONDS = 1.2  # be polite to the API; Analyst plan is generous but shared
MAX_RETRIES = 3


class CoinGeckoError(Exception):
    """Raised when a request fails after all retries."""


class CoinGeckoClient:
    def __init__(self, api_key: str | None = None, timeout: int = 30):
        self.api_key = api_key or os.environ.get("COINGECKO_API_KEY", "")
        if not self.api_key:
            raise CoinGeckoError(
                "COINGECKO_API_KEY is not set. Export it first "
                "(see .env.example) — the key is never stored in the repo."
            )
        self.timeout = timeout
        self._last_call = 0.0

    # -- low level ---------------------------------------------------------

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_call
        if elapsed < REQUEST_GAP_SECONDS:
            time.sleep(REQUEST_GAP_SECONDS - elapsed)

    def get(self, path: str, params: dict | None = None):
        """GET with retry on 429 / 5xx (max MAX_RETRIES attempts)."""
        url = BASE_URL + path
        if params:
            qs = "&".join(f"{k}={v}" for k, v in params.items())
            url = f"{url}?{qs}"
        last_err: Exception | None = None
        for attempt in range(1, MAX_RETRIES + 1):
            self._throttle()
            req = urllib.request.Request(
                url,
                headers={
                    "x-cg-pro-api-key": self.api_key,
                    "accept": "application/json",
                    "user-agent": "tailscout/0.1 (hackathon research agent)",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    self._last_call = time.monotonic()
                    return json.load(resp)
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code == 429 or 500 <= e.code < 600:
                    time.sleep(2 * attempt)  # simple linear backoff
                    continue
                raise CoinGeckoError(f"GET {path} failed: HTTP {e.code}") from e
            except (urllib.error.URLError, TimeoutError) as e:
                last_err = e
                time.sleep(2 * attempt)
        raise CoinGeckoError(f"GET {path} failed after retries: {last_err}")

    # -- data sources ------------------------------------------------------
    # Each returns (payload, error_message). On failure the payload is an
    # empty default and the caller records the source as degraded instead
    # of crashing the whole scan.

    def trending_pools(self, page: int = 1):
        try:
            return self.get("/onchain/networks/solana/trending_pools", {"page": page}), None
        except CoinGeckoError as e:
            return {"data": []}, str(e)

    def new_pools(self, page: int = 1):
        try:
            return self.get("/onchain/networks/solana/new_pools", {"page": page}), None
        except CoinGeckoError as e:
            return {"data": []}, str(e)

    def solana_markets(self, per_page: int = 30):
        try:
            return self.get(
                "/coins/markets",
                {
                    "vs_currency": "usd",
                    "category": "solana-ecosystem",
                    "order": "volume_desc",
                    "per_page": per_page,
                    "page": 1,
                    "price_change_percentage": "24h",
                },
            ), None
        except CoinGeckoError as e:
            return [], str(e)

    def sol_price(self):
        try:
            data = self.get(
                "/simple/price",
                {"ids": "solana", "vs_currencies": "usd", "include_24hr_change": "true"},
            )
            sol = data.get("solana", {})
            return {"usd": sol.get("usd"), "change_24h": sol.get("usd_24h_change")}, None
        except CoinGeckoError as e:
            return {"usd": None, "change_24h": None}, str(e)
