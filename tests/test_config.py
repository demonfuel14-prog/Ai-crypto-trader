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
        self.assertEqual(settings.max_open_positions, 3)
        self.assertEqual(settings.daily_loss_limit_usd, 5.0)
        self.assertEqual(settings.http_max_retries, 2)
        self.assertEqual(settings.http_min_request_interval_seconds, 0.25)
        self.assertEqual(settings.market_cache_ttl_seconds, 5.0)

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
