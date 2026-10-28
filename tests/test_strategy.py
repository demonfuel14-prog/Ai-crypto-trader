import unittest
from ai_crypto_trader.market_data import Market
from ai_crypto_trader.strategy import analyze_market


class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.now_ms = 1_800_000_000_000
        self.market = Market(
            address="mintA", pair_address="pairA", symbol="TEST", name="Test",
            price_usd=1.0, liquidity_usd=50000, volume_24h_usd=50000,
            buys_24h=150, sells_24h=50,
            pair_created_at_ms=self.now_ms - 3 * 60 * 60 * 1000,
            volume_5m_usd=1200, volume_1h_usd=8000,
            buys_5m=20, sells_5m=8, buys_1h=80, sells_1h=30,
            price_change_5m_pct=2.0, price_change_1h_pct=3.0,
            price_change_6h_pct=8.0, price_change_24h_pct=12.0,
            market_cap_usd=1_000_000, fdv_usd=1_200_000,
        )

    def test_multi_timeframe_candidate_can_qualify(self):
        result = analyze_market(self.market, now_ms=self.now_ms)
        self.assertTrue(result.eligible, result.reasons)
        self.assertGreaterEqual(result.score, 65)
        self.assertTrue(any("1h momentum" in reason for reason in result.reasons))

    def test_extreme_five_minute_spike_is_blocked(self):
        market = Market(**{**self.market.__dict__, "price_change_5m_pct": 18.0})
        result = analyze_market(market, now_ms=self.now_ms)
        self.assertFalse(result.eligible)
        self.assertTrue(any("extreme 5m price spike" in reason for reason in result.reasons))

    def test_missing_pair_age_fails_closed_by_default(self):
        market = Market(**{**self.market.__dict__, "pair_created_at_ms": None})
        result = analyze_market(market, now_ms=self.now_ms)
        self.assertFalse(result.eligible)
        self.assertTrue(any("cannot be verified" in reason for reason in result.reasons))


if __name__ == "__main__":
    unittest.main()
