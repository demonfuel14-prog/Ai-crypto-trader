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
        session.get.side_effect = [Response({}, status=503)] + [Response(payload) for _ in range(20)]
        client = DexScreenerClient(session=session, max_retries=1,
                                   retry_backoff_seconds=0,
                                   min_request_interval_seconds=0,
                                   sleep=lambda _seconds: None)
        self.assertEqual(client.discover_addresses(), ["mintA"])
        self.assertEqual(session.get.call_args_list[0].args[0], session.get.call_args_list[1].args[0])
        self.assertGreater(session.get.call_count, 2)

    def test_successful_response_is_cached(self):
        session = Mock()
        payload = [{"chainId": "solana", "tokenAddress": "mintA"}]
        session.get.return_value = Response(payload)
        client = DexScreenerClient(session=session, cache_ttl_seconds=30,
                                   min_request_interval_seconds=0)
        self.assertEqual(client.discover_addresses(), ["mintA"])
        calls_after_first_discovery = session.get.call_count
        self.assertEqual(client.discover_addresses(), ["mintA"])
        self.assertEqual(session.get.call_count, calls_after_first_discovery)


    def test_fetch_markets_exposes_rejection_diagnostics(self):
        session = Mock()
        pair_payload = {"pairs": [
            {"chainId": "solana", "baseToken": {"address": "mintA", "symbol": "TEST", "name": "Test"},
             "pairAddress": "pairA", "priceUsd": "1", "liquidity": {"usd": 20000},
             "volume": {"h24": 30000}, "txns": {"h24": {"buys": 30, "sells": 10}}},
            {"chainId": "ethereum", "baseToken": {"address": "mintA"}, "pairAddress": "other", "priceUsd": "1"},
            {"chainId": "solana", "baseToken": {"address": "quoteToken"}, "pairAddress": "wrong", "priceUsd": "1"},
            {"chainId": "solana", "baseToken": {"address": "mintA"}, "pairAddress": "", "priceUsd": "0"},
            None,
        ]}
        def get(url, **kwargs):
            if url.endswith("/token-profiles/latest/v1"):
                return Response([{"chainId": "solana", "tokenAddress": "mintA"}])
            if "/tokens/v1/solana/" in url:
                return Response(pair_payload)
            if "/latest/dex/search?" in url:
                return Response({"pairs": []})
            return Response([])
        session.get.side_effect = get
        client = DexScreenerClient(session=session, min_request_interval_seconds=0)
        markets = client.fetch_markets(max_tokens=1)
        self.assertEqual(len(markets), 1)
        self.assertEqual(client.last_diagnostics["accepted_tokens"], 1)
        self.assertEqual(client.last_diagnostics["non_solana_pairs"], 1)
        self.assertEqual(client.last_diagnostics["base_token_mismatches"], 1)
        self.assertEqual(client.last_diagnostics["invalid_price_or_pair_id"], 1)
        self.assertEqual(client.last_diagnostics["rejected_pairs"], 1)
        self.assertEqual(client.last_diagnostics["token_requests"], 1)

    def test_market_requests_are_batched_at_thirty_mints(self):
        addresses = [f"mint{i}" for i in range(31)]
        pair_list = [
            {"chainId": "solana", "baseToken": {"address": address, "symbol": "TEST", "name": "Test"},
             "pairAddress": "pair" + str(i), "priceUsd": "1",
             "liquidity": {"usd": 12000}, "volume": {"h24": 6000},
             "txns": {"h24": {"buys": 10, "sells": 5}}}
            for i, address in enumerate(addresses)
        ]
        session = Mock()
        def get(url, **kwargs):
            if url.endswith("/token-profiles/latest/v1"):
                return Response([{"chainId": "solana", "tokenAddress": address} for address in addresses])
            if "/tokens/v1/solana/" in url:
                requested = set(url.rsplit("/", 1)[1].split(","))
                return Response({"pairs": [pair for pair in pair_list if pair["baseToken"]["address"] in requested]})
            if "/latest/dex/search?" in url:
                return Response({"pairs": []})
            return Response([])
        session.get.side_effect = get
        client = DexScreenerClient(session=session, min_request_interval_seconds=0)
        markets = client.fetch_markets(max_tokens=31)
        self.assertEqual(len(markets), 31)
        self.assertEqual(client.last_diagnostics["token_requests"], 2)
        batch_urls = [call.args[0] for call in session.get.call_args_list if "/tokens/v1/solana/" in call.args[0]]
        self.assertEqual([len(url.rsplit("/", 1)[1].split(",")) for url in batch_urls], [30, 1])

    def test_non_retryable_client_error_is_not_retried(self):
        session = Mock()
        session.get.return_value = Response({}, status=400)
        client = DexScreenerClient(session=session, max_retries=3,
                                   min_request_interval_seconds=0)
        with self.assertRaises(MarketDataError):
            client.discover_addresses()
        # Four discovery lists and four searches are tried once; HTTP 400 is not retried.
        self.assertEqual(session.get.call_count, 8)


if __name__ == "__main__":
    unittest.main()
