"""Deterministic baseline scoring; not a profitability prediction."""
from dataclasses import dataclass
from .market_data import Market


@dataclass(frozen=True)
class Analysis:
    score: float
    eligible: bool
    reasons: tuple[str, ...]


def analyze_market(market: Market, min_liquidity: float = 15000,
                   min_volume: float = 10000, min_score: float = 60) -> Analysis:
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
    if market.pair_created_at_ms is None:
        reasons.append("pair age unavailable")
    eligible = market.price_usd > 0 and market.liquidity_usd >= min_liquidity and score >= min_score
    return Analysis(score=min(score, 100.0), eligible=eligible, reasons=tuple(reasons))
