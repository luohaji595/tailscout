"""Candidate model + normalization of raw CoinGecko payloads.

Two kinds of raw records are unified into `Candidate`:
  - onchain pools (trending / new) on the Solana network, and
  - Solana-ecosystem coins from /coins/markets.

Everything the scorer needs is pre-computed here (floats parsed from the
API's string fields, pool age in hours, volume/liquidity ratio) so the
scoring module stays pure and unit-testable without any API shapes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def _f(value) -> float | None:
    """Parse an API numeric (often a string) into float, or None."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


@dataclass
class Candidate:
    name: str
    source: str  # "trending_pool" | "new_pool" | "market"
    address: str | None = None  # pool address (pools) or None (markets)
    token_address: str | None = None
    coin_id: str | None = None  # CoinGecko coin id (markets only)
    price_usd: float | None = None
    change_h1: float | None = None  # percent
    change_h6: float | None = None  # percent
    change_h24: float | None = None  # percent
    volume_h1: float | None = None  # USD
    volume_h6: float | None = None  # USD
    volume_h24: float | None = None  # USD
    liquidity_usd: float | None = None  # pool reserve (pools only)
    market_cap_usd: float | None = None  # markets only
    created_at: datetime | None = None  # pool creation (pools only)
    buys_h1: int | None = None
    sells_h1: int | None = None
    buys_h24: int | None = None
    sells_h24: int | None = None
    score: int = 0
    breakdown: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)  # list of (code, reason)
    reasons: list = field(default_factory=list)

    @property
    def key(self) -> str:
        """Stable identity for dedupe/state: pool address beats name."""
        return self.address or self.token_address or self.coin_id or self.name

    @property
    def tx_h24(self) -> int | None:
        if self.buys_h24 is None and self.sells_h24 is None:
            return None
        return (self.buys_h24 or 0) + (self.sells_h24 or 0)

    @property
    def sell_share_h24(self) -> float | None:
        tx = self.tx_h24
        if not tx:
            return None
        return (self.sells_h24 or 0) / tx

    @property
    def age_hours(self) -> float | None:
        if self.created_at is None:
            return None
        return (datetime.now(timezone.utc) - self.created_at).total_seconds() / 3600.0

    @property
    def depth_usd(self) -> float | None:
        """Depth proxy: pool reserve when known, else market cap."""
        return self.liquidity_usd if self.liquidity_usd is not None else self.market_cap_usd

    @property
    def vol_liq_ratio(self) -> float | None:
        if self.volume_h24 is None or not self.liquidity_usd:
            return None
        return self.volume_h24 / self.liquidity_usd


def pool_to_candidate(item: dict, source: str) -> Candidate | None:
    attrs = item.get("attributes") or {}
    name = attrs.get("name")
    if not name:
        return None
    pcp = attrs.get("price_change_percentage") or {}
    vol = attrs.get("volume_usd") or {}
    txs = attrs.get("transactions") or {}
    tx_h24 = txs.get("h24") or {}
    tx_h1 = txs.get("h1") or {}
    rels = item.get("relationships") or {}
    base_token = ((rels.get("base_token") or {}).get("data") or {}).get("id", "")
    # relationship ids look like "solana_<token address>"
    token_address = base_token.split("_", 1)[1] if "_" in base_token else None
    return Candidate(
        name=name,
        source=source,
        address=attrs.get("address"),
        token_address=token_address,
        price_usd=_f(attrs.get("base_token_price_usd")),
        change_h1=_f(pcp.get("h1")),
        change_h6=_f(pcp.get("h6")),
        change_h24=_f(pcp.get("h24")),
        volume_h1=_f(vol.get("h1")),
        volume_h6=_f(vol.get("h6")),
        volume_h24=_f(vol.get("h24")),
        liquidity_usd=_f(attrs.get("reserve_in_usd")),
        created_at=_parse_ts(attrs.get("pool_created_at")),
        buys_h1=tx_h1.get("buys"),
        sells_h1=tx_h1.get("sells"),
        buys_h24=tx_h24.get("buys"),
        sells_h24=tx_h24.get("sells"),
    )


# Pegged/stable assets in the solana-ecosystem category (USDT, USDC, ...)
# would permanently occupy the top of a *long-tail opportunity* ranking
# on raw volume and market cap alone, so they are excluded by design.
STABLECOIN_SYMBOLS = {"USDT", "USDC", "USD1", "DAI", "USDS", "PYUSD", "FDUSD", "TUSD", "USDE"}


def market_to_candidate(item: dict) -> Candidate | None:
    name = item.get("name")
    symbol = (item.get("symbol") or "").upper()
    if not name or symbol in STABLECOIN_SYMBOLS:
        return None
    return Candidate(
        name=f"{name} ({symbol})" if symbol else name,
        source="market",
        coin_id=item.get("id"),
        price_usd=_f(item.get("current_price")),
        change_h24=_f(item.get("price_change_percentage_24h")),
        volume_h24=_f(item.get("total_volume")),
        market_cap_usd=_f(item.get("market_cap")),
    )


def normalize(trending: dict, new: dict, markets: list) -> list[Candidate]:
    """Merge all sources into one candidate list, deduped by pool/token."""
    out: dict[str, Candidate] = {}
    for item in (trending or {}).get("data", []) or []:
        c = pool_to_candidate(item, "trending_pool")
        if c:
            out[c.key] = c
    for item in (new or {}).get("data", []) or []:
        c = pool_to_candidate(item, "new_pool")
        if c and c.key not in out:
            out[c.key] = c
    for item in markets or []:
        c = market_to_candidate(item)
        if c and c.key not in out:
            out[c.key] = c
    return list(out.values())
