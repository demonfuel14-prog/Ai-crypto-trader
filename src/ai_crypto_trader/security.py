"""Cached, fail-closed RugCheck token risk screening (public read endpoint)."""
from dataclasses import dataclass
import logging
import math
import time
from typing import Any

import requests

log = logging.getLogger(__name__)
SUMMARY_URL = "https://api.rugcheck.xyz/v1/tokens/{mint}/report/summary"


@dataclass(frozen=True)
class SecurityReport:
    mint: str
    score_normalised: float
    lp_locked_pct: float | None
    risks: tuple[dict[str, str], ...]

    @property
    def allowed(self) -> bool:
        if not math.isfinite(self.score_normalised) or not 0 <= self.score_normalised <= 100:
            return False
        if self.score_normalised >= 50:
            return False
        if self.lp_locked_pct is not None:
            if not math.isfinite(self.lp_locked_pct) or not 0 <= self.lp_locked_pct <= 100:
                return False
            if self.lp_locked_pct < 10:
                return False
        for risk in self.risks:
            level = risk.get("level", "").lower()
            name = risk.get("name", "").lower()
            description = risk.get("description", "").lower()
            if level in {"danger", "critical", "high"}:
                return False
            if ("mint authority" in name or "freeze authority" in name) and (
                any(word in (name + " " + description) for word in ("enabled", "active", "not revoked"))
            ):
                return False
        return True


class RugCheckClient:
    """Public summary API client with a bounded cache and conservative error handling."""

    def __init__(self, session=None, cache_ttl_seconds: float = 3600,
                 min_request_interval_seconds: float = 1.0, timeout_seconds: float = 8.0,
                 clock=time.monotonic, sleep=time.sleep):
        self.session = session or requests.Session()
        self.cache_ttl_seconds = cache_ttl_seconds
        self.min_request_interval_seconds = min_request_interval_seconds
        self.timeout_seconds = timeout_seconds
        self.clock = clock
        self.sleep = sleep
        self._last_request_at: float | None = None
        self._cache: dict[str, tuple[float, SecurityReport]] = {}

    def check_token(self, mint: str) -> SecurityReport | None:
        cached = self._cache.get(mint)
        now = self.clock()
        if cached and now - cached[0] < self.cache_ttl_seconds:
            return cached[1]
        if self._last_request_at is not None:
            wait = self.min_request_interval_seconds - (now - self._last_request_at)
            if wait > 0:
                self.sleep(wait)
        self._last_request_at = self.clock()
        try:
            response = self.session.get(
                SUMMARY_URL.format(mint=mint), timeout=self.timeout_seconds,
                headers={"Accept": "application/json", "User-Agent": "Ai-crypto-trader/0.3"},
            )
            response.raise_for_status()
            payload: Any = response.json()
            if not isinstance(payload, dict):
                return None
            score = payload.get("score_normalised", payload.get("score_normalized"))
            if (not isinstance(score, (int, float)) or isinstance(score, bool)
                    or not math.isfinite(float(score)) or not 0 <= float(score) <= 100):
                return None
            lp_locked = payload.get("lpLockedPct")
            if lp_locked is not None:
                if (not isinstance(lp_locked, (int, float)) or isinstance(lp_locked, bool)
                        or not math.isfinite(float(lp_locked)) or not 0 <= float(lp_locked) <= 100):
                    return None
            raw_risks = payload.get("risks", [])
            if not isinstance(raw_risks, list):
                return None
            risks = []
            for item in raw_risks:
                if isinstance(item, dict):
                    risks.append({
                        "name": str(item.get("name", ""))[:120],
                        "level": str(item.get("level", ""))[:40],
                        "description": str(item.get("description", ""))[:300],
                    })
            report = SecurityReport(
                mint=mint, score_normalised=float(score),
                lp_locked_pct=float(lp_locked) if lp_locked is not None else None,
                risks=tuple(risks),
            )
            self._cache[mint] = (self.clock(), report)
            return report
        except (requests.RequestException, ValueError, TypeError, OverflowError) as exc:
            log.warning("RugCheck unavailable for %s: %s", mint, exc)
            return None
