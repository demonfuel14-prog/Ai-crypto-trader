import unittest
from unittest.mock import Mock
from ai_crypto_trader.market_data import DexScreenerClient, MarketDataError


class Response:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status
    def raise_for_status(self):
        if self.status >= 400:
            import requests
            raise requests.HTTPError("bad status")
    def json(self):
        return self.payload


class MarketDataTests(unittest.TestCase):
    def test_discovery_filters_chain_and_duplicates(self):
        session = Mock()
        session.get.return_value = Response([
            {"chainId": "solana", "tokenAddress": "mintA"},
            {"chainId": "ethereum", "tokenAddress": "mintB"},
            {"chainId": "solana", "tokenAddress": "mintA"},
            {"chainId": "solana", "tokenAddress": ""},
        ])
        client = DexScreenerClient(session=session)
        self.assertEqual(client.discover_addresses(), ["mintA"])

    def test_bad_schema_raises(self):
        session = Mock()
        session.get.return_value = Response({"not": "a list"})
        with self.assertRaises(MarketDataError):
            DexScreenerClient(session=session).discover_addresses()

    def test_http_failure_raises_market_data_error(self):
        session = Mock()
        session.get.return_value = Response({}, status=429)
        with self.assertRaises(MarketDataError):
            DexScreenerClient(session=session).discover_addresses()


if __name__ == "__main__":
    unittest.main()
