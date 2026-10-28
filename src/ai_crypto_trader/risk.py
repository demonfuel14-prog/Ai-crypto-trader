"""Central risk gates for paper entries and exits."""
from dataclasses import dataclass
from .market_data import Market


@dataclass(frozen=True)
class RiskDecision:
    allowed: bool
    reason: str


class RiskManager:
    def __init__(self, position_size_usd: float, max_open_positions: int,
                 daily_loss_limit_usd: float, stop_loss_pct: float,
                 take_profit_pct: float, min_liquidity_usd: float):
        self.position_size_usd = position_size_usd
        self.max_open_positions = max_open_positions
        self.daily_loss_limit_usd = daily_loss_limit_usd
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
        self.min_liquidity_usd = min_liquidity_usd

    def can_enter(self, market: Market, open_positions: dict,
                  available_cash: float, daily_realized_pnl: float) -> RiskDecision:
        if market.address in open_positions:
            return RiskDecision(False, "position already open")
        if self.max_open_positions > 0 and len(open_positions) >= self.max_open_positions:
            return RiskDecision(False, "configured maximum open positions reached")
        if daily_realized_pnl <= -abs(self.daily_loss_limit_usd):
            return RiskDecision(False, "daily realized loss limit reached")
        if market.price_usd <= 0 or market.liquidity_usd < self.min_liquidity_usd:
            return RiskDecision(False, "invalid price or insufficient liquidity")
        if available_cash < self.position_size_usd:
            return RiskDecision(False, "insufficient virtual cash")
        return RiskDecision(True, "risk checks passed")

    def exit_reason(self, entry_price: float, current_price: float) -> str | None:
        if entry_price <= 0 or current_price <= 0:
            return "invalid price; close defensively"
        change_pct = (current_price / entry_price - 1) * 100
        # Tolerance avoids missing exact thresholds due to binary float rounding.
        if change_pct <= -self.stop_loss_pct + 1e-9:
            return "stop loss"
        if change_pct >= self.take_profit_pct - 1e-9:
            return "take profit"
        return None
