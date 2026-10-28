import os
import unittest
from unittest.mock import patch

from ai_crypto_trader.config import Settings


class SettingsTests(unittest.TestCase):
    def test_default_market_data_resilience_settings(self):
        with patch.dict(os.environ, {}, clear=True):
            settings = Settings.from_env()
        self.assertEqual(settings.poll_seconds, 10)
        self.assertEqual(settings.starting_balance, 100.0)
        self.assertEqual(settings.position_size_usd, 10.0)
        self.assertEqual(settings.max_open_positions, 0)
        self.assertEqual(settings.daily_loss_limit_usd, 5.0)
        self.assertEqual(settings.network_fee_usd, 0.01)
        self.assertEqual(settings.http_max_retries, 2)
        self.assertEqual(settings.http_min_request_interval_seconds, 0.25)
        self.assertEqual(settings.market_cache_ttl_seconds, 5.0)
        self.assertEqual(settings.max_discovery_tokens, 180)
        self.assertEqual(settings.min_liquidity_usd, 10000.0)
        self.assertEqual(settings.min_volume_24h_usd, 5000.0)
        self.assertEqual(settings.min_pair_age_minutes, 15.0)
        self.assertEqual(settings.min_score, 55.0)
        self.assertEqual(settings.reentry_cooldown_minutes, 30.0)

    def test_zero_position_cap_means_balance_limited(self):
        with patch.dict(os.environ, {"TRADER_STARTING_BALANCE": "100", "TRADER_POSITION_SIZE_USD": "7", "TRADER_MAX_OPEN_POSITIONS": "0"}, clear=True):
            settings = Settings.from_env()
        self.assertEqual(settings.max_open_positions, 0)

    def test_manual_position_cap_is_respected(self):
        with patch.dict(os.environ, {"TRADER_STARTING_BALANCE": "100", "TRADER_POSITION_SIZE_USD": "10", "TRADER_MAX_OPEN_POSITIONS": "4"}, clear=True):
            settings = Settings.from_env()
        self.assertEqual(settings.max_open_positions, 4)

    def test_non_finite_numeric_setting_is_rejected(self):
        with patch.dict(os.environ, {"TRADER_POSITION_SIZE_USD": "nan"}):
            with self.assertRaisesRegex(ValueError, "finite"):
                Settings.from_env()

    def test_impossible_slippage_is_rejected(self):
        with patch.dict(os.environ, {"TRADER_SLIPPAGE_PCT": "100"}):
            with self.assertRaisesRegex(ValueError, "less than 100"):
                Settings.from_env()

    def test_retry_count_is_bounded(self):
        with patch.dict(os.environ, {"TRADER_HTTP_MAX_RETRIES": "6"}):
            with self.assertRaisesRegex(ValueError, "at most 5"):
                Settings.from_env()


if __name__ == "__main__":
    unittest.main()
