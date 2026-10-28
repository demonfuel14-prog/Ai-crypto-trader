import tempfile
import unittest
from pathlib import Path
from ai_crypto_trader.market_data import Market
from ai_crypto_trader.paper_trader import PaperTrader


def market(price=2.0):
    return Market("mintA", "pairA", "TEST", "Test", price, 20000, 20000, 30, 10, 123)


class PaperTraderTests(unittest.TestCase):
    def test_buy_sell_and_restart_persist_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            trader = PaperTrader(tmp, 1000, entry_fee_pct=0.5, exit_fee_pct=0.5, slippage_pct=0)
            self.assertTrue(trader.buy(market(), 25))
            self.assertAlmostEqual(trader.cash, 974.875)
            trader.mark(market(3))
            self.assertTrue(trader.sell("mintA", 3, "test exit"))
            self.assertEqual(len(trader.positions), 0)
            expected = trader.summary()["realized_pnl"]
            restored = PaperTrader(tmp, 1000, entry_fee_pct=0.5, exit_fee_pct=0.5, slippage_pct=0)
            self.assertAlmostEqual(restored.summary()["realized_pnl"], expected)
            self.assertEqual(len(restored.state["trades"]), 2)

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


if __name__ == "__main__":
    unittest.main()
