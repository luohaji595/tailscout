"""Transparent, rule-based scoring + risk flags.

Every point is explainable: the score is the sum of four components, each
with a published maximum, and every risk flag carries a plain-English
reason. Safety first: a candidate with ANY risk flag is capped at
FLAG_SCORE_CAP no matter how exciting its raw numbers look — the brief
must always be able to say *why* something exciting is not a top pick.
"""

from __future__ import annotations

import math

# v4: lowered 59 -> 49. At 59 the cap sat ABOVE the high-score bar
# (58), so a 5-flag trap could still top the full watchlist over a
# clean 58. A flagged candidate must never outrank the best clean
# ones: the cap now sits strictly below HIGH_SCORE.
FLAG_SCORE_CAP = 49

# High-score bar, recalibrated in v3 against MEASURED live data: across
# the first 384 archived snapshot entries (2026-12-09), unflagged
# candidates (n=206) scored at most 60 and the top ~5% scored >= 58.
# The v1/v2 bar of 75 was unreachable by construction — no candidate
# had ever come within 15 points of it. 58 is the empirical top band.
HIGH_SCORE = 58

# Component maxima (sum = 100)
MAX_MOMENTUM = 30
MAX_VOLUME = 25
MAX_LIQUIDITY = 25
MAX_AGE = 20

# Risk thresholds
THIN_LIQUIDITY_USD = 100_000
OVERHEATED_H24 = 500.0  # percent
CRASH_H24 = -50.0  # percent
HIGH_CHURN_RATIO = 10.0  # 24h volume / liquidity
BRAND_NEW_HOURS = 24.0
# v2 deepened-engine thresholds
DIVERGENCE_SPIKE_H1 = 25.0  # h1 gain (%) while the day is flat -> late spike
DIVERGENCE_FLAT_H24 = 5.0  # |h24| at or below this counts as "flat day"
DIVERGENCE_ROLLOVER_H1 = -20.0  # h1 drop (%) while the day is still up
DIVERGENCE_UP_H24 = 20.0  # h24 gain (%) that makes an h1 drop a rollover
HOURLY_CHURN_RATIO = 1.0  # 1h volume exceeding the ENTIRE pool liquidity
SELL_PRESSURE_SHARE = 0.65  # sells as a share of h24 transactions
SELL_PRESSURE_MIN_TX = 100  # below this, the share is noise
TX_FRENZY_AGE_HOURS = 2.0  # pool younger than this...
TX_FRENZY_MIN_TX = 3000  # ...with at least this many h24 transactions


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _momentum_points(c) -> float:
    """Momentum from h1 + h24 change, each hard-capped so a +1600% meme
    spike cannot max the score on momentum alone."""
    pts = 0.0
    if c.change_h24 is not None:
        pts += _clamp(c.change_h24, -50.0, 100.0) / 100.0 * 20.0
    if c.change_h1 is not None:
        pts += _clamp(c.change_h1, -20.0, 20.0) / 20.0 * 10.0
    return _clamp(pts, 0.0, float(MAX_MOMENTUM))


# Extreme turnover is wash-trading territory, not strength (v3): past
# EXTREME_CHURN_RATIO the volume component DECAYS instead of sitting at
# full marks — a pool trading 61x its liquidity in a day was scoring
# 25/25 in v2, which rewarded exactly the pools the flags warn about.
EXTREME_CHURN_RATIO = 6.0   # decay starts here
EXTREME_CHURN_FLOOR = 0.3   # volume points keep at least 30% (activity is real, just suspect)


def _churn_factor(ratio: float) -> float:
    if ratio <= EXTREME_CHURN_RATIO:
        return 1.0
    return max(EXTREME_CHURN_FLOOR, 1.0 - (ratio - EXTREME_CHURN_RATIO) * 0.035)


