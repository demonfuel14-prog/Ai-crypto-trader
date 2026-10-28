import unittest
from ai_crypto_trader.market_data import Market
from ai_crypto_trader.strategy import analyze_market
from ai_crypto_trader.risk import RiskManager


def market(**overrides):
    values = dict(address="mintA", pair_address="pairA", symbol="TEST", name="Test",
                  price_usd=1.0, liquidity_usd=20000, volume_24h_usd=20000,
                  buys_24h=30, sells_24h=10, pair_created_at_ms=123,
                  volume_5m_usd=1000, volume_1h_usd=8000,
                  buys_5m=20, sells_5m=8, buys_1h=80, sells_1h=30,
                  price_change_5m_pct=2, price_change_1h_pct=3,
                  price_change_6h_pct=8, price_change_24h_pct=12,
                  market_cap_usd=1000000, fdv_usd=1200000)
    values.update(overrides)
    return Market(**values)


class StrategyRiskTests(unittest.TestCase):
    def test_strong_market_is_eligible_with_explanation(self):
        result = analyze_market(market())
        self.assertTrue(result.eligible)
        self.assertGreaterEqual(result.score, 60)
        self.assertTrue(result.reasons)

    def test_low_liquidity_rejected(self):
        result = analyze_market(market(liquidity_usd=100))
        self.assertFalse(result.eligible)
        self.assertIn("liquidity below minimum", result.reasons)

    def test_pair_younger_than_configured_minimum_is_rejected(self):
        now_ms = 1_800_000_000_000
        result = analyze_market(
            market(pair_created_at_ms=now_ms - 2 * 60_000),
            min_pair_age_minutes=5,
            now_ms=now_ms,
        )
        self.assertFalse(result.eligible)
        self.assertIn("pair younger than configured minimum age", result.reasons)

    def test_minimum_age_rejects_unknown_pair_age(self):
        result = analyze_market(market(pair_created_at_ms=None), min_pair_age_minutes=1)
        self.assertFalse(result.eligible)
        self.assertIn("pair rejected because minimum age cannot be verified", result.reasons)

    def test_future_pair_timestamp_is_rejected(self):
        now_ms = 1_800_000_000_000
        result = analyze_market(market(pair_created_at_ms=now_ms + 1), now_ms=now_ms)
        self.assertFalse(result.eligible)
        self.assertIn("pair creation timestamp is in the future", result.reasons)

    def test_risk_prevents_duplicate_position(self):
        risk = RiskManager(25, 3, 50, 10, 20, 15000)
        result = risk.can_enter(market(), {"mintA": {}}, 100, 0)
        self.assertFalse(result.allowed)
        self.assertIn("already open", result.reason)

    def test_zero_max_positions_allows_cash_limited_capacity(self):
        risk = RiskManager(10, 0, 5, 10, 20, 15000)
        result = risk.can_enter(market(), {}, 10, 0)
        self.assertTrue(result.allowed)

    def test_risk_daily_loss_gate(self):
        risk = RiskManager(25, 3, 50, 10, 20, 15000)
        result = risk.can_enter(market(), {}, 100, -50)
        self.assertFalse(result.allowed)
        self.assertIn("daily", result.reason)

    def test_stop_loss_and_take_profit(self):
        risk = RiskManager(25, 3, 50, 10, 20, 15000)
        self.assertEqual(risk.exit_reason(10, 8.9), "stop loss")
        self.assertEqual(risk.exit_reason(10, 12), "take profit")
        self.assertIsNone(risk.exit_reason(10, 10.5))


if __name__ == "__main__":
    unittest.main()
