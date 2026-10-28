"""Chronological out-of-sample and parameter-sensitivity reports for paper replay."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile

from .backtest import load_snapshots, run_backtest
from .config import Settings


def _write_snapshots(path, snapshots):
    with Path(path).open("w", encoding="utf-8") as handle:
        for timestamp, markets in snapshots:
            record = {
                "timestamp": timestamp.isoformat(),
                "markets": [{
                    "address": m.address, "pair_address": m.pair_address,
                    "symbol": m.symbol, "name": m.name, "price_usd": m.price_usd,
                    "liquidity_usd": m.liquidity_usd, "volume_24h_usd": m.volume_24h_usd,
                    "buys_24h": m.buys_24h, "sells_24h": m.sells_24h,
                    "pair_created_at_ms": m.pair_created_at_ms,
                    "volume_5m_usd": m.volume_5m_usd,
                    "volume_1h_usd": m.volume_1h_usd,
                    "buys_5m": m.buys_5m,
                    "sells_5m": m.sells_5m,
                    "buys_1h": m.buys_1h,
                    "sells_1h": m.sells_1h,
                    "price_change_5m_pct": m.price_change_5m_pct,
                    "price_change_1h_pct": m.price_change_1h_pct,
                    "price_change_6h_pct": m.price_change_6h_pct,
                    "price_change_24h_pct": m.price_change_24h_pct,
                    "market_cap_usd": m.market_cap_usd,
                    "fdv_usd": m.fdv_usd,
                } for m in markets],
            }
            handle.write(json.dumps(record, allow_nan=False) + "\n")


def run_walk_forward(path, settings=None, folds=3, initial_train_fraction=0.5):
    """Evaluate a fixed strategy on successive future windows after a warm-up window.

    The baseline strategy has no learned parameters, so the warm-up segment is
    reserved as historical context, not used to fit or optimize the strategy.
    Each validation fold starts with a fresh simulated balance.
    """
    settings = settings or Settings()
    if not isinstance(folds, int) or isinstance(folds, bool) or folds < 1:
        raise ValueError("folds must be a positive integer")
    if not 0 < initial_train_fraction < 1:
        raise ValueError("initial_train_fraction must be between 0 and 1")
    snapshots = load_snapshots(path)
    warmup = max(1, int(len(snapshots) * initial_train_fraction))
    remaining = len(snapshots) - warmup
    if remaining < folds:
        raise ValueError("Not enough snapshots for the requested warm-up and validation folds")
    base, extra = divmod(remaining, folds)
    results = []
    cursor = warmup
    with tempfile.TemporaryDirectory() as tmp:
        for index in range(folds):
            size = base + (1 if index < extra else 0)
            validation = snapshots[cursor:cursor + size]
            cursor += size
            fold_path = Path(tmp, "fold-{}.jsonl".format(index + 1))
            _write_snapshots(fold_path, validation)
            report = run_backtest(fold_path, settings)
            results.append({
                "fold": index + 1,
                "validation_start": validation[0][0].isoformat(),
                "validation_end": validation[-1][0].isoformat(),
                "snapshots": report["snapshots"],
                "closed_trade_count": report["closed_trade_count"],
                "realized_pnl": report["realized_pnl"],
                "win_rate_pct": report["win_rate_pct"],
                "profit_factor": report["profit_factor"],
                "max_drawdown_pct": report["max_drawdown_pct"],
            })
    return {
        "mode": "chronological_walk_forward_simulation",
        "total_snapshots": len(snapshots),
        "warmup_snapshots": warmup,
        "strategy_parameters_optimized": False,
        "folds": results,
        "positive_pnl_folds": sum(f["realized_pnl"] > 0 for f in results),
        "limitations": [
            "The fixed baseline strategy is not trained on the warm-up segment.",
            "Each validation fold resets virtual cash and positions; trades do not carry between folds.",
            "Results are only as representative as the supplied historical snapshots and do not predict future profitability.",
        ],
    }


def run_parameter_robustness(path, settings=None):
    """Compare nearby thresholds without selecting or promoting a 'winner'."""
    settings = settings or Settings()
    scenarios = [
        ("score_minus_5", replace(settings, min_score=max(0.0, settings.min_score - 5))),
        ("baseline", settings),
        ("score_plus_5", replace(settings, min_score=min(100.0, settings.min_score + 5))),
        ("liquidity_minus_20pct", replace(settings, min_liquidity_usd=settings.min_liquidity_usd * 0.8)),
        ("liquidity_plus_20pct", replace(settings, min_liquidity_usd=settings.min_liquidity_usd * 1.2)),
    ]
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        snapshots = load_snapshots(path)
        input_path = Path(tmp, "snapshots.jsonl")
        _write_snapshots(input_path, snapshots)
        for name, scenario_settings in scenarios:
            report = run_backtest(input_path, scenario_settings)
            results.append({
                "scenario": name,
                "min_score": scenario_settings.min_score,
                "min_liquidity_usd": scenario_settings.min_liquidity_usd,
                "closed_trade_count": report["closed_trade_count"],
                "realized_pnl": report["realized_pnl"],
                "win_rate_pct": report["win_rate_pct"],
                "profit_factor": report["profit_factor"],
                "max_drawdown_pct": report["max_drawdown_pct"],
            })
    return {
        "mode": "parameter_sensitivity_simulation",
        "scenarios": results,
        "interpretation": "Sensitivity only, not optimization. Small samples and missing market regimes can make every scenario misleading.",
    }