def _volume_points(c) -> float:
    """Volume strength = 24h volume relative to the asset's own depth.
    A pool trading several times its liquidity in a day is genuinely
    active. Market coins are judged by turnover (volume / market cap):
    a giant trading 0.1% of its cap is background noise, not signal —
    using absolute volume here would pin every mega-cap at full marks.
    A pool with ZERO liquidity scores zero volume points (v2 fell
    through to an absolute-volume log scale and handed out points for
    volume against no depth at all)."""
    if c.liquidity_usd is not None and c.liquidity_usd == 0:
        return 0.0
    ratio = c.vol_liq_ratio
    if ratio is not None:
        return MAX_VOLUME * _clamp(ratio / 2.0, 0.0, 1.0) * _churn_factor(ratio)
    if c.volume_h24 is None:
        return 0.0
    if c.market_cap_usd:
        turnover = c.volume_h24 / c.market_cap_usd
        return MAX_VOLUME * _clamp(turnover / 1.0, 0.0, 1.0)
    return MAX_VOLUME * _clamp((math.log10(max(c.volume_h24, 1)) - 4) / 4, 0, 1)


def _liquidity_points(c) -> float:
    """Depth on a log scale. Pools: reserve $10k -> 0, $10M -> full marks.
    Market coins: market cap $100k -> 0, $1B -> full marks (a stricter
    scale, since cap overstates tradable depth)."""
    depth = c.depth_usd
    if depth is None or depth <= 0:
        return 0.0
    if c.source == "market":
        return MAX_LIQUIDITY * _clamp((math.log10(depth) - 5) / 4, 0.0, 1.0)
    return MAX_LIQUIDITY * _clamp((math.log10(depth) - 4) / 3, 0.0, 1.0)


def _age_points(c) -> float:
    """Pool age sweet spot: brand-new pools are the riskiest; a pool that
    has survived a few days has at least passed the first rug window."""
    age = c.age_hours
    if age is None:
        return 12.0  # established market coin: neutral
    if age < 1:
        return 4.0
    if age < 24:
        return 10.0
    if age < 24 * 7:
        return 20.0
    if age < 24 * 30:
        return 16.0
    return 12.0


def risk_flags(c) -> list[tuple[str, str]]:
    flags: list[tuple[str, str]] = []
    if c.liquidity_usd is not None and c.liquidity_usd < THIN_LIQUIDITY_USD:
        flags.append((
            "THIN_LIQUIDITY",
            f"only ${c.liquidity_usd:,.0f} of liquidity — even a modest sell "
            "can move the price violently or fail to exit",
        ))
    if c.change_h24 is not None and c.change_h24 > OVERHEATED_H24:
        flags.append((
            "OVERHEATED",
            f"up {c.change_h24:+,.0f}% in 24h — parabolic moves like this "
            "usually retrace hard; late entries fund early exits",
        ))
    if c.change_h24 is not None and c.change_h24 < CRASH_H24:
        flags.append((
            "CRASH",
            f"down {c.change_h24:+,.0f}% in 24h — falling-knife territory; "
            "something may be broken, exploited, or abandoned",
        ))
    ratio = c.vol_liq_ratio
    if ratio is not None and ratio > HIGH_CHURN_RATIO:
        flags.append((
            "HIGH_CHURN",
            f"24h volume is {ratio:.0f}x the pool's liquidity — churn this "
            "extreme often means wash trading or a crowd rushing the exit",
        ))
    # --- v2 deepened flags: multi-window behaviour, all from fields the
    # API already returns. Each threshold is published above and the
    # reason states the exact numbers that triggered it. ---
    if c.change_h1 is not None and c.change_h24 is not None:
        if c.change_h1 >= DIVERGENCE_SPIKE_H1 and abs(c.change_h24) <= DIVERGENCE_FLAT_H24:
            flags.append((
                "MOMENTUM_DIVERGENCE",
                f"up {c.change_h1:+.0f}% in the last hour but only "
                f"{c.change_h24:+.0f}% over 24h — a sudden spike on a flat "
                "day is usually a manufactured pump, not a trend",
            ))
        elif c.change_h1 <= DIVERGENCE_ROLLOVER_H1 and c.change_h24 >= DIVERGENCE_UP_H24:
            flags.append((
                "MOMENTUM_DIVERGENCE",
                f"down {c.change_h1:+.0f}% in the last hour despite being "
                f"up {c.change_h24:+.0f}% over 24h — momentum is rolling "
                "over; the day's buyers are becoming the exit liquidity",
            ))
    if c.volume_h1 is not None and c.liquidity_usd:
        hourly = c.volume_h1 / c.liquidity_usd
        if hourly > HOURLY_CHURN_RATIO:
            flags.append((
                "HOURLY_CHURN",
                f"the last hour alone traded {hourly:.1f}x the pool's "
                f"entire liquidity (${c.volume_h1:,.0f} vs "
                f"${c.liquidity_usd:,.0f}) — turnover this violent is "
                "bot/wash territory, and real exits get crushed",
            ))
    share = c.sell_share_h24
    if share is not None and c.tx_h24 is not None \
            and c.tx_h24 >= SELL_PRESSURE_MIN_TX and share >= SELL_PRESSURE_SHARE:
        flags.append((
            "SELL_PRESSURE",
            f"sells are {share:.0%} of {c.tx_h24:,} transactions in 24h "
            "— the crowd is distributing, not accumulating; buying here "
            "means catching someone else's exit",
        ))
    age = c.age_hours
    if age is not None and age < TX_FRENZY_AGE_HOURS \
            and c.tx_h24 is not None and c.tx_h24 >= TX_FRENZY_MIN_TX:
        flags.append((
            "TX_FRENZY",
            f"{c.tx_h24:,} transactions in a pool only {age:.1f}h old — "
            "transaction frenzy at this age is almost always bot-driven; "
            "organic demand does not look like this",
        ))
    if age is not None and age < BRAND_NEW_HOURS:
        flags.append((
            "BRAND_NEW",
            f"pool is only {age:.1f}h old — no track record; new pools are "
            "where most rug pulls happen",
        ))
    return flags


