import json
import tempfile
import unittest
from pathlib import Path
from ai_crypto_trader.config import Settings
from ai_crypto_trader.engine import TradingEngine
from ai_crypto_trader.market_data import Market, MarketDataError
from ai_crypto_trader.paper_trader import PaperTrader


def market(price=10.0, address="mintA"):
    return Market(address, "pairA", "TEST", "Test", price, 25000, 30000, 30, 10, 123)


class FakeClient:
    def __init__(self, markets=None, error=False):
        self.markets = markets or []
        self.error = error
    def fetch_markets(self):
        if self.error:
            raise MarketDataError("simulated upstream outage")
        return self.markets


class EngineTests(unittest.TestCase):
    def test_cycle_does_not_reenter_token_after_take_profit(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(data_dir=tmp, position_size_usd=25, max_open_positions=3,
                min_liquidity_usd=15000, min_volume_24h_usd=10000, min_score=60,
                stop_loss_pct=10, take_profit_pct=20, daily_loss_limit_usd=50,
                entry_fee_pct=0, exit_fee_pct=0, slippage_pct=0)
            trader = PaperTrader(tmp, 1000, 0, 0, 0)
            self.assertTrue(trader.buy(market(price=10), 25))
            engine = TradingEngine(settings, trader, FakeClient([market(price=12)]))
            result = engine.cycle()
            self.assertEqual(result["exits"], 1)
            self.assertEqual(result["entries"], 0)
            self.assertEqual(len(trader.positions), 0)


    def test_recently_exited_token_is_not_immediately_reentered(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(data_dir=tmp, position_size_usd=25, max_open_positions=0,
                min_liquidity_usd=15000, min_volume_24h_usd=10000, min_score=45,
                min_pair_age_minutes=0, daily_loss_limit_usd=50,
                reentry_cooldown_minutes=30, entry_fee_pct=0, exit_fee_pct=0,
                slippage_pct=0)
            trader = PaperTrader(tmp, 1000, 0, 0, 0)
            self.assertTrue(trader.buy(market(price=10), 25))
            self.assertTrue(trader.sell("mintA", 8.5, "stop loss"))
            engine = TradingEngine(settings, trader, FakeClient([market(price=8.5)]))
            result = engine.cycle()
            self.assertEqual(result["entries"], 0)
            self.assertNotIn("mintA", trader.positions)

    def test_successful_scan_persists_replayable_market_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(data_dir=tmp)
            trader = PaperTrader(tmp, 1000)
            engine = TradingEngine(settings, trader, FakeClient([market()]))
            result = engine.cycle()
            self.assertIsNone(result["error"])
            snapshot_path = Path(tmp, "market_snapshots.jsonl")
            records = [json.loads(line) for line in snapshot_path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["markets"][0]["address"], "mintA")
            self.assertIn("price_change_5m_pct", records[0]["markets"][0])
            runtime = json.loads(Path(tmp, "runtime_status.json").read_text(encoding="utf-8"))
            self.assertIn("scanner_candidates", runtime)
            self.assertEqual(runtime["scanner_candidates_total"], 1)

    def test_market_data_failure_preserves_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(data_dir=tmp)
            trader = PaperTrader(tmp, 1000)
            engine = TradingEngine(settings, trader, FakeClient(error=True))
            result = engine.cycle()
            self.assertIsNotNone(result["error"])
            self.assertEqual(trader.cash, 1000)
            self.assertEqual(result["entries"], 0)


if __name__ == "__main__":
    unittest.main()
