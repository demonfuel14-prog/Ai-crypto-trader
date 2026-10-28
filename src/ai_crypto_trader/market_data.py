"""Public market data adapter. Treat all upstream fields as untrusted."""
from dataclasses import dataclass
from typing import Any
import logging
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


class MarketDataError(RuntimeError):
    """Raised when upstream data cannot be safely interpreted."""


def _number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
        return result if result >= 0 and result == result else default
    except (TypeError, ValueError):
        return default


class DexScreenerClient:
    def __init__(self, timeout_seconds: float = 10.0, session=None):
        self.timeout_seconds = timeout_seconds
        self.session = session or requests.Session()

    def _get_json(self, url: str) -> Any:
        try:
            response = self.session.get(url, timeout=self.timeout_seconds,
                                        headers={"User-Agent": "Ai-crypto-trader/0.1"})
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            raise MarketDataError(f"Market data request failed: {exc}") from exc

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

    def fetch_markets(self, max_tokens: int = 30) -> list[Market]:
        if max_tokens < 1:
            return []
        try:
            addresses = self.discover_addresses()[:max_tokens]
        except MarketDataError:
            raise
        markets: list[Market] = []
        for address in addresses:
            try:
                payload = self._get_json(TOKEN_PAIRS_URL.format(address=address))
            except MarketDataError as exc:
                log.warning("Skipping token %s: %s", address, exc)
                continue
            if not isinstance(payload, dict) or not isinstance(payload.get("pairs", []), list):
                log.warning("Skipping malformed pair response for %s", address)
                continue
            candidates = []
            for pair in payload.get("pairs", []):
                if not isinstance(pair, dict) or pair.get("chainId") != "solana":
                    continue
                base = pair.get("baseToken") if isinstance(pair.get("baseToken"), dict) else {}
                quote = pair.get("quoteToken") if isinstance(pair.get("quoteToken"), dict) else {}
                price = _number(pair.get("priceUsd"))
                liquidity = pair.get("liquidity") if isinstance(pair.get("liquidity"), dict) else {}
                volume = pair.get("volume") if isinstance(pair.get("volume"), dict) else {}
                txns = pair.get("txns") if isinstance(pair.get("txns"), dict) else {}
                h24 = txns.get("h24") if isinstance(txns.get("h24"), dict) else {}
                buys = int(_number(h24.get("buys")))
                sells = int(_number(h24.get("sells")))
                pair_address = pair.get("pairAddress")
                token_address = base.get("address")
                if not price or not pair_address or not token_address:
                    continue
                if token_address != address and quote.get("address") != address:
                    continue
                candidates.append(Market(
                    address=address,
                    pair_address=str(pair_address),
                    symbol=str(base.get("symbol") or "UNKNOWN")[:32],
                    name=str(base.get("name") or "Unknown token")[:80],
                    price_usd=price,
                    liquidity_usd=_number(liquidity.get("usd")),
                    volume_24h_usd=_number(volume.get("h24")),
                    buys_24h=buys,
                    sells_24h=sells,
                    pair_created_at_ms=int(_number(pair.get("pairCreatedAt"))) or None,
                ))
            if candidates:
                markets.append(max(candidates, key=lambda m: m.liquidity_usd))
        return markets
