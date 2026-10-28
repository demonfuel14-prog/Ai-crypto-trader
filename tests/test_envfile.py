import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_crypto_trader.envfile import load_local_env


class EnvFileTests(unittest.TestCase):
    def test_loads_trader_values_without_overriding_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, ".env")
            path.write_text('# comment\nTRADER_STARTING_BALANCE="1250"\nTRADER_POLL_SECONDS=30\n', encoding="utf-8")
            with patch.dict(os.environ, {"TRADER_POLL_SECONDS": "10"}, clear=False):
                os.environ.pop("TRADER_STARTING_BALANCE", None)
                loaded = load_local_env(path)
                self.assertEqual(os.environ["TRADER_STARTING_BALANCE"], "1250")
                self.assertEqual(os.environ["TRADER_POLL_SECONDS"], "10")
                self.assertEqual(set(loaded), {"TRADER_STARTING_BALANCE"})

    def test_rejects_non_trader_environment_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, ".env")
            path.write_text("PATH=unsafe\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "disallowed"):
                load_local_env(path)


if __name__ == "__main__":
    unittest.main()
