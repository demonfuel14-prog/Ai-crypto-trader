"""Deterministic, timestamp-ordered JSONL replay backtester.

Input is one JSON object per line:
{"timestamp":"2026-10-01T12:00:00Z","markets":[{"address":"...","pair_address":"...","symbol":"...","name":"...","price_usd":1.0,"liquidity_usd":20000,"volume_24h_usd":25000,"buys_24h":20,"sells_24h":8,"pair_created_at_ms":1790856000000}]}

This is simulation only. Historical snapshots must be supplied by the operator;
the tool never fetches future data or claims a strategy is profitable.
"""
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from .config import Settings
from .market_data import Market
from .risk import RiskManager
from .strategy import analyze_market


def _parse_timestamp(value) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError("Each snapshot requires an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid snapshot timestamp: {value}") from exc
    if parsed.tzinfo is None:
        raise ValueError("Snapshot timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def _parse_market(item) -> Market:
    if not isinstance(item, dict):
        raise ValueError("Each market must be a JSON object")
    try:
        address = item["address"]
        pair_address = item["pair_address"]
        symbol = item["symbol"]
        name = item["name"]
        price = float(item["price_usd"])
        liquidity = float(item["liquidity_usd"])
        volume = float(item["volume_24h_usd"])
        buys = int(item["buys_24h"])
        sells = int(item["sells_24h"])
        created = item.get("pair_created_at_ms")
        created = int(created) if created is not None else None
        optional = {
            key: float(item.get(key, 0) or 0)
            for key in ("volume_5m_usd", "volume_1h_usd", "price_change_5m_pct",
                        "price_change_1h_pct", "price_change_6h_pct",
                        "price_change_24h_pct", "market_cap_usd", "fdv_usd")
        }
        optional.update({
            key: int(item.get(key, 0) or 0)
            for key in ("buys_5m", "sells_5m", "buys_1h", "sells_1h")
        })
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Market record is missing or has invalid fields: {exc}") from exc
    if not all(isinstance(v, str) and v.strip() for v in (address, pair_address, symbol, name)):
        raise ValueError("Market identifiers and names must be non-empty strings")
    numeric = (price, liquidity, volume, buys, sells, *optional.values())
    if not all(math.isfinite(float(v)) for v in numeric):
        raise ValueError("Market numeric fields must be finite")
    if price <= 0 or liquidity < 0 or volume < 0 or buys < 0 or sells < 0:
        raise ValueError("Market price must be positive and other market values non-negative")
    if any(value < 0 for key, value in optional.items()
           if key not in ("price_change_5m_pct", "price_change_1h_pct",
                          "price_change_6h_pct", "price_change_24h_pct")):
        raise ValueError("Market optional numeric fields must be non-negative except price changes")
    return Market(address, pair_address, symbol, name, price, liquidity, volume,
                  buys, sells, created, **optional)


def load_snapshots(path: str | Path) -> list[tuple[datetime, list[Market]]]:
    snapshots = []
    previous_time = None
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number}: {exc}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"Snapshot on line {line_number} must be an object")
            timestamp = _parse_timestamp(record.get("timestamp"))
            if previous_time is not None and timestamp <= previous_time:
                raise ValueError("Snapshot timestamps must be strictly increasing; no look-ahead or duplicate times")
            raw_markets = record.get("markets")
            if not isinstance(raw_markets, list):
                raise ValueError(f"Snapshot on line {line_number} requires a markets list")
            markets = [_parse_market(item) for item in raw_markets]
            addresses = [market.address for market in markets]
            if len(addresses) != len(set(addresses)):
                raise ValueError(f"Snapshot on line {line_number} contains duplicate token addresses")
            snapshots.append((timestamp, markets))
            previous_time = timestamp
    if not snapshots:
        raise ValueError("Backtest input contains no snapshots")
    return snapshots


