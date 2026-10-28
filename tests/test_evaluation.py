import json
import tempfile
import unittest
from pathlib import Path

from ai_crypto_trader.config import Settings
from ai_crypto_trader.evaluation import run_parameter_robustness, run_walk_forward


def record(minute, price):
    return {
        "timestamp": "2026-10-01T12:{:02d}:00Z".format(minute),
        "markets": [{
            "address": "mintA", "pair_address": "pairA", "symbol": "TEST", "name": "Test",
            "price_usd": price, "liquidity_usd": 25000, "volume_24h_usd": 30000,
            "buys_24h": 30, "sells_24h": 10, "pair_created_at_ms": 123,
        }],
    }


class EvaluationTests(unittest.TestCase):
    def make_file(self, tmp):
        path = Path(tmp, "history.jsonl")
        path.write_text("\n".join(json.dumps(record(i, p)) for i, p in enumerate([10, 10, 12, 10, 8, 10, 12, 10])), encoding="utf-8")
        return path

    def test_walk_forward_uses_ordered_validation_folds(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_walk_forward(self.make_file(tmp), Settings(entry_fee_pct=0, exit_fee_pct=0, slippage_pct=0), folds=2)
            self.assertEqual(report["mode"], "chronological_walk_forward_simulation")
            self.assertEqual(len(report["folds"]), 2)
            self.assertLess(report["folds"][0]["validation_start"], report["folds"][1]["validation_start"])
            self.assertFalse(report["strategy_parameters_optimized"])

    def test_walk_forward_rejects_too_few_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "short.jsonl")
            path.write_text(json.dumps(record(0, 10)) + "\n" + json.dumps(record(1, 10)), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Not enough snapshots"):
                run_walk_forward(path, folds=2)

    def test_parameter_robustness_runs_fixed_scenarios(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_parameter_robustness(self.make_file(tmp), Settings())
            self.assertEqual(len(report["scenarios"]), 5)
            self.assertEqual(report["scenarios"][1]["scenario"], "baseline")


if __name__ == "__main__":
    unittest.main()
