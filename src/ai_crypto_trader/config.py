"""Configuration with safe defaults and environment overrides."""
from dataclasses import dataclass
import math
import os


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if value < 0:
        raise ValueError(f"{name} must be >= 0")
    return value


def _int(name: str, default: int) -> int:
    value = _float(name, float(default))
    if not value.is_integer():
        raise ValueError(f"{name} must be an integer")
    return int(value)


@dataclass(frozen=True)
class Settings:
    data_dir: str = "data"
    poll_seconds: int = 10
    starting_balance: float = 100.0
    position_size_usd: float = 10.0
    max_open_positions: int = 0
    min_liquidity_usd: float = 10000.0
    min_volume_24h_usd: float = 5000.0
    min_pair_age_minutes: float = 15.0
    min_score: float = 55.0
    max_discovery_tokens: int = 180
    reentry_cooldown_minutes: float = 30.0
    stop_loss_pct: float = 10.0
    take_profit_pct: float = 20.0
    daily_loss_limit_usd: float = 5.0
    entry_fee_pct: float = 0.5
    exit_fee_pct: float = 0.5
    slippage_pct: float = 1.0
    network_fee_usd: float = 0.01
    http_timeout_seconds: float = 10.0
    http_max_retries: int = 2
    http_retry_backoff_seconds: float = 0.5
    http_min_request_interval_seconds: float = 0.25
    market_cache_ttl_seconds: float = 5.0

    @classmethod
    def from_env(cls) -> "Settings":
        settings = cls(
            data_dir=os.getenv("TRADER_DATA_DIR", "data"),
            poll_seconds=_int("TRADER_POLL_SECONDS", 10),
            starting_balance=_float("TRADER_STARTING_BALANCE", 100.0),
            position_size_usd=_float("TRADER_POSITION_SIZE_USD", 10.0),
            max_open_positions=_int("TRADER_MAX_OPEN_POSITIONS", 0),
            min_liquidity_usd=_float("TRADER_MIN_LIQUIDITY_USD", 10000.0),
            min_volume_24h_usd=_float("TRADER_MIN_VOLUME_24H_USD", 5000.0),
            min_pair_age_minutes=_float("TRADER_MIN_PAIR_AGE_MINUTES", 15.0),
            min_score=_float("TRADER_MIN_SCORE", 55.0),
            max_discovery_tokens=_int("TRADER_MAX_DISCOVERY_TOKENS", 180),
            reentry_cooldown_minutes=_float("TRADER_REENTRY_COOLDOWN_MINUTES", 30.0),
            stop_loss_pct=_float("TRADER_STOP_LOSS_PCT", 10.0),
            take_profit_pct=_float("TRADER_TAKE_PROFIT_PCT", 20.0),
            daily_loss_limit_usd=_float("TRADER_DAILY_LOSS_LIMIT_USD", 5.0),
            entry_fee_pct=_float("TRADER_ENTRY_FEE_PCT", 0.5),
            exit_fee_pct=_float("TRADER_EXIT_FEE_PCT", 0.5),
            slippage_pct=_float("TRADER_SLIPPAGE_PCT", 1.0),
            network_fee_usd=_float("TRADER_NETWORK_FEE_USD", 0.01),
            http_timeout_seconds=_float("TRADER_HTTP_TIMEOUT_SECONDS", 10.0),
            http_max_retries=_int("TRADER_HTTP_MAX_RETRIES", 2),
            http_retry_backoff_seconds=_float("TRADER_HTTP_RETRY_BACKOFF_SECONDS", 0.5),
            http_min_request_interval_seconds=_float("TRADER_HTTP_MIN_REQUEST_INTERVAL_SECONDS", 0.25),
            market_cache_ttl_seconds=_float("TRADER_MARKET_CACHE_TTL_SECONDS", 5.0),
        )
        if settings.poll_seconds < 5:
            raise ValueError("TRADER_POLL_SECONDS must be at least 5 seconds")
        if settings.max_open_positions < 0:
            raise ValueError("TRADER_MAX_OPEN_POSITIONS must be 0 (balance-limited) or greater")
        if settings.max_discovery_tokens < 1 or settings.max_discovery_tokens > 600:
            raise ValueError("TRADER_MAX_DISCOVERY_TOKENS must be between 1 and 600")
        if settings.position_size_usd <= 0 or settings.starting_balance <= 0:
            raise ValueError("starting balance and position size must be positive")
        if settings.stop_loss_pct <= 0 or settings.take_profit_pct <= 0:
            raise ValueError("stop loss and take profit percentages must be positive")
        if settings.http_timeout_seconds <= 0:
            raise ValueError("HTTP timeout must be positive")
        if not 0 <= settings.min_score <= 100:
            raise ValueError("TRADER_MIN_SCORE must be between 0 and 100")
        if settings.http_max_retries > 5:
            raise ValueError("TRADER_HTTP_MAX_RETRIES must be at most 5")
        if settings.slippage_pct >= 100:
            raise ValueError("TRADER_SLIPPAGE_PCT must be less than 100")
        return settings
