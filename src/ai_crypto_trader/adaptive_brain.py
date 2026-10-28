"""Persistent, conservative learning loop for the paper-trading agent.

Learns from the bot's own completed paper trades and entry-time market features.
It is not a predictive ML model; it reports evidence and only adjusts the score
threshold after a minimum sample and a chronological holdout check.
"""
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import tempfile


def _now():
    return datetime.now(timezone.utc).isoformat()


def _number(value, default=0.0):
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError, OverflowError):
        return default


class AdaptiveBrain:
    """Keeps trade memory, reports lessons, and cautiously tunes entry score."""

    VERSION = 1
    MIN_CLOSED_FOR_TUNING = 40
    MIN_HOLDOUT_PER_CANDIDATE = 8
    SCORE_CANDIDATES = (50.0, 55.0, 60.0, 65.0, 70.0, 75.0)

    def __init__(self, data_dir, initial_min_score=65.0):
        self.path = Path(data_dir) / "adaptive_brain.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            try:
                self.state = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(self.state, dict):
                    raise ValueError("brain state must be an object")
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                raise ValueError(f"Adaptive brain state cannot be read safely: {exc}") from exc
            self.state.setdefault("version", self.VERSION)
            self.state.setdefault("open_entries", {})
            self.state.setdefault("closed_trades", [])
            self.state.setdefault("events", [])
            self.state.setdefault("active_min_score", float(initial_min_score))
            self.state.setdefault("last_analysis", {})
            # If this is an old, unqualified brain with too little evidence to have
            # tuned safely, follow the current configured baseline instead of
            # silently keeping a stale hard-coded threshold from an earlier version.
            prior_analysis = self.state.get("last_analysis", {})
            feature_closes = sum(
                1 for trade in self.state.get("closed_trades", [])
                if isinstance(trade, dict)
                and not trade.get("entry_memory_missing", False)
                and _number(trade.get("entry_score")) > 0
            )
            if (not self.state.get("events") and not prior_analysis.get("last_change")
                    and feature_closes < self.MIN_CLOSED_FOR_TUNING
                    and self.active_min_score != float(initial_min_score)):
                self.state["active_min_score"] = float(initial_min_score)
                self._save()
        else:
            self.state = {
                "version": self.VERSION,
                "created_at": _now(),
                "open_entries": {},
                "closed_trades": [],
                "events": [],
                "active_min_score": float(initial_min_score),
                "last_analysis": {},
            }
            self._save()

    def _save(self):
        fd, name = tempfile.mkstemp(prefix="adaptive_brain_", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.state, handle, indent=2, allow_nan=False)
                handle.flush()
            Path(name).replace(self.path)
        finally:
            Path(name).unlink(missing_ok=True)

    @property
    def active_min_score(self):
        return _number(self.state.get("active_min_score"), 65.0)

    def record_entry(self, market, score, reasons):
        """Remember the market conditions that actually led to an entry."""
        self.state["open_entries"][market.address] = {
            "address": market.address,
            "symbol": market.symbol,
            "entered_at": _now(),
            "entry_score": _number(score),
            "entry_price": _number(market.price_usd),
            "features": {
                "liquidity_usd": _number(market.liquidity_usd),
                "volume_24h_usd": _number(market.volume_24h_usd),
                "volume_1h_usd": _number(getattr(market, "volume_1h_usd", 0)),
                "volume_5m_usd": _number(getattr(market, "volume_5m_usd", 0)),
                "buys_24h": _number(market.buys_24h),
                "sells_24h": _number(market.sells_24h),
                "buys_1h": _number(getattr(market, "buys_1h", 0)),
                "sells_1h": _number(getattr(market, "sells_1h", 0)),
                "buys_5m": _number(getattr(market, "buys_5m", 0)),
                "sells_5m": _number(getattr(market, "sells_5m", 0)),
                "price_change_5m_pct": _number(market.price_change_5m_pct),
                "price_change_1h_pct": _number(market.price_change_1h_pct),
                "price_change_6h_pct": _number(market.price_change_6h_pct),
                "price_change_24h_pct": _number(market.price_change_24h_pct),
                "market_cap_usd": _number(getattr(market, "market_cap_usd", 0)),
                "fdv_usd": _number(getattr(market, "fdv_usd", 0)),
            },
            "entry_reasons": list(reasons),
            "strategy_score_threshold": self.active_min_score,
        }
        self._save()

    def record_exit(self, address, pnl, cost_basis, reason):
        """Attach a closed trade outcome to the conditions observed at entry."""
        entry = self.state.get("open_entries", {}).pop(address, None)
        missing_entry_memory = entry is None
        if entry is None:
            entry = {"address": address, "symbol": address, "features": {}, "entry_score": 0.0,
                     "entered_at": None, "entry_reasons": [], "strategy_score_threshold": self.active_min_score}
        basis = max(_number(cost_basis), 0.00000001)
        record = dict(entry)
        record.update({
            "closed_at": _now(),
            "realized_pnl_usd": _number(pnl),
            "return_pct_after_costs": _number(pnl) / basis * 100.0,
            "exit_reason": str(reason)[:200],
            "cost_basis_usd": basis,
            "won": _number(pnl) > 0,
            "entry_memory_missing": missing_entry_memory,
        })
        self.state["closed_trades"].append(record)
        # Keep persistent learning memory bounded.
        self.state["closed_trades"] = self.state["closed_trades"][-2000:]
        self._analyze_and_tune()
        self._save()

    def _evaluate_threshold(self, trades, threshold):
        eligible = [t for t in trades if _number(t.get("entry_score")) >= threshold]
        if not eligible:
            return {"threshold": threshold, "trades": 0, "net_pnl_usd": 0.0,
                    "avg_return_pct": 0.0, "win_rate_pct": 0.0}
        pnls = [_number(t.get("realized_pnl_usd")) for t in eligible]
        returns = [_number(t.get("return_pct_after_costs")) for t in eligible]
        return {
            "threshold": threshold,
            "trades": len(eligible),
            "net_pnl_usd": round(sum(pnls), 6),
            "avg_return_pct": round(sum(returns) / len(returns), 6),
            "win_rate_pct": round(sum(1 for p in pnls if p > 0) / len(pnls) * 100, 3),
        }

    def _analyze_and_tune(self):
        all_trades = self.state["closed_trades"]
        # Legacy closes without matching entry-time features still count in portfolio
        # statistics, but must not contaminate threshold comparisons.
        trades = [
            trade for trade in all_trades
            if not trade.get("entry_memory_missing", False)
            and _number(trade.get("entry_score")) > 0
        ]
        count = len(trades)
        all_pnls = [_number(t.get("realized_pnl_usd")) for t in all_trades]
        wins = [p for p in all_pnls if p > 0]
        losses = [p for p in all_pnls if p < 0]
        gross_profit = sum(wins)
        gross_loss = abs(sum(losses))
        summary = {
            "updated_at": _now(),
            "closed_trades": len(all_trades),
            "learning_sample_trades": count,
            "wins": len(wins),
            "losses": len(losses),
            "breakeven": len(all_trades) - len(wins) - len(losses),
            "realized_pnl_usd": round(sum(all_pnls), 6),
            "win_rate_pct": round(len(wins) / len(all_pnls) * 100, 3) if all_pnls else 0.0,
            "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss else (None if not gross_profit else "infinite"),
            "avg_return_pct": round(sum(_number(t.get("return_pct_after_costs")) for t in all_trades) / len(all_trades), 4) if all_trades else 0.0,
            "active_min_score": self.active_min_score,
            "tuning_status": "collecting evidence",
            "threshold_comparison": [],
            "insights": [],
            "last_change": self.state.get("last_analysis", {}).get("last_change"),
        }
        if count:
            # Outcome patterns are descriptive, not proof of causation.
            for label, predicate in (
                ("positive 1h momentum", lambda f: _number(f.get("price_change_1h_pct")) > 0.5),
                ("negative 1h momentum", lambda f: _number(f.get("price_change_1h_pct")) < -5),
                ("strong 24h buy imbalance", lambda f: _number(f.get("buys_24h")) > 0 and _number(f.get("buys_24h")) / max(1, _number(f.get("buys_24h")) + _number(f.get("sells_24h"))) >= 0.58),
                ("extreme 5m spike", lambda f: _number(f.get("price_change_5m_pct")) > 8),
                ("liquidity at least $50k", lambda f: _number(f.get("liquidity_usd")) >= 50000),
            ):
                group = [t for t in trades if predicate(t.get("features", {}))]
                if len(group) >= 5:
                    group_return = sum(_number(t.get("return_pct_after_costs")) for t in group) / len(group)
                    summary["insights"].append({
                        "pattern": label, "sample_size": len(group),
                        "win_rate_pct": round(sum(1 for t in group if _number(t.get("realized_pnl_usd")) > 0) / len(group) * 100, 2),
                        "avg_return_pct": round(group_return, 3),
                    })
            summary["insights"].sort(key=lambda x: (x["avg_return_pct"], x["sample_size"]))
        if count < self.MIN_CLOSED_FOR_TUNING:
            summary["tuning_status"] = (
                f"learning; need {self.MIN_CLOSED_FOR_TUNING - count} more feature-matched closed trades before testing changes"
            )
            self.state["last_analysis"] = summary
            return

        split = max(1, int(count * 0.7))
        train, holdout = trades[:split], trades[split:]
        current = self.active_min_score
        candidates = []
        for threshold in self.SCORE_CANDIDATES:
            train_result = self._evaluate_threshold(train, threshold)
            test_result = self._evaluate_threshold(holdout, threshold)
            candidates.append({"threshold": threshold, "train": train_result, "holdout": test_result})
        summary["threshold_comparison"] = candidates
        baseline = next((c for c in candidates if c["threshold"] == current), None)
        if baseline is None:
            baseline = min(candidates, key=lambda c: abs(c["threshold"] - current))
        qualified = [
            c for c in candidates
            if c["threshold"] != current
            and c["holdout"]["trades"] >= self.MIN_HOLDOUT_PER_CANDIDATE
            and c["train"]["trades"] >= 10
            and c["holdout"]["avg_return_pct"] > baseline["holdout"]["avg_return_pct"]
            and c["holdout"]["win_rate_pct"] >= baseline["holdout"]["win_rate_pct"] - 5
        ]
        if not qualified:
            summary["tuning_status"] = "no change: no alternative score threshold beat the baseline on holdout data"
        else:
            best = max(qualified, key=lambda c: (
                c["holdout"]["avg_return_pct"], c["holdout"]["win_rate_pct"],
                c["holdout"]["trades"]))
            old = current
            self.state["active_min_score"] = float(best["threshold"])
            summary["active_min_score"] = float(best["threshold"])
            summary["tuning_status"] = "score threshold updated after chronological holdout comparison"
            change = {"at": _now(), "from": old, "to": float(best["threshold"]),
                      "reason": "higher average after-cost return on chronological holdout, with win rate guardrail",
                      "holdout_trades": best["holdout"]["trades"],
                      "holdout_avg_return_pct": best["holdout"]["avg_return_pct"]}
            self.state["events"].append(change)
            self.state["events"] = self.state["events"][-200:]
            summary["last_change"] = change
        self.state["last_analysis"] = summary

    def report(self):
        if not self.state.get("last_analysis"):
            self._analyze_and_tune()
        summary = dict(self.state["last_analysis"])
        summary["active_min_score"] = self.active_min_score
        summary["open_positions_tracked"] = len(self.state.get("open_entries", {}))
        summary["closed_trades"] = len(self.state.get("closed_trades", []))
        summary["recent_changes"] = self.state.get("events", [])[-10:]
        return summary
