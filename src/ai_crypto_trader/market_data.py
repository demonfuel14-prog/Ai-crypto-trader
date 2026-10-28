"""Public market data adapter. Treat all upstream fields as untrusted."""
from dataclasses import dataclass
from typing import Any, Callable
import logging
import math
import time

import requests

log = logging.getLogger(__name__)
PROFILE_URL = "https://api.dexscreener.com/token-profiles/latest/v1"
TOKEN_PAIRS_URL = "https://api.dexscreener.com/latest/dex/tokens/{address}"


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
    """Small resilient client with bounded retries, pacing, and in-memory TTL cache.

    The cache is intentionally process-local: it reduces duplicate requests during
    short bursts without treating old market data as indefinitely current.
    """

    def __init__(
        self,
        timeout_seconds: float = 10.0,
        session=None,
        *,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.5,
        min_request_interval_seconds: float = 0.25,
        cache_ttl_seconds: float = 15.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if retry_backoff_seconds < 0 or min_request_interval_seconds < 0 or cache_ttl_seconds < 0:
            raise ValueError("retry, pacing, and cache durations must be >= 0")
        self.timeout_seconds = timeout_seconds
        self.session = session or requests.Session()
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self.min_request_interval_seconds = min_request_interval_seconds
        self.cache_ttl_seconds = cache_ttl_seconds
        self._sleep = sleep
        self._clock = clock
        self._last_request_at: float | None = None
        self._cache: dict[str, tuple[float, Any]] = {}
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
                    url,
                    timeout=self.timeout_seconds,
                    headers={"User-Agent": "Ai-crypto-trader/0.2"},
                )
                response.raise_for_status()
                payload = response.json()
                self._cache[url] = (self._clock(), payload)
                return payload
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                response = getattr(exc, "response", None)
                status = getattr(response, "status_code", None)
                # Retry only transient transport errors, rate limits, and server errors.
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

    def discover_addresses(self) -> list[str]:
        payload = self._get_json(PROFILE_URL)
        if not isinstance(payload, list):
            raise MarketDataError("Token profiles response must be a list")
        seen: set[str] = set()
        addresses: list[str] = []
        for item in payload:
            if not isinstance(item, dict) or item.get("chainId") != "solana":
                continue
            address = item.get("tokenAddress")
            if isinstance(address, str) and address.strip() and address not in seen:
                seen.add(address)
                addresses.append(address)
        return addresses

    def fetch_markets(self, max_tokens: int = 30, extra_addresses: list[str] | None = None) -> list[Market]:
        if max_tokens < 1 and not extra_addresses:
            return []
        discovered = self.discover_addresses()[:max_tokens] if max_tokens > 0 else []
        # Always include currently held tokens, even when discovery stops listing them.
        addresses = list(dict.fromkeys(discovered + [
            a for a in (extra_addresses or []) if isinstance(a, str) and a.strip()
        ]))
        diagnostics = {
            "discovered_profiles": len(discovered),
            "token_requests": len(addresses),
            "malformed_pair_responses": 0,
            "rejected_pairs": 0,
            "non_solana_pairs": 0,
            "base_token_mismatches": 0,
            "invalid_price_or_pair_id": 0,
            "accepted_tokens": 0,
        }
        markets: list[Market] = []
        for address in addresses:
            try:
                payload = self._get_json(TOKEN_PAIRS_URL.format(address=address))
            except MarketDataError as exc:
                log.warning("Skipping token %s: %s", address, exc)
                continue
            if not isinstance(payload, dict) or not isinstance(payload.get("pairs", []), list):
                diagnostics["malformed_pair_responses"] += 1
                log.warning("Skipping malformed pair response for %s", address)
                continue
            candidates = []
            for pair in payload.get("pairs", []):
                if not isinstance(pair, dict):
                    diagnostics["rejected_pairs"] += 1
                    continue
                if pair.get("chainId") != "solana":
                    diagnostics["non_solana_pairs"] += 1
                    continue
                base = pair.get("baseToken") if isinstance(pair.get("baseToken"), dict) else {}
                if base.get("address") != address:
                    # The token profile identifies the token being researched. Avoid
                    # assigning a quote token the base token's symbol/price by mistake.
                    diagnostics["base_token_mismatches"] += 1
                    continue
                price = _number(pair.get("priceUsd"))
                liquidity = pair.get("liquidity") if isinstance(pair.get("liquidity"), dict) else {}
                volume = pair.get("volume") if isinstance(pair.get("volume"), dict) else {}
                txns = pair.get("txns") if isinstance(pair.get("txns"), dict) else {}
                h24 = txns.get("h24") if isinstance(txns.get("h24"), dict) else {}
                h1 = txns.get("h1") if isinstance(txns.get("h1"), dict) else {}
                m5 = txns.get("m5") if isinstance(txns.get("m5"), dict) else {}
                change = pair.get("priceChange") if isinstance(pair.get("priceChange"), dict) else {}
                buys = int(_number(h24.get("buys")))
                sells = int(_number(h24.get("sells")))
                pair_address = pair.get("pairAddress")
                if not price or not isinstance(pair_address, str) or not pair_address.strip():
                    diagnostics["invalid_price_or_pair_id"] += 1
                    continue
                candidates.append(Market(
                    address=address,
                    pair_address=pair_address,
                    symbol=str(base.get("symbol") or "UNKNOWN")[:32],
                    name=str(base.get("name") or "Unknown token")[:80],
                    price_usd=price,
                    liquidity_usd=_number(liquidity.get("usd")),
                    volume_24h_usd=_number(volume.get("h24")),
                    buys_24h=buys,
                    sells_24h=sells,
                    pair_created_at_ms=int(_number(pair.get("pairCreatedAt"))) or None,
                    volume_5m_usd=_number(volume.get("m5")),
                    volume_1h_usd=_number(volume.get("h1")),
                    buys_5m=int(_number(m5.get("buys"))),
                    sells_5m=int(_number(m5.get("sells"))),
                    buys_1h=int(_number(h1.get("buys"))),
                    sells_1h=int(_number(h1.get("sells"))),
                    price_change_5m_pct=_signed_number(change.get("m5")),
                    price_change_1h_pct=_signed_number(change.get("h1")),
                    price_change_6h_pct=_signed_number(change.get("h6")),
                    price_change_24h_pct=_signed_number(change.get("h24")),
                    market_cap_usd=_number(pair.get("marketCap")),
                    fdv_usd=_number(pair.get("fdv")),
                ))
            if candidates:
                markets.append(max(candidates, key=lambda m: m.liquidity_usd))
                diagnostics["accepted_tokens"] += 1
        diagnostics["rejected_tokens"] = len(addresses) - diagnostics["accepted_tokens"]
        self.last_diagnostics = diagnostics
        return markets
