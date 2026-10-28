"""Explainable multi-timeframe scoring from available DexScreener pair data.

This is a heuristic ranking system, not a learned or proven profit predictor.
"""
from dataclasses import dataclass
import time

from .market_data import Market


@dataclass(frozen=True)
class Analysis:
    score: float
    eligible: bool
    reasons: tuple[str, ...]


def analyze_market(market: Market, min_liquidity: float = 20000,
                   min_volume: float = 15000, min_score: float = 65,
                   min_pair_age_minutes: float = 60, now_ms: int | None = None) -> Analysis:
    score = 0.0
    reasons: list[str] = []

    if market.price_usd > 0:
        score += 5
        reasons.append("valid positive quoted price")

    if market.liquidity_usd >= min_liquidity:
        score += 15
        reasons.append("liquidity meets minimum")
    else:
        reasons.append("liquidity below minimum")

    if market.volume_24h_usd >= min_volume:
        score += 10
        reasons.append("24h volume meets minimum")
    else:
        reasons.append("24h volume below minimum")

    total24 = market.buys_24h + market.sells_24h
    if total24 >= 40:
        score += 10
        reasons.append("adequate 24h transaction activity")
    elif total24 >= 15:
        score += 5
        reasons.append("moderate 24h transaction activity")
    else:
        reasons.append("weak 24h transaction activity")

    if total24 and market.buys_24h / total24 >= 0.58:
        score += 10
        reasons.append("24h buy share is strong")
    elif total24 and market.buys_24h > market.sells_24h:
        score += 5
        reasons.append("24h buys modestly exceed sells")
    else:
        reasons.append("no positive 24h buy imbalance")

    total1 = market.buys_1h + market.sells_1h
    if market.volume_1h_usd > 0 and total1 >= 5:
        score += 10
        reasons.append("recent 1h volume and transaction activity present")
    else:
        reasons.append("limited or unavailable 1h activity data")

    if total1 and market.buys_1h / total1 >= 0.55:
        score += 5
        reasons.append("1h buy pressure positive")

    total5 = market.buys_5m + market.sells_5m
    if market.volume_5m_usd > 0 and total5 >= 3:
        score += 5
        reasons.append("5m volume and transaction activity present")
    else:
        reasons.append("limited or unavailable 5m activity data")

    if total5 and market.buys_5m / total5 >= 0.55:
        score += 5
        reasons.append("5m buy pressure positive")

    if market.price_change_1h_pct > 0.5:
        score += 5
        reasons.append("1h momentum positive")
    elif market.price_change_1h_pct < -5:
        score -= 10
        reasons.append("1h momentum sharply negative")

    if market.price_change_5m_pct > 0 and market.price_change_5m_pct <= 8:
        score += 5
        reasons.append("5m momentum positive but not extreme")
    elif market.price_change_5m_pct > 15:
        score -= 15
        reasons.append("5m price spike penalized to avoid chasing")
    elif market.price_change_5m_pct < -5:
        score -= 5
        reasons.append("5m momentum sharply negative")

    if market.price_change_6h_pct > 0:
        score += 5
        reasons.append("6h trend positive")
    elif market.price_change_6h_pct < -10:
        score -= 5
        reasons.append("6h trend sharply negative")

    if market.price_change_24h_pct > 0:
        score += 5
        reasons.append("24h price change positive")
    elif market.price_change_24h_pct < -15:
        score -= 5
        reasons.append("24h drawdown penalized")

    if market.market_cap_usd > 0 and market.fdv_usd > 0:
        score += 5
        reasons.append("market-cap and FDV metadata available")
    else:
        reasons.append("market-cap/FDV metadata unavailable")

    age_valid = True
    if market.pair_created_at_ms is None:
        reasons.append("pair age unavailable")
        if min_pair_age_minutes > 0:
            reasons.append("pair rejected because minimum age cannot be verified")
            age_valid = False
    else:
        current_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        age_minutes = (current_ms - market.pair_created_at_ms) / 60000
        if age_minutes < 0:
            reasons.append("pair creation timestamp is in the future")
            age_valid = False
        else:
            reasons.append(f"pair age approximately {age_minutes:.1f} minutes")
            if age_minutes < min_pair_age_minutes:
                reasons.append("pair younger than configured minimum age")
                age_valid = False

    # Never enter after an extreme five-minute move, even when other metrics score well.
    spike_valid = market.price_change_5m_pct <= 15
    if not spike_valid:
        reasons.append("entry blocked by extreme 5m price spike")

    eligible = (
        market.price_usd > 0
        and market.liquidity_usd >= min_liquidity
        and market.volume_24h_usd >= min_volume
        and score >= min_score
        and age_valid
        and spike_valid
    )
    return Analysis(score=max(0.0, min(score, 100.0)), eligible=eligible, reasons=tuple(reasons))
