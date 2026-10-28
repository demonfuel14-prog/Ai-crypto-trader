"""Persistent paper portfolio. Atomic writes reduce corruption risk."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PaperTrader:
    def __init__(self, data_dir: str, starting_balance: float = 1000.0,
                 entry_fee_pct: float = 0.5, exit_fee_pct: float = 0.5,
                 slippage_pct: float = 1.0):
        self.directory = Path(data_dir)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.state_path = self.directory / "paper_state.json"
        self.entry_fee_pct = entry_fee_pct / 100
        self.exit_fee_pct = exit_fee_pct / 100
        self.slippage_pct = slippage_pct / 100
        if self.state_path.exists():
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
            self._validate_state()
        else:
            self.state = {"starting_balance": float(starting_balance),
                          "cash": float(starting_balance), "positions": {},
                          "trades": [], "created_at": utc_now()}
            self._save()

    def _validate_state(self):
        if not isinstance(self.state, dict) or not isinstance(self.state.get("positions"), dict) or not isinstance(self.state.get("trades"), list):
            raise ValueError("Paper state file has an invalid schema")
        for key in ("starting_balance", "cash"):
            if not isinstance(self.state.get(key), (int, float)) or self.state[key] < 0:
                raise ValueError(f"Paper state has invalid {key}")

    def _save(self):
        fd, temp_path = tempfile.mkstemp(prefix="paper_state_", suffix=".tmp", dir=self.directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.state, handle, indent=2, sort_keys=True)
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
        if market.address in self.positions or usd_amount <= 0 or usd_amount > self.cash:
            return False
        entry_price = market.price_usd * (1 + self.slippage_pct)
        fee = usd_amount * self.entry_fee_pct
        total_cost = usd_amount + fee
        if total_cost > self.cash:
            return False
        quantity = usd_amount / entry_price
        self.state["cash"] = round(self.cash - total_cost, 8)
        self.positions[market.address] = {
            "address": market.address, "pair_address": market.pair_address,
            "symbol": market.symbol, "name": market.name,
            "entry_price": entry_price, "quantity": quantity,
            "cost_basis": total_cost, "entry_fee": fee,
            "opened_at": utc_now(), "last_price": market.price_usd,
        }
        self.state["trades"].append({"timestamp": utc_now(), "side": "buy",
            "address": market.address, "symbol": market.symbol, "price": entry_price,
            "quantity": quantity, "notional_usd": usd_amount, "fee_usd": fee,
            "realized_pnl": 0.0})
        self._save()
        return True

    def mark(self, market):
        position = self.positions.get(market.address)
        if position:
            position["last_price"] = market.price_usd
            self._save()

    def sell(self, address: str, current_price: float, reason: str) -> bool:
        position = self.positions.get(address)
        if not position or current_price <= 0:
            return False
        execution_price = current_price * (1 - self.slippage_pct)
        gross = position["quantity"] * execution_price
        fee = gross * self.exit_fee_pct
        proceeds = max(0.0, gross - fee)
        pnl = proceeds - float(position["cost_basis"])
        self.state["cash"] = round(self.cash + proceeds, 8)
        self.state["trades"].append({"timestamp": utc_now(), "side": "sell",
            "address": address, "symbol": position["symbol"], "price": execution_price,
            "quantity": position["quantity"], "notional_usd": gross, "fee_usd": fee,
            "realized_pnl": pnl, "reason": reason})
        del self.positions[address]
        self._save()
        return True

    def summary(self) -> dict:
        unrealized = 0.0
        market_value = 0.0
        for p in self.positions.values():
            value = float(p["quantity"]) * float(p.get("last_price", p["entry_price"]))
            market_value += value
            unrealized += value - float(p["cost_basis"])
        realized = sum(float(t.get("realized_pnl", 0)) for t in self.state["trades"] if t.get("side") == "sell")
        return {"starting_balance": self.state["starting_balance"], "cash": self.cash,
                "open_positions": len(self.positions), "market_value": market_value,
                "unrealized_pnl_estimate": unrealized, "realized_pnl": realized,
                "equity_estimate": self.cash + market_value}
