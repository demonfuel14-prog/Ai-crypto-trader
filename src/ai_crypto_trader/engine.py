"""Orchestrates discovery, scoring, risk checks, and paper-only trades."""
from dataclasses import asdict
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import tempfile

from .adaptive_brain import AdaptiveBrain
from .market_data import DexScreenerClient, MarketDataError
from .risk import RiskManager
from .security import RugCheckClient
from .strategy import analyze_market

log = logging.getLogger(__name__)




def record_market_snapshot(data_dir, observed_at, markets):
    """Append a bounded, chronological market snapshot for real-data evaluation."""
    directory = Path(data_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "market_snapshots.jsonl"
    record = {
        "timestamp": observed_at,
        "markets": [asdict(market) for market in markets],
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n")
        handle.flush()
    # Bound disk use: once the file grows beyond 100 MiB, retain the newest 5,000 scans.
    if path.stat().st_size > 100 * 1024 * 1024:
        with path.open("r", encoding="utf-8") as handle:
            lines = handle.readlines()[-5000:]
        with path.open("w", encoding="utf-8") as handle:
            handle.writelines(lines)


def write_runtime_status(data_dir, **fields):
    """Atomically write non-secret runtime diagnostics for the read-only dashboard."""
    directory = Path(data_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "runtime_status.json"
    previous = {}
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(previous, dict):
            previous = {}
    except (OSError, json.JSONDecodeError):
        pass
    previous.update(fields)
    previous["updated_at"] = datetime.now(timezone.utc).isoformat()
    fd, temp_name = tempfile.mkstemp(prefix="runtime_status.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(previous, handle, indent=2, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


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
        self.security = RugCheckClient() if isinstance(self.client, DexScreenerClient) else None
        self.brain = AdaptiveBrain(settings.data_dir, settings.min_score)
        self.risk = RiskManager(settings.position_size_usd, settings.max_open_positions,
            settings.daily_loss_limit_usd, settings.stop_loss_pct,
            settings.take_profit_pct, settings.min_liquidity_usd)

    def cycle(self) -> dict:
        observed_at = datetime.now(timezone.utc).isoformat()
        try:
            held_addresses = list(self.trader.positions)
            if isinstance(self.client, DexScreenerClient):
                markets = self.client.fetch_markets(max_tokens=self.settings.max_discovery_tokens, extra_addresses=held_addresses)
            else:
                markets = self.client.fetch_markets()
        except MarketDataError as exc:
            log.error("Market scan failed; preserving state and waiting for next cycle: %s", exc)
            result = {"markets": 0, "entries": 0, "exits": 0, "error": str(exc)}
            write_runtime_status(self.settings.data_dir, process_status="running",
                scan_status="failed", markets=0, entries=0, exits=0, error=str(exc),
                last_scan_at=observed_at,
                data_freshness="No valid quotes returned; upstream freshness unavailable",
                diagnostics=getattr(self.client, "last_diagnostics", {}), scanner_candidates=[],
                scanner_candidates_total=0, eligible_candidates=0)
            return result

        try:
            record_market_snapshot(self.settings.data_dir, observed_at, markets)
        except (OSError, TypeError, ValueError) as exc:
            # Data capture is best-effort and must not halt the paper engine.
            log.warning("Could not persist market snapshot: %s", exc)
        by_address = {m.address: m for m in markets}
        exits = 0
        exited_this_cycle: set[str] = set()
        unquoted_positions = []
        for address, position in list(self.trader.positions.items()):
            market = by_address.get(address)
            if not market:
                # Keep the last known mark, but expose missing quotes prominently.
                # Never pretend a stale mark is a current price or force-sell blindly.
                unquoted_positions.append(str(position.get("symbol", address)))
                continue
            self.trader.mark(market)
            reason = self.risk.exit_reason(float(position["entry_price"]), market.price_usd)
            if reason and self.trader.sell(address, market.price_usd, reason):
                try:
                    self.brain.record_exit(address, self.trader.state["trades"][-1]["realized_pnl"], position.get("cost_basis", 0), reason)
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    log.warning("Could not update adaptive brain for closed trade: %s", exc)
                exits += 1
                exited_this_cycle.add(address)
                log.info("PAPER SELL %s: %s", position.get("symbol", address), reason)
        entries = 0
        security_checks = 0
        security_rejected = 0
        security_unavailable = 0
        ranked = []
        scanner_candidates = []
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        for market in markets:
            analysis = analyze_market(
                market, self.settings.min_liquidity_usd, self.settings.min_volume_24h_usd,
                self.brain.active_min_score, self.settings.min_pair_age_minutes,
                now_ms=now_ms,
            )
            age_minutes = None
            if market.pair_created_at_ms is not None:
                age_minutes = round((now_ms - market.pair_created_at_ms) / 60000, 1)
            scanner_candidates.append({
                "address": market.address, "pair_address": market.pair_address,
                "symbol": market.symbol, "name": market.name, "price_usd": market.price_usd,
                "liquidity_usd": market.liquidity_usd, "volume_24h_usd": market.volume_24h_usd,
                "volume_5m_usd": market.volume_5m_usd, "volume_1h_usd": market.volume_1h_usd,
                "price_change_5m_pct": market.price_change_5m_pct,
                "price_change_1h_pct": market.price_change_1h_pct,
                "pair_created_at_ms": market.pair_created_at_ms, "age_minutes": age_minutes,
                "score": analysis.score, "eligible": analysis.eligible,
                "reasons": list(analysis.reasons),
                "decision": "ELIGIBLE" if analysis.eligible else "FILTERED",
            })
            if analysis.eligible:
                ranked.append((analysis.score, market, analysis.reasons))
        ranked.sort(key=lambda item: item[0], reverse=True)
        scanner_candidates.sort(key=lambda item: (item["eligible"], item["score"], item["liquidity_usd"]), reverse=True)

        # A stop-lossed token is not immediately bought again just because its next
        # scan still scores well. Use persisted sell records so cooldown survives restart.
        cooldown_seconds = self.settings.reentry_cooldown_minutes * 60
        recent_sell_times = {}
        for trade in reversed(self.trader.state.get("trades", [])):
            if not isinstance(trade, dict) or trade.get("side") != "sell":
                continue
            address = trade.get("address")
            if not isinstance(address, str) or address in recent_sell_times:
                continue
            try:
                stamp = datetime.fromisoformat(str(trade.get("timestamp", "")).replace("Z", "+00:00"))
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                recent_sell_times[address] = stamp
            except (TypeError, ValueError):
                continue
        now = datetime.now(timezone.utc)
        previous_status = {}
        status_path = Path(self.settings.data_dir) / "runtime_status.json"
        try:
            previous_status = json.loads(status_path.read_text(encoding="utf-8"))
            if not isinstance(previous_status, dict):
                previous_status = {}
        except (OSError, json.JSONDecodeError):
            pass
        candidate_offset = int(previous_status.get("candidate_offset", 0) or 0)
        if ranked:
            candidate_offset %= len(ranked)
            ranked_for_entry = ranked[candidate_offset:] + ranked[:candidate_offset]
        else:
            ranked_for_entry = []
        for score, market, reasons in ranked_for_entry:
            last_exit = recent_sell_times.get(market.address)
            if last_exit is not None and (now - last_exit).total_seconds() < cooldown_seconds:
                log.info("PAPER SKIP %s: re-entry cooldown active", market.symbol)
                continue
            if market.address in exited_this_cycle:
                continue
            if (self.settings.max_open_positions > 0
                    and len(self.trader.positions) >= self.settings.max_open_positions):
                break
            decision = self.risk.can_enter(market, self.trader.positions, self.trader.cash,
                                           self.trader.daily_realized_pnl())
            if not decision.allowed:
                continue
            if self.security is not None:
                # Cap expensive external checks per scan; cached reports are reused.
                if security_checks >= 5:
                    log.info("Security-check scan cap reached; remaining candidates deferred")
                    break
                security_checks += 1
                report = self.security.check_token(market.address)
                if report is None:
                    security_unavailable += 1
                    log.warning("PAPER SKIP %s: RugCheck report unavailable; fail-closed entry gate", market.symbol)
                    continue
                if not report.allowed:
                    security_rejected += 1
                    log.info("PAPER SKIP %s: RugCheck risk score=%s LP locked=%s risks=%s",
                             market.symbol, report.score_normalised, report.lp_locked_pct,
                             [risk.get("name") for risk in report.risks])
                    continue
                log.info("RugCheck passed %s normalized_risk=%s lp_locked_pct=%s",
                         market.symbol, report.score_normalised, report.lp_locked_pct)
            affordable_usd = max(0.0, (self.trader.cash - self.settings.network_fee_usd) / (1 + self.settings.entry_fee_pct / 100))
            order_usd = min(self.settings.position_size_usd, affordable_usd)
            if order_usd >= 1.0 and self.trader.buy(market, order_usd):
                try:
                    self.brain.record_entry(market, score, reasons)
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    log.warning("Could not record adaptive brain entry memory: %s", exc)
                entries += 1
                log.info("PAPER BUY %s score=%.1f reasons=%s", market.symbol, score, "; ".join(reasons))
        portfolio = self.trader.summary()
        brain_report = self.brain.report()
        result = {"markets": len(markets), "entries": entries, "exits": exits,
                  "error": None, "portfolio": portfolio,
                  "unquoted_positions": unquoted_positions,
                  "security_checks": security_checks,
                  "security_rejected": security_rejected,
                  "security_unavailable": security_unavailable}
        status_path = Path(self.settings.data_dir) / "runtime_status.json"
        previous_status = {}
        try:
            previous_status = json.loads(status_path.read_text(encoding="utf-8"))
            if not isinstance(previous_status, dict):
                previous_status = {}
        except (OSError, json.JSONDecodeError):
            pass
        snapshot_count = int(previous_status.get("market_snapshot_count", 0) or 0) + 1
        equity_history = previous_status.get("equity_history", [])
        if not isinstance(equity_history, list):
            equity_history = []
        equity_history.append({"timestamp": observed_at, "equity": portfolio["equity_estimate"]})
        equity_history = equity_history[-500:]
        write_runtime_status(self.settings.data_dir, process_status="running",
            scan_status="successful", markets=len(markets), entries=entries, exits=exits,
            error=None, last_scan_at=observed_at,
            data_freshness=("Locally observed at " + observed_at +
                "; provider quote timestamps unavailable, so upstream age cannot be verified"),
            unquoted_positions=unquoted_positions, equity_history=equity_history,
            portfolio=portfolio, market_snapshot_count=snapshot_count,
            market_snapshot_file="market_snapshots.jsonl",
            security_checks=security_checks,
            security_rejected=security_rejected,
            security_unavailable=security_unavailable,
            candidate_offset=((candidate_offset + 5) % len(ranked)) if ranked else 0,
            entry_fee_pct=self.settings.entry_fee_pct,
            exit_fee_pct=self.settings.exit_fee_pct,
            slippage_pct=self.settings.slippage_pct,
            network_fee_usd=self.settings.network_fee_usd,
            stop_loss_pct=self.settings.stop_loss_pct,
            take_profit_pct=self.settings.take_profit_pct,
            daily_loss_limit_usd=self.settings.daily_loss_limit_usd,
            max_open_positions=self.settings.max_open_positions,
            position_size_usd=self.settings.position_size_usd,
            min_liquidity_usd=self.settings.min_liquidity_usd,
            min_volume_24h_usd=self.settings.min_volume_24h_usd,
            min_pair_age_minutes=self.settings.min_pair_age_minutes,
            min_score=self.brain.active_min_score,
            max_discovery_tokens=self.settings.max_discovery_tokens,
            reentry_cooldown_minutes=self.settings.reentry_cooldown_minutes,
            scanner_candidates=scanner_candidates[:50],
            scanner_candidates_total=len(scanner_candidates),
            eligible_candidates=len(ranked),
            adaptive_brain=brain_report,
            adaptive_brain_file="adaptive_brain.json",
            diagnostics=getattr(self.client, "last_diagnostics", {}))
        return result
