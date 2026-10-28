"""Resilient Solana token discovery and batched DexScreener market data."""
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import quote
import logging
import math
import time

import requests

log = logging.getLogger(__name__)
PROFILE_URL = "https://api.dexscreener.com/token-profiles/latest/v1"
BOOSTS_URL = "https://api.dexscreener.com/token-boosts/latest/v1"
TOP_BOOSTS_URL = "https://api.dexscreener.com/token-boosts/top/v1"
TAKEOVERS_URL = "https://api.dexscreener.com/community-takeovers/latest/v1"
SEARCH_URL = "https://api.dexscreener.com/latest/dex/search?q={query}"
TOKENS_URL = "https://api.dexscreener.com/tokens/v1/solana/{addresses}"
# Search is deliberately diversified and rotated. DexScreener does not expose a
# single complete, paginated endpoint for every Solana mint/pool.
DISCOVERY_QUERIES = (
    "pump", "meme", "dog", "cat", "frog", "inu",
    "ai", "pepe", "solana", "moon", "trump", "bonk",
)


@dataclass(frozen=True)
class Market:
    address: str
    pair_address: str
    symbol: str
    name: str
    price_usd: float
    liquidity_usd: float
    volume_24h_usd: float
    buys_24h: int
    sells_24h: int
    pair_created_at_ms: int | None = None
    volume_5m_usd: float = 0.0
    volume_1h_usd: float = 0.0
    buys_5m: int = 0
    sells_5m: int = 0
    buys_1h: int = 0
    sells_1h: int = 0
    price_change_5m_pct: float = 0.0
    price_change_1h_pct: float = 0.0
    price_change_6h_pct: float = 0.0
    price_change_24h_pct: float = 0.0
    market_cap_usd: float = 0.0
    fdv_usd: float = 0.0


class MarketDataError(RuntimeError):
    """Raised when upstream data cannot be safely interpreted."""


def _number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) and result >= 0 else default
    except (TypeError, ValueError, OverflowError):
        return default


def _signed_number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError, OverflowError):
        return default


