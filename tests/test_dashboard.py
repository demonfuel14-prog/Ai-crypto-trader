import json
import tempfile
import unittest
from pathlib import Path

from ai_crypto_trader.dashboard import render_dashboard, start_dashboard


class DashboardTests(unittest.TestCase):
    def test_dashboard_is_read_only_and_shows_paper_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "paper_state.json").write_text(json.dumps({
                "starting_balance": 1000, "cash": 975,
                "positions": {"mintA": {"symbol": "<TEST>", "entry_price": 2,
                    "quantity": 12, "last_price": 2.1, "cost_basis": 25}},
                "trades": [{"timestamp": "2026-10-28T12:00:00+00:00", "side": "sell", "address": "mintA", "symbol": "SAFE", "price": 2.1, "quantity": 12, "notional_usd": 25, "fee_usd": 0.1, "realized_pnl": 1, "reason": "take profit"}]
            }), encoding="utf-8")
            Path(tmp, "runtime_status.json").write_text(json.dumps({
                "process_status": "running", "scan_status": "successful",
                "markets": 3, "entries": 1, "exits": 0,
                "data_freshness": "upstream age unavailable"
            }), encoding="utf-8")
            html = render_dashboard(tmp)
            self.assertIn("PAPER MODE", html)
            self.assertIn("running", html)
            self.assertIn("upstream age unavailable", html)
            self.assertIn("&lt;TEST&gt;", html)
            self.assertIn("Open paper positions", html)
            self.assertIn("Recent paper activity", html)
            self.assertIn("SAFE", html)
            self.assertIn("take profit", html)


    def test_dashboard_shows_profitability_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "paper_state.json").write_text(json.dumps({
                "starting_balance": 1000, "cash": 990, "positions": {},
                "trades": [
                    {"side": "buy", "fee_usd": 0.25, "realized_pnl": 0},
                    {"side": "sell", "fee_usd": 0.25, "realized_pnl": 10},
                    {"side": "buy", "fee_usd": 0.25, "realized_pnl": 0},
                    {"side": "sell", "fee_usd": 0.25, "realized_pnl": -5},
                ],
            }), encoding="utf-8")
            Path(tmp, "runtime_status.json").write_text(json.dumps({
                "process_status": "running", "equity_history": [
                    {"equity": 1000}, {"equity": 950}, {"equity": 980}
                ],
            }), encoding="utf-8")
            html = render_dashboard(tmp)
            self.assertIn("Closed trades", html)
            self.assertIn("50.0%", html)
            self.assertIn("2.00", html)
            self.assertIn("5.00%", html)
            self.assertIn("USD 1.00", html)

    def test_dashboard_renders_adaptive_brain_values_without_placeholders(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "adaptive_brain.json").write_text(json.dumps({
                "active_min_score": 65.0,
                "open_entries": {},
                "closed_trades": [],
                "events": [],
                "last_analysis": {
                    "closed_trades": 7,
                    "learning_sample_trades": 5,
                    "active_min_score": 65.0,
                    "tuning_status": "learning; need 33 more closed trades before testing changes",
                    "insights": [],
                },
            }), encoding="utf-8")
            html = render_dashboard(tmp)
            self.assertIn('Closed trades / learning samples</span><b data-live="brain-closed">7 / 5</b>', html)
            self.assertIn('Active entry score threshold</span><b data-live="brain-score">65.0</b>', html)
            self.assertIn("need 33 more closed trades", html)
            for placeholder in ("BRAINCLOSED", "BRAINSAMPLES", "BRAINSCORE", "BRAINTUNING", "BRAININSIGHTS"):
                self.assertNotIn(placeholder, html)
            self.assertNotIn(r"\\n<div", html)

    def test_dashboard_shows_total_pnl_chart_and_visible_stop_take_profit(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "paper_state.json").write_text(json.dumps({
                "starting_balance": 1000, "cash": 975,
                "positions": {"mintA": {"address": "mintA", "symbol": "TEST",
                    "entry_price": 2.0, "quantity": 12, "last_price": 2.1,
                    "cost_basis": 25}},
                "trades": [],
            }), encoding="utf-8")
            Path(tmp, "runtime_status.json").write_text(json.dumps({
                "process_status": "running", "stop_loss_pct": 10, "take_profit_pct": 20,
                "daily_loss_limit_usd": 50, "position_size_usd": 25, "max_open_positions": 3,
                "equity_history": [{"equity": 1000}, {"equity": 980}, {"equity": 1005}],
            }), encoding="utf-8")
            html = render_dashboard(tmp)
            self.assertIn("Total P&amp;L", html)
            self.assertIn("Total portfolio P&amp;L", html)
            self.assertIn('data-live="pnl-chart"', html)
            self.assertIn("Stop loss", html)
            self.assertIn("Take profit", html)
            self.assertIn("$1.80000000", html)
            self.assertIn("$2.40000000", html)
            self.assertIn("setInterval(refreshLiveData,5000)", html)
            self.assertNotIn('http-equiv="refresh"', html)
            self.assertIn("Daily loss limit", html)

    def test_dashboard_rejects_non_localhost_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "localhost"):
                start_dashboard(tmp, host="0.0.0.0")


if __name__ == "__main__":
    unittest.main()
