import tempfile
import unittest
from pathlib import Path
from ai_crypto_trader.market_data import Market
from ai_crypto_trader.paper_trader import PaperTrader, archive_existing_run_state


def market(price=2.0):
    return Market("mintA", "pairA", "TEST", "Test", price, 20000, 20000, 30, 10, 123)


class PaperTraderTests(unittest.TestCase):
    def test_fresh_run_archives_all_previous_state_before_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            names = ("paper_state.json", "adaptive_brain.json", "runtime_status.json", "market_snapshots.jsonl")
            for name in names:
                Path(tmp, name).write_text(name, encoding="utf-8")
            archive = archive_existing_run_state(tmp)
            self.assertIsNotNone(archive)
            self.assertTrue(Path(archive).is_dir())
            for name in names:
                self.assertFalse(Path(tmp, name).exists())
                self.assertEqual(Path(archive, name).read_text(encoding="utf-8"), name)

    def test_fresh_run_without_existing_state_is_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(archive_existing_run_state(tmp))
    def test_buy_sell_and_restart_persist_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            trader = PaperTrader(tmp, 1000, entry_fee_pct=0.5, exit_fee_pct=0.5, slippage_pct=0, network_fee_usd=0)
            self.assertTrue(trader.buy(market(), 25))
            self.assertAlmostEqual(trader.cash, 974.875)
            trader.mark(market(3))
            self.assertTrue(trader.sell("mintA", 3, "test exit"))
            self.assertEqual(len(trader.positions), 0)
            expected = trader.summary()["realized_pnl"]
            restored = PaperTrader(tmp, 1000, entry_fee_pct=0.5, exit_fee_pct=0.5, slippage_pct=0, network_fee_usd=0)
            self.assertAlmostEqual(restored.summary()["realized_pnl"], expected)
            self.assertEqual(len(restored.state["trades"]), 2)


    def test_restart_ignores_orphaned_temporary_write_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            trader = PaperTrader(tmp, 1000, 0, 0, 0, 0)
            self.assertTrue(trader.buy(market(), 25))
            Path(tmp, "paper_state_interrupted.tmp").write_text('{"partial":', encoding="utf-8")
            restored = PaperTrader(tmp, 1000, 0, 0, 0, 0)
            self.assertAlmostEqual(restored.cash, 975)
            self.assertEqual(len(restored.positions), 1)
            self.assertEqual(len(restored.state["trades"]), 1)


    def test_network_fees_are_charged_on_entry_and_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            trader = PaperTrader(tmp, 100, entry_fee_pct=0.5, exit_fee_pct=0.5,
                                 slippage_pct=0, network_fee_usd=0.01)
            self.assertTrue(trader.buy(market(price=1), 10))
            self.assertAlmostEqual(trader.cash, 89.94)
            self.assertAlmostEqual(trader.positions["mintA"]["cost_basis"], 10.06)
            self.assertTrue(trader.sell("mintA", 1, "test exit"))
            self.assertAlmostEqual(trader.cash, 99.88)
            self.assertAlmostEqual(trader.summary()["realized_pnl"], -0.12)
            self.assertAlmostEqual(trader.state["trades"][0]["network_fee_usd"], 0.01)
            self.assertAlmostEqual(trader.state["trades"][1]["network_fee_usd"], 0.01)

    def test_open_position_equity_uses_estimated_net_liquidation_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            trader = PaperTrader(tmp, 100, entry_fee_pct=0.5, exit_fee_pct=0.5,
                                 slippage_pct=0, network_fee_usd=0.01)
            self.assertTrue(trader.buy(market(price=1), 10))
            summary = trader.summary()
            self.assertAlmostEqual(summary["market_value"], 10)
            self.assertAlmostEqual(summary["liquidation_value_estimate"], 9.94)
            self.assertAlmostEqual(summary["unrealized_pnl_estimate"], -0.12)
            self.assertAlmostEqual(summary["equity_estimate"], 99.88)

    def test_atomic_save_cleans_its_temporary_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            trader = PaperTrader(tmp, 1000, 0, 0, 0)
            self.assertTrue(trader.buy(market(), 25))
            self.assertEqual(list(Path(tmp).glob("paper_state_*.tmp")), [])

    def test_duplicate_buy_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            trader = PaperTrader(tmp, 1000, slippage_pct=0)
            self.assertTrue(trader.buy(market(), 25))
            self.assertFalse(trader.buy(market(), 25))

    def test_invalid_state_schema_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "paper_state.json").write_text('{"positions": [], "trades": []}', encoding="utf-8")
            with self.assertRaises(ValueError):
                PaperTrader(tmp)

    def test_non_finite_cash_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "paper_state.json").write_text(
                '{"starting_balance": 1000, "cash": NaN, "positions": {}, "trades": []}',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "cash"):
                PaperTrader(tmp)

    def test_accounting_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "paper_state.json").write_text(
                '{"starting_balance": 1000, "cash": 900, "positions": {}, "trades": []}',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "accounting invariant"):
                PaperTrader(tmp)

    def test_non_finite_order_amount_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            trader = PaperTrader(tmp, 1000, slippage_pct=0)
            self.assertFalse(trader.buy(market(), float("nan")))
            self.assertEqual(trader.cash, 1000)
            self.assertEqual(len(trader.positions), 0)


if __name__ == "__main__":
    unittest.main()