class DexScreenerClient:
    """Public client with diversified discovery, batch pricing, pacing and cache."""

    def __init__(
        self,
        timeout_seconds: float = 10.0,
        session=None,
        *,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.5,
        min_request_interval_seconds: float = 0.25,
        cache_ttl_seconds: float = 15.0,
        discovery_cache_ttl_seconds: float = 30.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if retry_backoff_seconds < 0 or min_request_interval_seconds < 0 or cache_ttl_seconds < 0:
            raise ValueError("retry, pacing, and cache durations must be >= 0")
        if discovery_cache_ttl_seconds < 0:
            raise ValueError("discovery_cache_ttl_seconds must be >= 0")
        self.timeout_seconds = timeout_seconds
        self.session = session or requests.Session()
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self.min_request_interval_seconds = min_request_interval_seconds
        self.cache_ttl_seconds = cache_ttl_seconds
        self.discovery_cache_ttl_seconds = discovery_cache_ttl_seconds
        self._sleep = sleep
        self._clock = clock
        self._last_request_at: float | None = None
        self._cache: dict[str, tuple[float, Any]] = {}
        self._discovery_cache: tuple[float, list[str], dict[str, int]] | None = None
        self._discovery_round = 0
        self.last_diagnostics: dict[str, int] = {}

    def _pace(self) -> None:
        now = self._clock()
        if self._last_request_at is not None:
            wait = self.min_request_interval_seconds - (now - self._last_request_at)
            if wait > 0:
                self._sleep(wait)
        self._last_request_at = self._clock()

    def _get_json(self, url: str) -> Any:
        now = self._clock()
        cached = self._cache.get(url)
        if cached and self.cache_ttl_seconds > 0 and now - cached[0] < self.cache_ttl_seconds:
            return cached[1]

        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._pace()
            try:
                response = self.session.get(
                    url, timeout=self.timeout_seconds,
                    headers={"User-Agent": "Ai-crypto-trader/0.4", "Accept": "application/json"},
                )
                response.raise_for_status()
                payload = response.json()
                self._cache[url] = (self._clock(), payload)
                return payload
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                response = getattr(exc, "response", None)
                status = getattr(response, "status_code", None)
                retryable = not isinstance(exc, requests.HTTPError) or status == 429 or (
                    isinstance(status, int) and 500 <= status <= 599
                )
                if not retryable or attempt >= self.max_retries:
                    break
                delay = self.retry_backoff_seconds * (2 ** attempt)
                log.warning("Market data request failed (attempt %s/%s); retrying in %.2fs",
                            attempt + 1, self.max_retries + 1, delay)
                if delay:
                    self._sleep(delay)
        raise MarketDataError(f"Market data request failed: {last_error}") from last_error

    @staticmethod
    def _address_items(payload: Any, source: str) -> list[str]:
        if not isinstance(payload, list):
            raise MarketDataError(f"{source} response must be a list")
        result: list[str] = []
        for item in payload:
            if not isinstance(item, dict) or item.get("chainId") != "solana":
                continue
            address = item.get("tokenAddress")
            if isinstance(address, str) and address.strip():
                result.append(address.strip())
        return result

    def discover_addresses(self, max_tokens: int = 180) -> list[str]:
        """Merge recent profiles, paid-boost lists, takeovers and rotating search results.

        This broadens discovery beyond paid-profile tokens, but no public DexScreener
        endpoint enumerates every Solana token ever created. Candidate discovery is
        therefore broad/rotating, not a mathematically complete chain-wide index.
        """
        now = self._clock()
        cached = self._discovery_cache
        if cached and self.discovery_cache_ttl_seconds > 0 and now - cached[0] < self.discovery_cache_ttl_seconds:
            return cached[1][:max_tokens] if max_tokens > 0 else []

        addresses: list[str] = []
        source_counts: dict[str, int] = {}
        sources = (
            ("profiles", PROFILE_URL),
            ("boosts_latest", BOOSTS_URL),
            ("boosts_top", TOP_BOOSTS_URL),
            ("community_takeovers", TAKEOVERS_URL),
        )
        for name, url in sources:
            try:
                items = self._address_items(self._get_json(url), name)
                source_counts[name] = len(items)
                addresses.extend(items)
            except MarketDataError as exc:
                source_counts[name] = 0
                # Profiles remain the core source; other discovery lists are optional.
                if name == "profiles" and "response must be a list" in str(exc):
                    raise
                log.warning("Discovery source %s unavailable: %s", name, exc)

        # Rotate four search themes per refresh so new pairs outside paid lists are
        # discovered over time without hammering any single endpoint.
        start = self._discovery_round % len(DISCOVERY_QUERIES)
        queries = [DISCOVERY_QUERIES[(start + i) % len(DISCOVERY_QUERIES)] for i in range(4)]
        self._discovery_round += 4
        for query in queries:
            try:
                payload = self._get_json(SEARCH_URL.format(query=quote(query, safe="")))
                pairs = payload.get("pairs", []) if isinstance(payload, dict) else None
                if not isinstance(pairs, list):
                    source_counts["search_" + query] = 0
                    continue
                found = []
                for pair in pairs:
                    if not isinstance(pair, dict) or pair.get("chainId") != "solana":
                        continue
                    base = pair.get("baseToken") if isinstance(pair.get("baseToken"), dict) else {}
                    token_address = base.get("address")
                    if isinstance(token_address, str) and token_address.strip():
                        found.append(token_address.strip())
                    quote_token = pair.get("quoteToken") if isinstance(pair.get("quoteToken"), dict) else {}
                    quote_address = quote_token.get("address")
                    # Include non-stable quote-side mints as candidates too; they will
                    # be validated again against their own base-token pair on fetch.
                    if isinstance(quote_address, str) and quote_address.strip():
                        found.append(quote_address.strip())
                source_counts["search_" + query] = len(found)
                addresses.extend(found)
            except MarketDataError as exc:
                source_counts["search_" + query] = 0
                log.warning("Discovery search %s unavailable: %s", query, exc)

        if not any(source_counts.values()):
            raise MarketDataError("All Solana discovery sources are unavailable")
        deduped = list(dict.fromkeys(addresses))
        self._discovery_cache = (self._clock(), deduped, source_counts)
        self._last_source_counts = source_counts
        return deduped[:max_tokens] if max_tokens > 0 else []

    @staticmethod
    def _market_from_pair(pair: dict[str, Any], requested: set[str]) -> Market | None:
        if pair.get("chainId") != "solana":
            return None
        base = pair.get("baseToken") if isinstance(pair.get("baseToken"), dict) else {}
        address = base.get("address")
        # Only create a candidate when the requested mint is the base asset. This
        # avoids using a quote asset's price/symbol as if it were the target token.
        if not isinstance(address, str) or address not in requested:
            return None
        price = _number(pair.get("priceUsd"))
        pair_address = pair.get("pairAddress")
        if not price or not isinstance(pair_address, str) or not pair_address.strip():
            return None
        liquidity = pair.get("liquidity") if isinstance(pair.get("liquidity"), dict) else {}
        volume = pair.get("volume") if isinstance(pair.get("volume"), dict) else {}
        txns = pair.get("txns") if isinstance(pair.get("txns"), dict) else {}
        h24 = txns.get("h24") if isinstance(txns.get("h24"), dict) else {}
        h1 = txns.get("h1") if isinstance(txns.get("h1"), dict) else {}
        m5 = txns.get("m5") if isinstance(txns.get("m5"), dict) else {}
        change = pair.get("priceChange") if isinstance(pair.get("priceChange"), dict) else {}
        return Market(
            address=address, pair_address=pair_address,
            symbol=str(base.get("symbol") or "UNKNOWN")[:32],
            name=str(base.get("name") or "Unknown token")[:80],
            price_usd=price, liquidity_usd=_number(liquidity.get("usd")),
            volume_24h_usd=_number(volume.get("h24")),
            buys_24h=int(_number(h24.get("buys"))), sells_24h=int(_number(h24.get("sells"))),
            pair_created_at_ms=int(_number(pair.get("pairCreatedAt"))) or None,
            volume_5m_usd=_number(volume.get("m5")), volume_1h_usd=_number(volume.get("h1")),
            buys_5m=int(_number(m5.get("buys"))), sells_5m=int(_number(m5.get("sells"))),
            buys_1h=int(_number(h1.get("buys"))), sells_1h=int(_number(h1.get("sells"))),
            price_change_5m_pct=_signed_number(change.get("m5")),
            price_change_1h_pct=_signed_number(change.get("h1")),
            price_change_6h_pct=_signed_number(change.get("h6")),
            price_change_24h_pct=_signed_number(change.get("h24")),
            market_cap_usd=_number(pair.get("marketCap")), fdv_usd=_number(pair.get("fdv")),
        )

    def fetch_markets(self, max_tokens: int = 180, extra_addresses: list[str] | None = None) -> list[Market]:
        if max_tokens < 1 and not extra_addresses:
            return []
        discovered = self.discover_addresses(max_tokens=max_tokens) if max_tokens > 0 else []
        addresses = list(dict.fromkeys(discovered + [
            a.strip() for a in (extra_addresses or []) if isinstance(a, str) and a.strip()
        ]))
        diagnostics = {
            "discovered_profiles": int(getattr(self, "_last_source_counts", {}).get("profiles", 0)),
            "discovered_addresses": len(discovered),
            "token_requests": 0,
            "malformed_pair_responses": 0,
            "rejected_pairs": 0,
            "non_solana_pairs": 0,
            "base_token_mismatches": 0,
            "invalid_price_or_pair_id": 0,
            "accepted_tokens": 0,
        }
        diagnostics.update({("source_" + key): value for key, value in getattr(self, "_last_source_counts", {}).items()})
        best_by_address: dict[str, Market] = {}
        requested = set(addresses)
        # DexScreener's documented batch endpoint accepts up to 30 mints per call.
        # This replaces one HTTP request per token with roughly one request per 30.
        for offset in range(0, len(addresses), 30):
            batch = addresses[offset:offset + 30]
            if not batch:
                continue
            url = TOKENS_URL.format(addresses=",".join(batch))
            diagnostics["token_requests"] += 1
            try:
                payload = self._get_json(url)
            except MarketDataError as exc:
                log.warning("Skipping market batch %s-%s: %s", offset, offset + len(batch), exc)
                continue
            pairs = payload.get("pairs", []) if isinstance(payload, dict) else payload
            if not isinstance(pairs, list):
                diagnostics["malformed_pair_responses"] += 1
                log.warning("Skipping malformed batch response")
                continue
            batch_set = set(batch)
            for pair in pairs:
                if not isinstance(pair, dict):
                    diagnostics["rejected_pairs"] += 1
                    continue
                if pair.get("chainId") != "solana":
                    diagnostics["non_solana_pairs"] += 1
                    continue
                base = pair.get("baseToken") if isinstance(pair.get("baseToken"), dict) else {}
                if base.get("address") not in batch_set:
                    diagnostics["base_token_mismatches"] += 1
                    continue
                market = self._market_from_pair(pair, requested)
                if market is None:
                    diagnostics["invalid_price_or_pair_id"] += 1
                    continue
                previous = best_by_address.get(market.address)
                if previous is None or market.liquidity_usd > previous.liquidity_usd:
                    best_by_address[market.address] = market
        markets = list(best_by_address.values())
        diagnostics["accepted_tokens"] = len(markets)
        diagnostics["rejected_tokens"] = max(0, len(addresses) - len(markets))
        self.last_diagnostics = diagnostics
        return markets