def run_backtest(path: str | Path, settings: Settings | None = None) -> dict:
    """Replay snapshots chronologically and return auditable performance metrics."""
    settings = settings or Settings()
    snapshots = load_snapshots(path)
    cash = float(settings.starting_balance)
    positions: dict[str, dict] = {}
    closed_trades: list[dict] = []
    fees_paid = 0.0
    daily_realized: dict[str, float] = {}
    equity_curve = []
    risk = RiskManager(settings.position_size_usd, settings.max_open_positions,
                       settings.daily_loss_limit_usd, settings.stop_loss_pct,
                       settings.take_profit_pct, settings.min_liquidity_usd)

    for timestamp, markets in snapshots:
        day = timestamp.date().isoformat()
        by_address = {market.address: market for market in markets}
        exited_this_cycle = set()

        # Exits use only quotes present in this snapshot.
        for address, position in list(positions.items()):
            market = by_address.get(address)
            if market is None:
                continue
            position["last_price"] = market.price_usd
            reason = risk.exit_reason(position["entry_price"], market.price_usd)
            if not reason:
                continue
            execution_price = market.price_usd * (1 - settings.slippage_pct / 100)
            gross = position["quantity"] * execution_price
            swap_fee = gross * settings.exit_fee_pct / 100
            network_fee = settings.network_fee_usd
            fee = swap_fee + network_fee
            proceeds = max(0.0, gross - fee)
            pnl = proceeds - position["cost_basis"]
            cash += proceeds
            fees_paid += fee
            daily_realized[day] = daily_realized.get(day, 0.0) + pnl
            closed_trades.append({
                "address": address, "symbol": position["symbol"],
                "entry_timestamp": position["opened_at"], "exit_timestamp": timestamp.isoformat(),
                "entry_price": position["entry_price"], "exit_price": execution_price,
                "quantity": position["quantity"], "entry_fee_usd": position["entry_fee"],
                "exit_fee_usd": swap_fee, "exit_network_fee_usd": network_fee,
                "fees_usd": position["entry_fee"] + fee,
                "realized_pnl": pnl, "reason": reason,
                "hold_seconds": (timestamp - position["opened_at_dt"]).total_seconds(),
            })
            del positions[address]
            exited_this_cycle.add(address)

        ranked = []
        for market in markets:
            if market.address in positions or market.address in exited_this_cycle:
                continue
            analysis = analyze_market(
                market, settings.min_liquidity_usd, settings.min_volume_24h_usd,
                settings.min_score, settings.min_pair_age_minutes,
                int(timestamp.timestamp() * 1000),
            )
            if analysis.eligible:
                ranked.append((analysis.score, market))
        ranked.sort(key=lambda item: item[0], reverse=True)

        for _score, market in ranked:
            if settings.max_open_positions > 0 and len(positions) >= settings.max_open_positions:
                break
            if daily_realized.get(day, 0.0) <= -abs(settings.daily_loss_limit_usd):
                break
            amount = min(settings.position_size_usd, max(0.0, (cash - settings.network_fee_usd) / (1 + settings.entry_fee_pct / 100)))
            swap_fee = amount * settings.entry_fee_pct / 100
            network_fee = settings.network_fee_usd
            fee = swap_fee + network_fee
            total_cost = amount + fee
            if amount < 1.0 or total_cost > cash:
                continue
            execution_price = market.price_usd * (1 + settings.slippage_pct / 100)
            quantity = amount / execution_price
            if not math.isfinite(quantity) or quantity <= 0:
                continue
            cash -= total_cost
            fees_paid += fee
            positions[market.address] = {
                "symbol": market.symbol, "quantity": quantity,
                "entry_price": execution_price, "cost_basis": total_cost,
                "entry_fee": fee, "entry_swap_fee": swap_fee, "entry_network_fee": network_fee,
                "opened_at": timestamp.isoformat(),
                "opened_at_dt": timestamp, "last_price": market.price_usd,
            }

        liquidation_value = sum(max(0.0, p["quantity"] * p["last_price"] * (1 - settings.slippage_pct / 100) * (1 - settings.exit_fee_pct / 100) - settings.network_fee_usd) for p in positions.values())
        equity_curve.append(cash + liquidation_value)

    wins = [t for t in closed_trades if t["realized_pnl"] > 0]
    losses = [t for t in closed_trades if t["realized_pnl"] < 0]
    gross_profit = sum(t["realized_pnl"] for t in wins)
    gross_loss = abs(sum(t["realized_pnl"] for t in losses))
    peak = float(settings.starting_balance)
    max_drawdown = 0.0
    for equity in equity_curve:
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak * 100)
    realized_pnl = sum(t["realized_pnl"] for t in closed_trades)
    market_value = sum(p["quantity"] * p["last_price"] for p in positions.values())
    liquidation_value = sum(max(0.0, p["quantity"] * p["last_price"] * (1 - settings.slippage_pct / 100) * (1 - settings.exit_fee_pct / 100) - settings.network_fee_usd) for p in positions.values())
    return {
        "mode": "historical_replay_simulation",
        "snapshots": len(snapshots),
        "starting_balance": settings.starting_balance,
        "cash": cash,
        "open_positions": len(positions),
        "ending_equity_estimate": cash + liquidation_value,
        "open_positions_market_value": market_value,
        "open_positions_liquidation_value_estimate": liquidation_value,
        "closed_trade_count": len(closed_trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": (len(wins) / len(closed_trades) * 100) if closed_trades else 0.0,
        "realized_pnl": realized_pnl,
        "fees_paid_estimate": fees_paid,
        "profit_factor": (gross_profit / gross_loss) if gross_loss else (None if gross_profit == 0 else "infinite_no_losses"),
        "max_drawdown_pct": max_drawdown,
        "average_hold_seconds": (sum(t["hold_seconds"] for t in closed_trades) / len(closed_trades)) if closed_trades else 0.0,
        "closed_trades": closed_trades,
        "limitations": [
            "Results depend on the quality and coverage of supplied timestamped snapshots.",
            "No on-chain execution, MEV, failed transactions, or real pool-level slippage is simulated.",
            "Historical replay results do not predict future profitability.",
        ],
    }
