"""Persistent paper portfolio with fail-closed ledger validation."""
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import tempfile


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def archive_existing_run_state(data_dir: str) -> str | None:
    """Safely archive state from a previous paper run before starting a clean one.

    Copies all related run-state files before deleting any originals, so a copy
    failure leaves the active files intact. Historical archives are never removed.
    """
    directory = Path(data_dir)
    filenames = (
        "paper_state.json",
        "adaptive_brain.json",
        "runtime_status.json",
        "market_snapshots.jsonl",
    )
    existing = [directory / name for name in filenames if (directory / name).is_file()]
    if not existing:
        return None

    archives = directory / "archives"
    archives.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    archive_dir = archives / f"paper-run-{stamp}"
    archive_dir.mkdir(parents=False, exist_ok=False)

    # Complete every backup before removing any source file.
    for source in existing:
        shutil.copy2(source, archive_dir / source.name)
    for source in existing:
        source.unlink()
    return str(archive_dir)


def _finite_number(value) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, TypeError, ValueError):
        return False


class PaperTrader:
    def __init__(self, data_dir: str, starting_balance: float = 100.0,
                 entry_fee_pct: float = 0.5, exit_fee_pct: float = 0.5,
                 slippage_pct: float = 1.0, network_fee_usd: float = 0.01):
        for name, value in (("starting_balance", starting_balance),
                            ("entry_fee_pct", entry_fee_pct),
                            ("exit_fee_pct", exit_fee_pct),
                            ("slippage_pct", slippage_pct), ("network_fee_usd", network_fee_usd)):
            if not _finite_number(value) or value < 0:
                raise ValueError(f"{name} must be a finite non-negative number")
        if starting_balance <= 0:
            raise ValueError("starting_balance must be positive")
        if slippage_pct >= 100:
            raise ValueError("slippage_pct must be less than 100")
        self.directory = Path(data_dir)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.state_path = self.directory / "paper_state.json"
        self.entry_fee_pct = entry_fee_pct / 100
        self.exit_fee_pct = exit_fee_pct / 100
        self.slippage_pct = slippage_pct / 100
        self.network_fee_usd = float(network_fee_usd)
        if self.state_path.exists():
            try:
                self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError(f"Paper state file cannot be read safely: {exc}") from exc
            self._validate_state()
        else:
            self.state = {"starting_balance": float(starting_balance),
                          "cash": float(starting_balance), "positions": {},
                          "trades": [], "created_at": utc_now()}
            self._save()

    def _validate_state(self):
        if not isinstance(self.state, dict):
            raise ValueError("Paper state must be a JSON object")
        if not isinstance(self.state.get("positions"), dict) or not isinstance(self.state.get("trades"), list):
            raise ValueError("Paper state has an invalid schema")
        for key in ("starting_balance", "cash"):
            value = self.state.get(key)
            if not _finite_number(value) or value < 0:
                raise ValueError(f"Paper state has invalid {key}")
        if self.state["starting_balance"] <= 0:
            raise ValueError("Paper state starting_balance must be positive")

        position_numeric = ("entry_price", "quantity", "cost_basis", "entry_fee", "last_price")
        for address, position in self.state["positions"].items():
            if not isinstance(address, str) or not isinstance(position, dict):
                raise ValueError("Paper state contains an invalid position")
            if position.get("address") != address:
                raise ValueError("Paper position address does not match its key")
            for field in ("pair_address", "symbol", "name", "opened_at"):
                if not isinstance(position.get(field), str) or not position[field]:
                    raise ValueError(f"Paper position has invalid {field}")
            for field in position_numeric:
                value = position.get(field)
                if not _finite_number(value):
                    raise ValueError(f"Paper position has invalid {field}")
            if position["entry_price"] <= 0 or position["last_price"] <= 0 or position["quantity"] <= 0:
                raise ValueError("Paper position price and quantity must be positive")
            if position["cost_basis"] < 0 or position["entry_fee"] < 0:
                raise ValueError("Paper position costs cannot be negative")

        trade_numeric = ("price", "quantity", "notional_usd", "fee_usd", "realized_pnl")
        for trade in self.state["trades"]:
            if not isinstance(trade, dict) or trade.get("side") not in ("buy", "sell"):
                raise ValueError("Paper ledger contains an invalid trade")
            if not isinstance(trade.get("timestamp"), str) or not trade["timestamp"]:
                raise ValueError("Paper ledger trade has invalid timestamp")
            for field in ("address", "symbol"):
                if not isinstance(trade.get(field), str) or not trade[field]:
                    raise ValueError(f"Paper ledger trade has invalid {field}")
            for field in trade_numeric:
                if not _finite_number(trade.get(field)):
                    raise ValueError(f"Paper ledger trade has invalid {field}")
            if trade["price"] <= 0 or trade["quantity"] <= 0:
                raise ValueError("Paper ledger trade price and quantity must be positive")
            if trade["notional_usd"] < 0 or trade["fee_usd"] < 0:
                raise ValueError("Paper ledger notional and fees cannot be negative")

        self._assert_accounting_invariant()

    def _assert_accounting_invariant(self):
        """Cash + open cost basis must equal start balance + realized PnL."""
        realized = sum(float(t["realized_pnl"]) for t in self.state["trades"]
                       if t["side"] == "sell")
        open_cost = sum(float(p["cost_basis"]) for p in self.state["positions"].values())
        actual = float(self.state["cash"]) + open_cost
        expected = float(self.state["starting_balance"]) + realized
        if not math.isclose(actual, expected, rel_tol=1e-8, abs_tol=1e-5):
            raise ValueError(
                "Paper ledger accounting invariant failed: cash + open cost basis "
                "does not equal starting balance + realized PnL"
            )

    def _save(self):
        fd, temp_path = tempfile.mkstemp(prefix="paper_state_", suffix=".tmp", dir=self.directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.state, handle, indent=2, sort_keys=True, allow_nan=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.state_path)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    @property
    def positions(self):
        return self.state["positions"]

    @property
    def cash(self) -> float:
        return float(self.state["cash"])

    def daily_realized_pnl(self) -> float:
        today = datetime.now(timezone.utc).date().isoformat()
        return sum(float(t.get("realized_pnl", 0)) for t in self.state["trades"]
                   if t.get("side") == "sell" and str(t.get("timestamp", "")).startswith(today))

    def buy(self, market, usd_amount: float) -> bool:
        if not _finite_number(usd_amount) or market.address in self.positions or usd_amount <= 0 or usd_amount > self.cash:
            return False
        if not _finite_number(market.price_usd) or market.price_usd <= 0:
            return False
        entry_price = market.price_usd * (1 + self.slippage_pct)
        swap_fee = usd_amount * self.entry_fee_pct
        network_fee = self.network_fee_usd
        fee = swap_fee + network_fee
        total_cost = usd_amount + fee
        if not math.isfinite(total_cost) or total_cost > self.cash:
            return False
        quantity = usd_amount / entry_price
        if not math.isfinite(quantity) or quantity <= 0:
            return False
        self.state["cash"] = round(self.cash - total_cost, 8)
        self.positions[market.address] = {
            "address": market.address, "pair_address": market.pair_address,
            "symbol": market.symbol, "name": market.name,
            "entry_price": entry_price, "quantity": quantity,
            "cost_basis": total_cost, "entry_fee": fee,
            "entry_swap_fee_usd": swap_fee, "entry_network_fee_usd": network_fee,
            "opened_at": utc_now(), "last_price": market.price_usd,
        }
        self.state["trades"].append({"timestamp": utc_now(), "side": "buy",
            "address": market.address, "symbol": market.symbol, "price": entry_price,
            "quantity": quantity, "notional_usd": usd_amount, "fee_usd": fee,
            "swap_fee_usd": swap_fee, "network_fee_usd": network_fee,
            "realized_pnl": 0.0})
        self._assert_accounting_invariant()
        self._save()
        return True

    def mark(self, market):
        position = self.positions.get(market.address)
        if position and _finite_number(market.price_usd) and market.price_usd > 0:
            position["last_price"] = market.price_usd
            self._save()

    def sell(self, address: str, current_price: float, reason: str) -> bool:
        position = self.positions.get(address)
        if not position or not _finite_number(current_price) or current_price <= 0:
            return False
        execution_price = current_price * (1 - self.slippage_pct)
        if not math.isfinite(execution_price) or execution_price <= 0:
            return False
        gross = position["quantity"] * execution_price
        swap_fee = gross * self.exit_fee_pct
        network_fee = self.network_fee_usd
        fee = swap_fee + network_fee
        proceeds = max(0.0, gross - fee)
        pnl = proceeds - float(position["cost_basis"])
        if not all(math.isfinite(value) for value in (gross, fee, proceeds, pnl)):
            return False
        self.state["cash"] = round(self.cash + proceeds, 8)
        self.state["trades"].append({"timestamp": utc_now(), "side": "sell",
            "address": address, "symbol": position["symbol"], "price": execution_price,
            "quantity": position["quantity"], "notional_usd": gross, "fee_usd": fee,
            "realized_pnl": pnl, "reason": reason,
            "swap_fee_usd": swap_fee, "network_fee_usd": network_fee})
        del self.positions[address]
        self._assert_accounting_invariant()
        self._save()
        return True

    def summary(self) -> dict:
        unrealized = 0.0
        market_value = 0.0
        liquidation_value = 0.0
        estimated_exit_costs = 0.0
        for p in self.positions.values():
            value = float(p["quantity"]) * float(p.get("last_price", p["entry_price"]))
            exit_gross = float(p["quantity"]) * float(p.get("last_price", p["entry_price"])) * (1 - self.slippage_pct)
            exit_swap_fee = exit_gross * self.exit_fee_pct
            exit_costs = exit_swap_fee + self.network_fee_usd
            net_liquidation = max(0.0, exit_gross - exit_costs)
            market_value += value
            liquidation_value += net_liquidation
            estimated_exit_costs += value - net_liquidation
            unrealized += net_liquidation - float(p["cost_basis"])
        realized = sum(float(t.get("realized_pnl", 0)) for t in self.state["trades"] if t.get("side") == "sell")
        return {"starting_balance": self.state["starting_balance"], "cash": self.cash,
                "open_positions": len(self.positions), "market_value": market_value,
                "liquidation_value_estimate": liquidation_value,
                "estimated_exit_costs": estimated_exit_costs,
                "unrealized_pnl_estimate": unrealized, "realized_pnl": realized,
                "equity_estimate": self.cash + liquidation_value}
