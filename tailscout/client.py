"""CoinGecko Pro API client (stdlib only).

The API key is read from the COINGECKO_API_KEY environment variable
(a repo-root `.env` file is auto-loaded as a fallback — see envload)
and is never logged, printed, or written to disk by this module.

Endpoints used (all CoinGecko Pro, base https://pro-api.coingecko.com/api/v3):
  - GET /ping
  - GET /onchain/networks/solana/trending_pools
  - GET /onchain/networks/solana/new_pools
  - GET /coins/markets?category=solana-ecosystem
  - GET /simple/price?ids=solana
  - GET /onchain/networks/solana/pools/multi/{addresses}   (re-pricing)
  - GET /onchain/networks/solana/tokens/{address}/info     (v3 chain data)
  - GET /onchain/networks/solana/tokens/{address}/top_holders (v3)
"""

from __future__ import annotations

import http.client
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from .envload import load_dotenv

BASE_URL = "https://pro-api.coingecko.com/api/v3"
REQUEST_GAP_SECONDS = 1.2  # be polite to the API; Analyst plan is generous but shared
MAX_RETRIES = 3
MAX_RETRY_AFTER_SECONDS = 30.0  # cap server-provided 429 waits


class CoinGeckoError(Exception):
    """Raised when a request fails after all retries."""


