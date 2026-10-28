import unittest
from unittest.mock import Mock

import requests

from ai_crypto_trader.market_data import DexScreenerClient, MarketDataError


class Response:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status
    def raise_for_status(self):
        if self.status >= 400:
            error = requests.HTTPError("bad status")
            error.response = Mock(status_code=self.status)
            raise error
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
        client = DexScreenerClient(session=session, min_request_interval_seconds=0)
        self.assertEqual(client.discover_addresses(), ["mintA"])

    def test_bad_schema_raises(self):
        session = Mock()
        session.get.return_value = Response({"not": "a list"})
        client = DexScreenerClient(session=session, min_request_interval_seconds=0)
        with self.assertRaises(MarketDataError):
            client.discover_addresses()

    def test_http_failure_raises_market_data_error(self):
        session = Mock()
        session.get.return_value = Response({}, status=429)
        client = DexScreenerClient(session=session, max_retries=0,
                                   min_request_interval_seconds=0)
        with self.assertRaises(MarketDataError):
            client.discover_addresses()

    def test_transient_server_error_is_retried(self):
        session = Mock()
        payload = [{"chainId": "solana", "tokenAddress": "mintA"}]
        session.get.side_effect = [Response({}, status=503), Response(payload)]
        client = DexScreenerClient(session=session, max_retries=1,
                                   retry_backoff_seconds=0,
                                   min_request_interval_seconds=0,
                                   sleep=lambda _seconds: None)
        self.assertEqual(client.discover_addresses(), ["mintA"])
        self.assertEqual(session.get.call_count, 2)

    def test_successful_response_is_cached(self):
        session = Mock()
        payload = [{"chainId": "solana", "tokenAddress": "mintA"}]
        session.get.return_value = Response(payload)
        client = DexScreenerClient(session=session, cache_ttl_seconds=30,
                                   min_request_interval_seconds=0)
        self.assertEqual(client.discover_addresses(), ["mintA"])
        self.assertEqual(client.discover_addresses(), ["mintA"])
        self.assertEqual(session.get.call_count, 1)

    def test_non_retryable_client_error_is_not_retried(self):
        session = Mock()
        session.get.return_value = Response({}, status=400)
        client = DexScreenerClient(session=session, max_retries=3,
                                   min_request_interval_seconds=0)
        with self.assertRaises(MarketDataError):
            client.discover_addresses()
        self.assertEqual(session.get.call_count, 1)


if __name__ == "__main__":
    unittest.main()
