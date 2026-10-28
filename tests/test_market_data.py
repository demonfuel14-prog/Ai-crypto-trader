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


    def test_fetch_markets_exposes_rejection_diagnostics(self):
        session = Mock()
        session.get.side_effect = [
            Response([{"chainId": "solana", "tokenAddress": "mintA"}]),
            Response({"pairs": [
                {"chainId": "solana", "baseToken": {"address": "mintA", "symbol": "TEST", "name": "Test"},
                 "pairAddress": "pairA", "priceUsd": "1", "liquidity": {"usd": 20000},
                 "volume": {"h24": 30000}, "txns": {"h24": {"buys": 30, "sells": 10}}},
                {"chainId": "ethereum", "baseToken": {"address": "mintA"}, "pairAddress": "other", "priceUsd": "1"},
                {"chainId": "solana", "baseToken": {"address": "quoteToken"}, "pairAddress": "wrong", "priceUsd": "1"},
                {"chainId": "solana", "baseToken": {"address": "mintA"}, "pairAddress": "", "priceUsd": "0"},
                None,
            ]}),
        ]
        client = DexScreenerClient(session=session, min_request_interval_seconds=0)
        markets = client.fetch_markets()
        self.assertEqual(len(markets), 1)
        self.assertEqual(client.last_diagnostics["accepted_tokens"], 1)
        self.assertEqual(client.last_diagnostics["non_solana_pairs"], 1)
        self.assertEqual(client.last_diagnostics["base_token_mismatches"], 1)
        self.assertEqual(client.last_diagnostics["invalid_price_or_pair_id"], 1)
        self.assertEqual(client.last_diagnostics["rejected_pairs"], 1)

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
