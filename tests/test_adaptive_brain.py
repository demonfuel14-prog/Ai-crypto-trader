import tempfile
import unittest
from types import SimpleNamespace

from ai_crypto_trader.adaptive_brain import AdaptiveBrain


def sample_market(address="mintA", price=1.0):
    return SimpleNamespace(
        address=address, symbol="TEST", price_usd=price,
        liquidity_usd=50000, volume_24h_usd=90000, volume_1h_usd=4000,
        volume_5m_usd=800, buys_24h=100, sells_24h=40,
        buys_1h=30, sells_1h=10, buys_5m=8, sells_5m=3,
        price_change_5m_pct=2, price_change_1h_pct=5,
        price_change_6h_pct=8, price_change_24h_pct=12,
        market_cap_usd=1000000, fdv_usd=1200000,
    )


class AdaptiveBrainTests(unittest.TestCase):
    def test_entry_and_exit_are_persisted_with_market_features(self):
        with tempfile.TemporaryDirectory() as tmp:
            brain = AdaptiveBrain(tmp, 65)
            brain.record_entry(sample_market(), 72, ["positive momentum"])
            brain.record_exit("mintA", 3.0, 25.0, "take profit")
            report = brain.report()
            self.assertEqual(report["closed_trades"], 1)
            self.assertEqual(report["wins"], 1)
            self.assertAlmostEqual(report["realized_pnl_usd"], 3.0)
            self.assertEqual(brain.state["closed_trades"][0]["features"]["liquidity_usd"], 50000)
            self.assertEqual(brain.state["closed_trades"][0]["exit_reason"], "take profit")
            reloaded = AdaptiveBrain(tmp, 65)
            self.assertEqual(reloaded.report()["closed_trades"], 1)

    def test_does_not_tune_on_tiny_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            brain = AdaptiveBrain(tmp, 65)
            for i in range(5):
                market = sample_market(f"mint{i}")
                brain.record_entry(market, 70, ["test"])
                brain.record_exit(f"mint{i}", 1 if i % 2 == 0 else -1, 25, "test exit")
            report = brain.report()
            self.assertEqual(report["active_min_score"], 65)
            self.assertIn("need 35 more", report["tuning_status"])

    def test_untrained_legacy_brain_uses_new_configured_baseline(self):
        import json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "adaptive_brain.json").write_text(json.dumps({
                "version": 1, "open_entries": {}, "closed_trades": [],
                "events": [], "active_min_score": 65.0, "last_analysis": {},
            }), encoding="utf-8")
            brain = AdaptiveBrain(tmp, 55.0)
            self.assertEqual(brain.active_min_score, 55.0)
            self.assertIn(55.0, brain.SCORE_CANDIDATES)

    def test_closed_trade_without_entry_memory_is_safe_and_not_used_for_tuning(self):
        with tempfile.TemporaryDirectory() as tmp:
            brain = AdaptiveBrain(tmp, 65)
            brain.record_exit("old-position", -2, 25, "legacy position")
            report = brain.report()
            self.assertEqual(report["losses"], 1)
            self.assertEqual(report["closed_trades"], 1)
            self.assertEqual(report["learning_sample_trades"], 0)
            self.assertIn("need 40 more", report["tuning_status"])

    def test_threshold_tuning_uses_chronological_holdout_when_evidence_supports_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            brain = AdaptiveBrain(tmp, 65)
            for i in range(48):
                score_group = i % 4
                market = sample_market(f"mint{i}")
                score = 65 if score_group == 0 else 70 if score_group in (1, 2) else 75
                pnl = -1.0 if score_group in (0, 3) else 1.0
                brain.record_entry(market, score, ["synthetic test"])
                brain.record_exit(f"mint{i}", pnl, 25, "test close")
            report = brain.report()
            self.assertEqual(report["learning_sample_trades"], 48)
            self.assertEqual(report["active_min_score"], 70.0)
            self.assertEqual(brain.state["events"][0]["from"], 65.0)
            self.assertEqual(brain.state["events"][0]["to"], 70.0)
            reloaded = AdaptiveBrain(tmp, 65)
            self.assertEqual(reloaded.active_min_score, 70.0)


if __name__ == "__main__":
    unittest.main()
