"""Orchestrates discovery, scoring, risk checks, and paper-only trades."""
import logging
from .market_data import DexScreenerClient, MarketDataError
from .risk import RiskManager
from .strategy import analyze_market

log = logging.getLogger(__name__)


class TradingEngine:
    def __init__(self, settings, trader, client=None):
        self.settings = settings
        self.trader = trader
        self.client = client or DexScreenerClient(
            settings.http_timeout_seconds,
            max_retries=settings.http_max_retries,
            retry_backoff_seconds=settings.http_retry_backoff_seconds,
            min_request_interval_seconds=settings.http_min_request_interval_seconds,
            cache_ttl_seconds=settings.market_cache_ttl_seconds,
        )
        self.risk = RiskManager(settings.position_size_usd, settings.max_open_positions,
            settings.daily_loss_limit_usd, settings.stop_loss_pct,
            settings.take_profit_pct, settings.min_liquidity_usd)

    def cycle(self) -> dict:
        try:
            markets = self.client.fetch_markets()
        except MarketDataError as exc:
            log.error("Market scan failed; preserving state and waiting for next cycle: %s", exc)
            return {"markets": 0, "entries": 0, "exits": 0, "error": str(exc)}
        by_address = {m.address: m for m in markets}
        exits = 0
        exited_this_cycle: set[str] = set()
        # Monitor every open position that has a fresh quote.
        for address, position in list(self.trader.positions.items()):
            market = by_address.get(address)
            if not market:
                continue
            self.trader.mark(market)
            reason = self.risk.exit_reason(float(position["entry_price"]), market.price_usd)
            if reason and self.trader.sell(address, market.price_usd, reason):
                exits += 1
                exited_this_cycle.add(address)
                log.info("PAPER SELL %s: %s", position.get("symbol", address), reason)
        entries = 0
        ranked = []
        for market in markets:
            if market.address in exited_this_cycle:
                continue
            analysis = analyze_market(
                market,
                self.settings.min_liquidity_usd,
                self.settings.min_volume_24h_usd,
                self.settings.min_score,
                self.settings.min_pair_age_minutes,
            )
            if analysis.eligible:
                ranked.append((analysis.score, market, analysis.reasons))
        ranked.sort(key=lambda item: item[0], reverse=True)
        for score, market, reasons in ranked:
            if len(self.trader.positions) >= self.settings.max_open_positions:
                break
            decision = self.risk.can_enter(market, self.trader.positions, self.trader.cash,
                                           self.trader.daily_realized_pnl())
            if decision.allowed and self.trader.buy(market, min(self.settings.position_size_usd, self.trader.cash)):
                entries += 1
                log.info("PAPER BUY %s score=%.1f reasons=%s", market.symbol, score, "; ".join(reasons))
        return {"markets": len(markets), "entries": entries, "exits": exits,
                "error": None, "portfolio": self.trader.summary()}
