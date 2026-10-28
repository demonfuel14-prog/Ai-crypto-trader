"""Deterministic baseline scoring; not a profitability prediction."""
from dataclasses import dataclass
import time

from .market_data import Market


@dataclass(frozen=True)
class Analysis:
    score: float
    eligible: bool
    reasons: tuple[str, ...]


def analyze_market(market: Market, min_liquidity: float = 15000,
                   min_volume: float = 10000, min_score: float = 60,
                   min_pair_age_minutes: float = 0, now_ms: int | None = None) -> Analysis:
    score = 0.0
    reasons: list[str] = []
    if market.price_usd > 0:
        score += 10
        reasons.append("positive quoted price")
    if market.liquidity_usd >= min_liquidity:
        score += 30
        reasons.append("liquidity meets minimum")
    else:
        reasons.append("liquidity below minimum")
    if market.volume_24h_usd >= min_volume:
        score += 25
        reasons.append("24h volume meets minimum")
    else:
        reasons.append("24h volume below minimum")
    total = market.buys_24h + market.sells_24h
    if total >= 20:
        score += 15
        reasons.append("sufficient 24h transaction count")
    elif total >= 5:
        score += 8
        reasons.append("moderate 24h transaction count")
    else:
        reasons.append("low 24h transaction count")
    if market.buys_24h > market.sells_24h and total > 0:
        score += 10
        reasons.append("buys exceed sells")
    elif total > 0:
        reasons.append("buys do not exceed sells")

    age_valid = True
    if market.pair_created_at_ms is None:
        reasons.append("pair age unavailable")
        if min_pair_age_minutes > 0:
            reasons.append("pair rejected because minimum age cannot be verified")
            age_valid = False
    else:
        current_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        age_ms = current_ms - market.pair_created_at_ms
        if age_ms < 0:
            reasons.append("pair creation timestamp is in the future")
            age_valid = False
        else:
            age_minutes = age_ms / 60000
            reasons.append(f"pair age approximately {age_minutes:.1f} minutes")
            if age_minutes < min_pair_age_minutes:
                reasons.append("pair younger than configured minimum age")
                age_valid = False

    eligible = (
        market.price_usd > 0
        and market.liquidity_usd >= min_liquidity
        and score >= min_score
        and age_valid
    )
    return Analysis(score=min(score, 100.0), eligible=eligible, reasons=tuple(reasons))
