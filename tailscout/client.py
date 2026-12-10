"""CoinGecko Pro / Demo & keyless GeckoTerminal Public Onchain API client (stdlib only).

Supports three live data modes:
  1. CoinGecko Analyst Pro (COINGECKO_API_KEY -> pro-api.coingecko.com/api/v3)
  2. CoinGecko Demo key    (COINGECKO_DEMO_API_KEY -> api.coingecko.com/api/v3)
  3. Keyless Public Mode   (--public -> api.geckoterminal.com/api/v2)

The API key is read from environment or a repo-root `.env` file and is
never logged, printed, or written to disk by this module.
"""

from __future__ import annotations

import http.client
import json
import math
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from .envload import load_dotenv

BASE_URL = "https://pro-api.coingecko.com/api/v3"
DEMO_BASE_URL = "https://api.coingecko.com/api/v3"
GECKOTERMINAL_PUBLIC_URL = "https://api.geckoterminal.com/api/v2"
WSOL_MINT = "So11111111111111111111111111111111111111112"

REQUEST_GAP_SECONDS = 1.2
MAX_RETRIES = 3
MAX_RETRY_AFTER_SECONDS = 30.0


class CoinGeckoError(Exception):
    """Raised when a request fails after all retries."""


class CoinGeckoClient:
    def __init__(self, api_key: str | None = None, timeout: int | None = None,
                 public: bool = False):
        load_dotenv()
        self.timeout = (12 if public else 30) if timeout is None else timeout
        self._last_call = 0.0
        self._megafilter_unsupported = False
        self._saw_rate_limit = False
        self._rate_limit_hits = 0

        if public:
            self.mode = "public"
            self.api_key = ""
            self.base_url = GECKOTERMINAL_PUBLIC_URL
            self.request_gap = 0.55
            self.max_retry_after = 4.0
            return

        self.request_gap = REQUEST_GAP_SECONDS
        self.max_retry_after = MAX_RETRY_AFTER_SECONDS
        pro_key = api_key or os.environ.get("COINGECKO_API_KEY", "")
        demo_key = "" if api_key else os.environ.get("COINGECKO_DEMO_API_KEY", "")
        if pro_key:
            self.mode = "pro"
            self.api_key = pro_key
            self.base_url = BASE_URL
        elif demo_key:
            self.mode = "cg_demo"
            self.api_key = demo_key
            self.base_url = DEMO_BASE_URL
        else:
            raise CoinGeckoError(
                "COINGECKO_API_KEY is not set. Export it, put it in a "
                "repo-root .env file (see .env.example), use --public for "
                "keyless GeckoTerminal live data, or --demo for offline replay."
            )

    def _throttle(self) -> None:
        gap = min(REQUEST_GAP_SECONDS, self.request_gap) if self.mode == "public" else REQUEST_GAP_SECONDS
        elapsed = time.monotonic() - self._last_call
        if elapsed < gap:
            time.sleep(gap - elapsed)

    def _retry_wait(self, attempt: int, retry_after: str | None) -> None:
        if retry_after:
            try:
                wait = float(retry_after)
            except (TypeError, ValueError):
                wait = 2.0 * attempt
            time.sleep(min(max(wait, 0.5), self.max_retry_after))
        else:
            base = 1.5 if self.mode == "public" else 2.0
            time.sleep(min(base * attempt, self.max_retry_after))

    def _headers(self) -> dict[str, str]:
        headers = {
            "accept": "application/json",
            "user-agent": "tailscout/0.5 (hackathon research agent)",
        }
        if self.mode == "pro":
            headers["x-cg-pro-api-key"] = self.api_key
        elif self.mode == "cg_demo":
            headers["x-cg-demo-api-key"] = self.api_key
        return headers

    def _api_path(self, path: str) -> str:
        """Map `/onchain/...` CoinGecko paths onto GeckoTerminal v2 when in public mode."""
        if self.mode == "public" and path.startswith("/onchain"):
            return path[len("/onchain"):]
        return path

    def get(self, path: str, params: dict | None = None):
        url = self.base_url + self._api_path(path)
        if params:
            qs = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
            url = f"{url}?{qs}"
        last_err: Exception | None = None
        for attempt in range(1, MAX_RETRIES + 1):
            self._throttle()
            req = urllib.request.Request(url, headers=self._headers())
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.load(resp)
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code == 429:
                    self._saw_rate_limit = True
                    self._rate_limit_hits += 1
                if e.code == 429 or 500 <= e.code < 600:
                    if attempt < MAX_RETRIES:
                        ra = e.headers.get("Retry-After") if e.headers else None
                        self._retry_wait(attempt, ra)
                    continue
                raise CoinGeckoError(f"GET {path} failed: HTTP {e.code}") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError,
                    http.client.HTTPException, ssl.SSLError,
                    json.JSONDecodeError, UnicodeDecodeError) as e:
                last_err = e
                if attempt < MAX_RETRIES:
                    self._retry_wait(attempt, None)
            finally:
                self._last_call = time.monotonic()
        raise CoinGeckoError(f"GET {path} failed after retries: {last_err}")

    # -- data sources ------------------------------------------------------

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

    def trending_pools_multi(self, pages: tuple[int, ...] | None = None):
        """Aggregate multiple pages of trending pools for deeper long-tail coverage."""
        if pages is None:
            pages = (1,) if self.mode == "public" else (1, 2)
        merged: list[dict] = []
        last_err: str | None = None
        for pg in pages:
            payload, err = self.trending_pools(page=pg)
            rows = (payload or {}).get("data") or []
            if rows:
                merged.extend(rows)
            elif err and not merged:
                last_err = err
        return {"data": merged}, (None if merged else last_err)

    def new_pools_multi(self, pages: tuple[int, ...] | None = None):
        """Aggregate multiple pages of newly created Solana pools."""
        if pages is None:
            pages = (1,) if self.mode == "public" else (1, 2)
        merged: list[dict] = []
        last_err: str | None = None
        for pg in pages:
            payload, err = self.new_pools(page=pg)
            rows = (payload or {}).get("data") or []
            if rows:
                merged.extend(rows)
            elif err and not merged:
                last_err = err
        return {"data": merged}, (None if merged else last_err)

    def solana_markets(self, per_page: int = 250):
        if self.mode == "public":
            return [], None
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
        if self.mode == "public":
            try:
                data = self.get(f"/simple/networks/solana/token_price/{WSOL_MINT}")
                prices = ((data.get("data") or {}).get("attributes") or {}).get("token_prices") or {}
                raw = prices.get(WSOL_MINT)
                val = float(raw) if raw is not None else None
                if val is not None and not math.isfinite(val):
                    val = None
                return {"usd": val, "change_24h": None}, None
            except (CoinGeckoError, TypeError, ValueError) as e:
                return {"usd": None, "change_24h": None}, str(e)
        try:
            data = self.get(
                "/simple/price",
                {"ids": "solana", "vs_currencies": "usd", "include_24hr_change": "true"},
            )
            sol = data.get("solana", {})
            usd = sol.get("usd")
            chg = sol.get("usd_24h_change")
            return {
                "usd": float(usd) if usd is not None and math.isfinite(float(usd)) else None,
                "change_24h": float(chg) if chg is not None and math.isfinite(float(chg)) else None,
            }, None
        except (CoinGeckoError, TypeError, ValueError) as e:
            return {"usd": None, "change_24h": None}, str(e)

    def token_info(self, token_address: str):
        if not token_address:
            return None, "no token address"
        try:
            data = self.get(f"/onchain/networks/solana/tokens/{token_address}/info")
        except CoinGeckoError as e:
            return None, str(e)
        attrs = (data.get("data") or {}).get("attributes")
        return (attrs if isinstance(attrs, dict) else None), \
            (None if isinstance(attrs, dict) else "empty token info payload")

    def token_pools(self, token_address: str, page: int = 1):
        """Top DEX pools for a specific Solana token mint (powers `inspect`)."""
        if not token_address:
            return {"data": []}, "no token address"
        try:
            return self.get(
                f"/onchain/networks/solana/tokens/{token_address}/pools",
                {"page": page},
            ), None
        except CoinGeckoError as e:
            return {"data": []}, str(e)

    def token_top_holders(self, token_address: str):
        if not token_address:
            return None, "no token address"
        if self.mode == "public":
            return None, "top_holders requires Pro key (using Solana RPC)"
        try:
            data = self.get(f"/onchain/networks/solana/tokens/{token_address}/top_holders")
        except CoinGeckoError as e:
            return None, str(e)
        holders = data.get("data")
        return (holders if isinstance(holders, list) else None), \
            (None if isinstance(holders, list) else "empty top_holders payload")

    def megafilter_pools(self):
        if self.mode == "public" or self._megafilter_unsupported:
            return {"data": []}, "megafilter skipped (not enabled on this plan/mode)"
        try:
            return self.get(
                "/onchain/networks/solana/pools/megafilter",
                {"checks[0]": "good_gt_score", "page": 1},
            ), None
        except CoinGeckoError as e:
            if "HTTP 404" in str(e) or "HTTP 403" in str(e):
                self._megafilter_unsupported = True
            return {"data": []}, str(e)

    def pool_ohlcv(self, pool_address: str, limit: int = 200):
        """1h OHLCV candles for a Solana pool."""
        if not pool_address:
            return [], "no pool address"
        try:
            data = self.get(
                f"/onchain/networks/solana/pools/{pool_address}/ohlcv/hour",
                {"aggregate": 1, "limit": limit},
            )
        except CoinGeckoError as e:
            return [], str(e)
        rows = ((data.get("data") or {}).get("attributes") or {}).get("ohlcv_list")
        return (rows if isinstance(rows, list) else []), None

    def pools_multi(self, addresses: list[str]):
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
                        val = float(price)
                        if math.isfinite(val):
                            out[addr] = val
                    except (TypeError, ValueError):
                        pass
        return out, None

    def simple_prices(self, coin_ids: list[str]):
        if not coin_ids:
            return {}, None
        if self.mode == "public":
            return {}, "simple_prices requires CoinGecko API key"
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
                    val = float(payload["usd"])
                    if math.isfinite(val):
                        out[cid] = val
                except (TypeError, ValueError):
                    pass
        return out, None
