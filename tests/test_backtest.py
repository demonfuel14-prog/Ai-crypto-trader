import json
import tempfile
import unittest
from pathlib import Path

from ai_crypto_trader.backtest import load_snapshots, run_backtest
from ai_crypto_trader.config import Settings


def snapshot(timestamp, price):
    return {
        "timestamp": timestamp,
        "markets": [{
            "address": "mintA", "pair_address": "pairA", "symbol": "TEST", "name": "Test",
            "price_usd": price, "liquidity_usd": 25000, "volume_24h_usd": 30000,
            "buys_24h": 30, "sells_24h": 10, "pair_created_at_ms": 123,
            "volume_5m_usd": 1000, "volume_1h_usd": 8000,
            "buys_5m": 20, "sells_5m": 8, "buys_1h": 80, "sells_1h": 30,
            "price_change_5m_pct": 2, "price_change_1h_pct": 3,
            "price_change_6h_pct": 8, "price_change_24h_pct": 12,
            "market_cap_usd": 1000000, "fdv_usd": 1200000,
        }],
    }


class BacktestTests(unittest.TestCase):
    def write_jsonl(self, tmp, records):
        path = Path(tmp, "snapshots.jsonl")
        path.write_text("\n".join(json.dumps(record) for record in records), encoding="utf-8")
        return path

    def test_replay_closes_take_profit_and_reports_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_jsonl(tmp, [
                snapshot("2026-10-01T12:00:00Z", 10),
                snapshot("2026-10-01T12:01:00Z", 12),
            ])
            settings = Settings(
                starting_balance=1000, position_size_usd=25, max_open_positions=1,
                min_liquidity_usd=15000, min_volume_24h_usd=10000, min_score=60,
                stop_loss_pct=10, take_profit_pct=20, daily_loss_limit_usd=50,
                entry_fee_pct=0, exit_fee_pct=0, slippage_pct=0,
            )
            report = run_backtest(path, settings)
            self.assertEqual(report["closed_trade_count"], 1)
            self.assertEqual(report["wins"], 1)
            self.assertAlmostEqual(report["realized_pnl"], 4.98)
            self.assertAlmostEqual(report["fees_paid_estimate"], 0.02)
            self.assertEqual(report["closed_trades"][0]["reason"], "take profit")
            self.assertEqual(report["closed_trades"][0]["hold_seconds"], 60)
            self.assertEqual(report["open_positions"], 0)

    def test_replay_rejects_non_increasing_timestamps(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_jsonl(tmp, [
                snapshot("2026-10-01T12:01:00Z", 10),
                snapshot("2026-10-01T12:00:00Z", 12),
            ])
            with self.assertRaisesRegex(ValueError, "strictly increasing"):
                load_snapshots(path)

    def test_replay_rejects_timezone_free_timestamps(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_jsonl(tmp, [snapshot("2026-10-01T12:00:00", 10)])
            with self.assertRaisesRegex(ValueError, "include a timezone"):
                load_snapshots(path)

    def test_replay_rejects_invalid_price(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_jsonl(tmp, [snapshot("2026-10-01T12:00:00Z", -1)])
            with self.assertRaisesRegex(ValueError, "price must be positive"):
                load_snapshots(path)

    def test_bundled_example_runs_with_default_settings(self):
        repo_root = Path(__file__).resolve().parents[1]
        report = run_backtest(repo_root / "examples" / "sample_snapshots.jsonl", Settings())
        self.assertEqual(report["snapshots"], 10)
        self.assertEqual(report["closed_trade_count"], 1)
        self.assertGreater(report["realized_pnl"], 0)


if __name__ == "__main__":
    unittest.main()
