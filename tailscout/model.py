"""Candidate model + normalization of raw CoinGecko payloads.

Two kinds of raw records are unified into `Candidate`:
  - onchain pools (trending / new / megafilter) on the Solana network, and
  - Solana-ecosystem coins from /coins/markets, CUT DOWN to the long
    tail (see market_to_candidate): blue chips and pegged assets are not
    long-tail opportunities and are excluded by published rules.

Everything the scorer needs is pre-computed here (floats parsed from
the API's string fields, pool age in hours, volume/liquidity ratio) so
the scoring module stays pure and unit-testable without any API shapes.

Data hygiene (v3): every numeric goes through `_f`, which rejects NaN
and infinities — a NaN must never flow into comparisons, where it would
silently disable every risk check while saturating the score clamps.
Transaction counts are coerced to numbers (the API occasionally sends
strings), and timestamps without a timezone are read as UTC instead of
crashing against aware datetimes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone


def _f(value) -> float | None:
    """Parse an API numeric (often a string) into a FINITE float, or
    None. NaN / ±Inf parse successfully with float() but poison every
    downstream comparison, so they are treated as missing data."""
    if value is None:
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
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:  # naive timestamps are read as UTC, never crash
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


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
    # v3 on-chain verification results (Solana RPC + CoinGecko token
    # info), filled by the checks layer; None values mean "not checked /
    # unavailable", never "safe".
    checks: dict = field(default_factory=dict)
    score: int = 0
    raw_score: int = 0  # score before the flag cap (v3; for honest labels)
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
        buys_h1=_i(tx_h1.get("buys")),
        sells_h1=_i(tx_h1.get("sells")),
        buys_h24=_i(tx_h24.get("buys")),
        sells_h24=_i(tx_h24.get("sells")),
    )


# --- long-tail universe rules (v3, P1-6) ----------------------------------
# Pegged/stable assets and blue chips would permanently occupy a
# *long-tail opportunity* ranking on raw volume and market cap alone.
# All thresholds below are published and unit-tested.

STABLECOIN_SYMBOLS = {
    # USD pegs
    "USDT", "USDC", "USD1", "DAI", "USDS", "PYUSD", "FDUSD", "TUSD",
    "USDE", "USDG", "USDP", "GUSD", "LUSD", "FRAX", "USDD", "SUSD",
    "SOFID", "USDJ", "VAI", "OUSD", "MIM", "USTC",
    # EUR / other fiat pegs
    "EURCV", "EURC", "EURS", "EUROC", "AGEUR",
    # liquid-staked / wrapped majors that behave as blue-chip proxies
    "WETH", "WBTC", "CBBTC", "WSOL",
}

# Blue chips are real assets but they are NOT the long tail this agent
# exists to scan. Symbol- and id-based, belt and braces.
BLUECHIP_SYMBOLS = {
    "SOL", "BTC", "ETH", "AAVE", "LINK", "UNI", "ATOM", "NEAR", "APT",
    "ARB", "OP", "INJ", "SUI", "LTC", "XRP", "DOGE", "ADA", "MATIC",
}
BLUECHIP_IDS = {
    "solana", "bitcoin", "ethereum", "wrapped-bitcoin", "coinbase-wrapped-btc",
    "aave", "chainlink", "uniswap", "cosmos", "near", "aptos", "arbitrum",
    "optimism", "injective-protocol", "sui", "litecoin", "ripple", "dogecoin",
    "cardano", "matic-network", "wrapped-solana",
}

# A listed coin counts as long tail when it is BELOW the blue-chip
# stratum: market-cap rank worse than 100, or (rank unknown) a market
# cap under $1B. Published so anyone can reproduce the universe.
LONGTAIL_MIN_RANK = 100
LONGTAIL_MAX_MCAP_USD = 1_000_000_000

# --- v4 universe tightening -------------------------------------------------
# The v3 symbol lists let entire non-long-tail classes through because
# they wear ordinary tickers: tokenized US stocks / RWA (xStocks and
# Ondo tokenized shares), yield-bearing "stablecoins" whose price sits
# ABOVE the peg by design (sUSDe $1.26, reUSD $1.12, syrupUSDC $1.20 —
# all outside the $0.97–$1.03 band, so the peg test missed them),
# liquid-staking tokens (wrapped SOL derivatives, i.e. blue-chip
# proxies), gold tokens, and the FTT zombie. Excluded by explicit
# symbol/id lists AND name/symbol heuristics — belt and braces, since
# new wrappers appear under fresh tickers faster than lists update.
BLOCKED_SYMBOLS = {
    # tokenized stocks / RWA wrappers
    "HOODX", "COINX", "TSLAX", "NVDAX", "SPCX", "MU", "PREOPAI",
    "TSLAON", "XAUT", "XAUT0", "PAXG",
    # yield-bearing stablecoins (price floats above the peg by design)
    "SUSDE", "REUSD", "SYRUPUSDC",
    # liquid-staking tokens (SOL derivatives, not long-tail bets)
    "JITOSOL", "MSOL", "BNSOL", "JSOL",
    # exchange-collapse zombie
    "FTT",
}
BLOCKED_IDS = {
    "tesla-xstock", "coinbase-xstock", "robinhood-xstock",
    "tesla-ondo-tokenized-stock", "tether-gold-tokens", "pax-gold",
    "ethena-staked-usde", "jito-staked-sol", "marinade-staked-sol",
    "binance-staked-sol", "ftx-token",
}
LST_SYMBOLS = {"JITOSOL", "MSOL", "BNSOL", "JSOL", "INF"}


def _looks_blocked(name: str, symbol: str, coin_id: str,
                   price: float | None) -> bool:
    """Heuristic screen for the classes in BLOCKED_* that lists miss."""
    lname = (name or "").lower()
    if symbol in BLOCKED_SYMBOLS or coin_id in BLOCKED_IDS:
        return True
    if symbol in LST_SYMBOLS:
        return True
    # tokenized-equity wrappers announce themselves in the name
    if "xstock" in lname or "tokenized stock" in lname:
        return True
    # liquid-staked SOL under any branding
    if "staked sol" in lname or lname.endswith(" staked solana"):
        return True
    # a "USD" token trading materially OFF the peg is a yield-bearing
    # wrapper, not a stablecoin and not a long-tail opportunity
    if "USD" in symbol and price is not None \
            and not (PEG_PRICE_LO <= price <= PEG_PRICE_HI):
        return True
    # staked-USD yield wrappers under fresh names
    if "staked" in lname and "usd" in lname:
        return True
    return False

# Peg detection beyond the symbol list: price inside the band AND a
# near-zero 24h move means the asset is pegged, whatever its ticker.
PEG_PRICE_LO, PEG_PRICE_HI = 0.97, 1.03
PEG_MAX_MOVE_PCT = 0.5


def _looks_pegged(price: float | None, change_h24: float | None) -> bool:
    if price is None or change_h24 is None:
        return False
    return PEG_PRICE_LO <= price <= PEG_PRICE_HI and abs(change_h24) <= PEG_MAX_MOVE_PCT


def _pool_base_symbol(name: str) -> str:
    """Pool names look like 'TOKEN / SOL' — the base symbol is the left
    side. Used only for stablecoin screening of pool candidates."""
    return (name.split("/")[0] or "").strip().upper()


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
    if rank is not None:
        if rank <= LONGTAIL_MIN_RANK:
            return None  # top-100 listed coin: blue-chip stratum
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


def normalize(trending: dict, new: dict, markets: list,
              megafilter: dict | None = None) -> list[Candidate]:
    """Merge all sources into one candidate list, deduped by pool/token.
    Pools whose base token is a known stablecoin are screened out (a
    USDC/SOL pool is infrastructure, not a long-tail opportunity)."""
    out: dict[str, Candidate] = {}
    for payload, source in ((trending, "trending_pool"), (new, "new_pool"),
                            (megafilter, "megafilter_pool")):
        for item in (payload or {}).get("data", []) or []:
            c = pool_to_candidate(item, source)
            if c and _pool_base_symbol(c.name) not in STABLECOIN_SYMBOLS \
                    and _pool_base_symbol(c.name) not in BLOCKED_SYMBOLS \
                    and c.key not in out:
                out[c.key] = c
    for item in markets or []:
        c = market_to_candidate(item)
        if c and c.key not in out:
            out[c.key] = c
    return list(out.values())
