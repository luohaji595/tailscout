"""Candidate model + normalization of raw CoinGecko / GeckoTerminal payloads.

Two kinds of raw records are unified into `Candidate`:
  - onchain pools (trending / new / megafilter) on the Solana network, and
  - Solana-ecosystem coins from /coins/markets, CUT DOWN to the long
    tail (see market_to_candidate): blue chips, pegged assets, tokenized
    equities/ETFs, LSTs, and bridged wrappers are excluded by published rules.

Everything the scorer needs is pre-computed here (floats parsed from
the API's string fields, pool age in hours, volume/liquidity ratio) so
the scoring module stays pure and unit-testable without any API shapes.

Data hygiene: every numeric goes through `_f`, which rejects NaN
and infinities — a NaN must never flow into comparisons, where it would
silently disable every risk check while saturating the score clamps.
Transaction counts are coerced to numbers, and timestamps without a
timezone are read as UTC instead of crashing against aware datetimes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone


def _f(value) -> float | None:
    """Parse an API numeric (often a string) into a FINITE float, or None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _i(value) -> int | None:
    """Coerce a transaction count (int, float, or numeric string)."""
    out = _f(value)
    return int(out) if out is not None else None


def _parse_ts(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp and normalize naive values to UTC."""
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


parse_ts = _parse_ts


@dataclass
class Candidate:
    name: str
    source: str  # "trending_pool" | "new_pool" | "megafilter_pool" | "market"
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
    market_cap_rank: int | None = None  # markets only
    created_at: datetime | None = None  # pool creation (pools only)
    buys_h1: int | None = None
    sells_h1: int | None = None
    buys_h24: int | None = None
    sells_h24: int | None = None
    checks: dict = field(default_factory=dict)
    score: int = 0
    raw_score: int = 0
    breakdown: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)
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
        buys_h1=_i(tx_h1.get("buys")),
        sells_h1=_i(tx_h1.get("sells")),
        buys_h24=_i(tx_h24.get("buys")),
        sells_h24=_i(tx_h24.get("sells")),
    )


# --- long-tail universe rules ----------------------------------------------

STABLECOIN_SYMBOLS = {
    "USDT", "USDC", "USD1", "DAI", "USDS", "PYUSD", "FDUSD", "TUSD",
    "USDE", "USDG", "USDP", "GUSD", "LUSD", "FRAX", "USDD", "SUSD",
    "SOFID", "USDJ", "VAI", "OUSD", "MIM", "USTC", "USDY", "USDL",
    "EURCV", "EURC", "EURS", "EUROC", "AGEUR",
    "WETH", "WBTC", "CBBTC", "WSOL", "TBTC", "LBTC", "XBTC", "SOLVBTC",
}

BLUECHIP_SYMBOLS = {
    "SOL", "BTC", "ETH", "AAVE", "LINK", "UNI", "ATOM", "NEAR", "APT",
    "ARB", "OP", "INJ", "SUI", "LTC", "XRP", "DOGE", "ADA", "MATIC",
    "AVAX", "BNB", "TRX", "TON", "SHIB", "DOT", "PEPE", "ZEC",
}

BLUECHIP_IDS = {
    "solana", "bitcoin", "ethereum", "wrapped-bitcoin", "coinbase-wrapped-btc",
    "aave", "chainlink", "uniswap", "cosmos", "near", "aptos", "arbitrum",
    "optimism", "injective-protocol", "sui", "litecoin", "ripple", "dogecoin",
    "cardano", "matic-network", "wrapped-solana", "zcash",
}

LONGTAIL_MIN_RANK = 100
LONGTAIL_MAX_MCAP_USD = 1_000_000_000

BLOCKED_SYMBOLS = {
    # tokenized stocks / ETFs / RWA wrappers / commodities
    "HOODX", "COINX", "TSLAX", "NVDAX", "AAPLX", "MSFTX", "METAX",
    "AMZNX", "GOOGLX", "SPCX", "MU", "PREOPAI",
    "TSLAON", "NVDAON", "AAPLON", "MSFTON", "SPYON", "QQQON", "FXION",
    "GLDON", "SLVON", "COINON", "MSTRON", "PLTRON", "METAON", "AMZNON",
    "GOOGLON", "XAUT", "XAUT0", "PAXG", "GLDX",
    # yield-bearing stablecoins
    "SUSDE", "REUSD", "SYRUPUSDC",
    # liquid-staking tokens
    "JITOSOL", "MSOL", "BNSOL", "BBSOL", "JUPSOL", "JSOL", "INF", "BSOL",
    # exchange-collapse zombie
    "FTT",
}

BLOCKED_IDS = {
    "tesla-xstock", "coinbase-xstock", "robinhood-xstock",
    "nvidia-xstock", "tesla-ondo-tokenized-stock",
    "tether-gold-tokens", "pax-gold",
    "ethena-staked-usde", "jito-staked-sol", "marinade-staked-sol",
    "binance-staked-sol", "bybit-staked-sol", "jupiter-staked-sol",
    "ftx-token",
}

LST_SYMBOLS = {"JITOSOL", "MSOL", "BNSOL", "BBSOL", "JUPSOL", "JSOL", "INF", "BSOL"}

PEG_PRICE_LO, PEG_PRICE_HI = 0.97, 1.03
PEG_MAX_MOVE_PCT = 0.5


def _looks_blocked(name: str, symbol: str, coin_id: str,
                   price: float | None) -> bool:
    """Screen out tokenized stocks, ETFs, pre-IPOs, commodities, LSTs, and bridged majors."""
    lname = (name or "").lower()
    lcid = (coin_id or "").lower()
    sym = (symbol or "").upper()
    if sym in BLOCKED_SYMBOLS or lcid in BLOCKED_IDS or sym in LST_SYMBOLS:
        return True
    blocked_terms = (
        "xstock", "tokenized stock", "ondo tokenized", "tokenized etf",
        "pre-ipo", "backpack securities", "bridged ", "wormhole bridged",
        "omnibridge", "portal bridged", "allbridge",
        "tether gold", "pax gold", "staked sol",
    )
    if any(term in lname for term in blocked_terms):
        return True
    if "(etf)" in lname or " etf " in lname or lname.endswith(" etf"):
        return True
    if lname.endswith(" staked solana"):
        return True
    if lcid.endswith("-xstock") or "-ondo-tokenized" in lcid or "bridged-" in lcid:
        return True
    if "USD" in sym and price is not None and not (PEG_PRICE_LO <= price <= PEG_PRICE_HI):
        return True
    if "staked" in lname and "usd" in lname:
        return True
    return False


def _looks_pegged(price: float | None, change_h24: float | None) -> bool:
    if price is None or change_h24 is None:
        return False
    return PEG_PRICE_LO <= price <= PEG_PRICE_HI and abs(change_h24) <= PEG_MAX_MOVE_PCT


def _pool_base_symbol(name: str) -> str:
    return (name.split("/")[0] or "").strip().upper()


def _is_pool_blocked(c: Candidate) -> bool:
    parts = [p.strip().upper() for p in (c.name or "").split("/") if p.strip()]
    base_sym = parts[0] if parts else _pool_base_symbol(c.name)
    if base_sym in STABLECOIN_SYMBOLS or base_sym in BLOCKED_SYMBOLS or base_sym in BLUECHIP_SYMBOLS:
        return True
    if _looks_blocked(c.name, base_sym, "", c.price_usd):
        return True
    for quote_sym in parts[1:]:
        if quote_sym in BLOCKED_SYMBOLS or quote_sym in LST_SYMBOLS:
            return True
        if _looks_blocked(quote_sym, quote_sym, "", None):
            return True
    return False


def market_to_candidate(item: dict) -> Candidate | None:
    name = item.get("name")
    symbol = (item.get("symbol") or "").upper()
    if not name:
        return None
    if symbol in STABLECOIN_SYMBOLS or symbol in BLUECHIP_SYMBOLS:
        return None
    if (item.get("id") or "") in BLUECHIP_IDS:
        return None
    price = _f(item.get("current_price"))
    change = _f(item.get("price_change_percentage_24h"))
    if _looks_blocked(name, symbol, item.get("id") or "", price):
        return None
    if _looks_pegged(price, change):
        return None
    rank = item.get("market_cap_rank")
    rank = int(rank) if isinstance(rank, (int, float)) else None
    mcap = _f(item.get("market_cap"))
    if mcap is not None and mcap <= 0:
        return None
    if rank is not None:
        if rank <= LONGTAIL_MIN_RANK:
            return None
    elif mcap is not None and mcap >= LONGTAIL_MAX_MCAP_USD:
        return None
    return Candidate(
        name=f"{name} ({symbol})" if symbol else name,
        source="market",
        coin_id=item.get("id"),
        price_usd=price,
        change_h24=change,
        volume_h24=_f(item.get("total_volume")),
        market_cap_usd=mcap,
        market_cap_rank=rank,
    )


def _same_asset_as_pool(market_cand: Candidate, pool_cands: list[Candidate]) -> bool:
    """Avoid showing a listed coin duplicate when its Solana DEX pool is already scanned."""
    sym = ""
    if "(" in market_cand.name and market_cand.name.endswith(")"):
        sym = market_cand.name.rsplit("(", 1)[-1][:-1].strip().upper()
    if not sym:
        return False
    for p in pool_cands:
        if _pool_base_symbol(p.name) != sym:
            continue
        if p.price_usd and market_cand.price_usd:
            rel = abs(p.price_usd - market_cand.price_usd) / max(p.price_usd, 1e-12)
            if rel <= 0.15:
                return True
        else:
            return True
    return False


def normalize(trending: dict, new: dict, markets: list,
              megafilter: dict | None = None) -> list[Candidate]:
    """Merge all sources into one deduplicated, long-tail-pure candidate list."""
    out: dict[str, Candidate] = {}
    pool_cands: list[Candidate] = []
    for payload, source in ((trending, "trending_pool"), (new, "new_pool"),
                            (megafilter, "megafilter_pool")):
        for item in (payload or {}).get("data", []) or []:
            c = pool_to_candidate(item, source)
            if c and not _is_pool_blocked(c) and c.key not in out:
                out[c.key] = c
                pool_cands.append(c)
    for item in markets or []:
        c = market_to_candidate(item)
        if c and c.key not in out and not _same_asset_as_pool(c, pool_cands):
            out[c.key] = c
    return list(out.values())