class CoinGeckoClient:
    def __init__(self, api_key: str | None = None, timeout: int = 30):
        load_dotenv()
        self.api_key = api_key or os.environ.get("COINGECKO_API_KEY", "")
        if not self.api_key:
            raise CoinGeckoError(
                "COINGECKO_API_KEY is not set. Export it or put it in a "
                "repo-root .env file (see .env.example) — the key is "
                "never stored in the repo."
            )
        self.timeout = timeout
        self._last_call = 0.0

    # -- low level ---------------------------------------------------------

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_call
        if elapsed < REQUEST_GAP_SECONDS:
            time.sleep(REQUEST_GAP_SECONDS - elapsed)

    def _retry_wait(self, attempt: int, retry_after: str | None) -> None:
        """Wait before the NEXT attempt. Never called after the final
        attempt, so a doomed request does not end with a pointless sleep."""
        if retry_after:
            try:
                wait = float(retry_after)
            except (TypeError, ValueError):
                wait = 2.0 * attempt
            time.sleep(min(max(wait, 0.5), MAX_RETRY_AFTER_SECONDS))
        else:
            time.sleep(2 * attempt)  # simple linear backoff

    def get(self, path: str, params: dict | None = None):
        """GET with retry on 429 / 5xx (max MAX_RETRIES attempts).
        Query parameters are percent-encoded; malformed JSON, truncated
        bodies and TLS errors count as failures and are retried, then
        raised as CoinGeckoError — never silently swallowed."""
        url = BASE_URL + path
        if params:
            qs = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
            url = f"{url}?{qs}"
        last_err: Exception | None = None
        for attempt in range(1, MAX_RETRIES + 1):
            self._throttle()
            req = urllib.request.Request(
                url,
                headers={
                    "x-cg-pro-api-key": self.api_key,
                    "accept": "application/json",
                    "user-agent": "tailscout/0.3 (hackathon research agent)",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    self._last_call = time.monotonic()
                    return json.load(resp)
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code == 429 or 500 <= e.code < 600:
                    if attempt < MAX_RETRIES:
                        ra = e.headers.get("Retry-After") if e.headers else None
                        self._retry_wait(attempt, ra)
                    continue
                raise CoinGeckoError(f"GET {path} failed: HTTP {e.code}") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError,
                    http.client.HTTPException, ssl.SSLError,
                    json.JSONDecodeError, UnicodeDecodeError) as e:
                # URLError covers IncompleteRead via HTTPException? No —
                # IncompleteRead IS an HTTPException subclass; both listed.
                last_err = e
                if attempt < MAX_RETRIES:
                    self._retry_wait(attempt, None)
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

    def solana_markets(self, per_page: int = 250):
        """Solana-ecosystem listed coins. v3 fetches a wide page and lets
        the model layer cut it down to the actual long tail — the top 30
        by volume are blue chips, not long-tail candidates."""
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

    # -- v3: token-level chain data -----------------------------------------
    # CoinGecko's token info carries GT score and holder statistics the
    # pool payload lacks. Failures degrade to (None, error) — the caller
    # records "unavailable", never invents values.

    def token_info(self, token_address: str):
        """GET /onchain/networks/solana/tokens/{addr}/info ->
        (attributes dict, error)."""
        if not token_address:
            return None, "no token address"
        try:
            data = self.get(f"/onchain/networks/solana/tokens/{token_address}/info")
        except CoinGeckoError as e:
            return None, str(e)
        attrs = (data.get("data") or {}).get("attributes")
        return (attrs if isinstance(attrs, dict) else None), \
            (None if isinstance(attrs, dict) else "empty token info payload")

    def token_top_holders(self, token_address: str):
        """GET /onchain/networks/solana/tokens/{addr}/top_holders ->
        (list of holder dicts, error)."""
        if not token_address:
            return None, "no token address"
        try:
            data = self.get(f"/onchain/networks/solana/tokens/{token_address}/top_holders")
        except CoinGeckoError as e:
            return None, str(e)
        holders = data.get("data")
        return (holders if isinstance(holders, list) else None), \
            (None if isinstance(holders, list) else "empty top_holders payload")

    def megafilter_pools(self):
        """Probe the onchain megafilter endpoint (good-GT-score pools).
        Returns (payload, error); a 4xx here simply means the Analyst
        plan does not expose it, and the caller falls back to the
        trending/new sources."""
        try:
            return self.get(
                "/onchain/networks/solana/pools/megafilter",
                {"checks[0]": "good_gt_score", "page": 1},
            ), None
        except CoinGeckoError as e:
            return {"data": []}, str(e)

    # -- re-pricing (report card) ------------------------------------------
    # The report card re-prices old snapshot entries in batches so a full
    # evaluation round costs a handful of requests, not one per pool.

    def pools_multi(self, addresses: list[str]):
        """Current data for pools, chunked at the API's 30-per-request
        limit (v2 silently truncated beyond 30 — fixed). Returns
        ({pool_address: base_token_price_usd}, error). Pools the API no
        longer returns are absent from the dict — the caller treats
        absence as 'vanished', never as a price. If ANY chunk fails, the
        whole call reports an error so no chunk is misread as vanished."""
        if not addresses:
            return {}, None
        out = {}
        for i in range(0, len(addresses), 30):
            batch = addresses[i:i + 30]
            joined = ",".join(batch)
            try:
                data = self.get(f"/onchain/networks/solana/pools/multi/{joined}")
            except CoinGeckoError as e:
                return {}, str(e)
            for item in data.get("data", []) or []:
                attrs = item.get("attributes") or {}
                addr = attrs.get("address")
                price = attrs.get("base_token_price_usd")
                if addr and price is not None:
                    try:
                        out[addr] = float(price)
                    except (TypeError, ValueError):
                        pass
        return out, None

    def simple_prices(self, coin_ids: list[str]):
        """Current USD prices for many coins in ONE request.
        Returns ({coin_id: price_usd}, error)."""
        if not coin_ids:
            return {}, None
        try:
            data = self.get(
                "/simple/price",
                {"ids": ",".join(coin_ids), "vs_currencies": "usd"},
            )
        except CoinGeckoError as e:
            return {}, str(e)
        out = {}
        for cid, payload in (data or {}).items():
            if isinstance(payload, dict) and payload.get("usd") is not None:
                try:
                    out[cid] = float(payload["usd"])
                except (TypeError, ValueError):
                    pass
        return out, None