def _base_reasons(c, parts: dict) -> list:
    reasons = []
    if c.change_h24 is not None:
        reasons.append(f"24h move {c.change_h24:+.1f}% (momentum {parts['momentum']}/{MAX_MOMENTUM})")
    if c.vol_liq_ratio is not None:
        reasons.append(f"volume/liquidity {c.vol_liq_ratio:.1f}x (volume {parts['volume']}/{MAX_VOLUME})")
    elif c.volume_h24 is not None:
        reasons.append(f"24h volume ${c.volume_h24:,.0f} (volume {parts['volume']}/{MAX_VOLUME})")
    if c.depth_usd is not None:
        reasons.append(f"depth ${c.depth_usd:,.0f} (liquidity {parts['liquidity']}/{MAX_LIQUIDITY})")
    if c.age_hours is not None:
        reasons.append(f"pool age {c.age_hours:.0f}h (age {parts['age']}/{MAX_AGE})")
    return reasons


def _apply_cap(c) -> None:
    """(Re)compute score from raw_score + flags, and keep the 'capped'
    label HONEST: it is only claimed when the cap actually bit
    (raw > cap). v2 printed 'capped at 59' on a raw-56 candidate, which
    was simply false."""
    c.score = min(c.raw_score, FLAG_SCORE_CAP) if c.flags else c.raw_score
    reasons = _base_reasons(c, c.breakdown)
    if c.flags and c.raw_score > FLAG_SCORE_CAP:
        reasons.append(
            f"score capped at {FLAG_SCORE_CAP} (raw {c.raw_score}): "
            f"{', '.join(code for code, _ in c.flags)}")
    elif c.flags:
        reasons.append(f"flagged: {', '.join(code for code, _ in c.flags)}")
    c.reasons = reasons


def score_candidate(c) -> "object":
    """Attach score, component breakdown, flags and reasons to `c`."""
    parts = {
        "momentum": round(_momentum_points(c)),
        "volume": round(_volume_points(c)),
        "liquidity": round(_liquidity_points(c)),
        "age": round(_age_points(c)),
    }
    c.breakdown = parts
    c.raw_score = sum(parts.values())
    c.flags = risk_flags(c)
    _apply_cap(c)
    return c


def apply_additional_flags(c, extra_flags: list) -> "object":
    """Merge flags discovered AFTER market scoring (the on-chain checks
    layer) into a candidate: flags are appended, the cap re-applied,
    and reasons rebuilt. Used by the v3 chain-verification pass."""
    if not extra_flags:
        return c
    existing = {code for code, _ in c.flags}
    for code, reason in extra_flags:
        if code not in existing:
            c.flags.append((code, reason))
            existing.add(code)
    if not c.breakdown:  # never scored — nothing to re-cap honestly
        return c
    _apply_cap(c)
    return c


def score_all(candidates) -> list:
    for c in candidates:
        score_candidate(c)
    return sorted(candidates, key=lambda c: c.score, reverse=True)
