#!/usr/bin/env python3
"""Six-hour Pump.fun research radar. Read-only: no wallet, signing, or trade execution."""
from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data" / "pumpfun_radar"
BASE_URL = "https://pumpdata.fun"
CSV_FIELDS = [
    "observed_at", "lane", "symbol", "name", "mint", "age_min",
    "market_cap_usd", "volume_12h_usd", "volume_to_mcap", "net_sol",
    "top10_share", "bundle_share", "holders", "trades_per_s",
    "below_high_pct", "bots", "misses", "score", "label", "target_stage",
]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        result = float(value)
        return result if result == result and abs(result) != float("inf") else None
    except (TypeError, ValueError):
        return None


def first_value(row: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in row and row[key] is not None:
            return row[key]
    return None


def target_stage(market_cap: float | None) -> str:
    if market_cap is None:
        return "UNKNOWN"
    if market_cap >= 100_000:
        return "HIT_100K"
    if market_cap >= 60_000:
        return "NEAR_100K"
    if market_cap >= 5_000:
        return "EARLY"
    return "LOW_CAP"


def score_candidate(row: dict[str, Any]) -> tuple[int, str, list[str], list[str]]:
    """Explainable research score, not a probability or trade recommendation."""
    score = 15
    strengths: list[str] = []
    risks: list[str] = []
    marks = row.get("marks") if isinstance(row.get("marks"), dict) else {}

    volume_ratio = as_float(first_value(row, "volume_to_mcap", "volmc"))
    top10 = as_float(first_value(row, "top10_share", "top10"))
    bundle = as_float(first_value(row, "bundle_share", "bundle"))
    pace = as_float(first_value(row, "trades_per_s", "pace"))
    net_sol = as_float(first_value(row, "net_sol_6h_or_12h", "net_sol", "net_sol_1h"))
    below_high = as_float(first_value(row, "below_high_pct", "off_high"))
    bot_state = str(row.get("bots", "unknown")).lower()

    if volume_ratio is not None:
        if 2 <= volume_ratio <= 5:
            score += 18
            strengths.append("12h volume is 2–5× market cap")
        elif 1.5 <= volume_ratio < 2 or 5 < volume_ratio <= 7:
            score += 8
            risks.append("volume ratio is outside the preferred 2–5× band")
        elif volume_ratio > 7:
            risks.append("extreme turnover may be churn or bot activity")
        else:
            risks.append("volume is light relative to market cap")

    if top10 is not None:
        if top10 <= 0.20:
            score += 15
            strengths.append("top 10 holders own at most 20%")
        elif top10 <= 0.30:
            score += 8
            strengths.append("top 10 holders are under 30%")
        else:
            score -= 18
            risks.append("top 10 holders exceed 30%")
    else:
        risks.append("top-10 holder share is unknown")

    if bundle is not None:
        if bundle <= 0.10:
            score += 15
            strengths.append("first-10-second buyer bundle is at most 10%")
        elif bundle <= 0.15:
            score += 8
            strengths.append("first-10-second buyer bundle is at most 15%")
        else:
            score -= 18
            risks.append("early buyer bundle exceeds 15%")
    else:
        risks.append("early buyer bundle is unknown")

    if pace is not None:
        if pace >= 2:
            score += 12
            strengths.append("trade pace is at least 2 per second")
        elif pace >= 1:
            score += 7
            strengths.append("trade pace is at least 1 per second")
        else:
            score -= 12
            risks.append("trade pace is below 1 per second")
    else:
        risks.append("trade pace is unknown")

    if bot_state in {"ok", "clear", "none", "false"}:
        score += 8
        strengths.append("feed does not flag a volume-bot pattern")
    elif bot_state not in {"unknown", "none_reported", ""}:
        score -= 15
        risks.append("feed flags or cannot clear a volume-bot pattern")
    else:
        risks.append("volume-bot status is unknown")

    if net_sol is not None:
        if net_sol > 25:
            score += 12
            strengths.append("meaningful positive net SOL flow")
        elif net_sol > 0:
            score += 6
            strengths.append("positive net SOL flow")
        elif net_sol < 0:
            score -= 15
            risks.append("net SOL flow is negative")
        else:
            risks.append("net SOL flow is flat")
    else:
        risks.append("net SOL flow is unknown")

    if below_high is not None:
        if 5 <= below_high <= 40:
            score += 5
            strengths.append("price is off its high without an extreme drawdown")
        elif below_high > 60:
            score -= 8
            risks.append("price is more than 60% below its recent high")

    # Use the provider's rule marks as a consistency check, not as extra points.
    misses = row.get("misses") or []
    if isinstance(misses, str):
        misses = [misses]
    misses = [str(item) for item in misses]
    for key, value in marks.items():
        if value == "bad" and key not in misses:
            misses.append(str(key))

    score = max(0, min(100, round(score)))
    hard_risk = (
        (top10 is not None and top10 > 0.30)
        or (bundle is not None and bundle > 0.30)
        or bot_state in {"bad", "flagged", "suspicious"}
    )
    if hard_risk:
        label = "REJECT / RISK"
    elif score >= 75 and not misses:
        label = "PRIORITY WATCH"
    elif score >= 60:
        label = "WATCH"
    else:
        label = "LOW CONFIDENCE"
    return score, label, strengths, risks


def flatten_feed(payload: Any, lane: str = "feed") -> list[dict[str, Any]]:
    """Accept current and future documented list envelopes without guessing at rows."""
    if isinstance(payload, list):
        rows = payload
        return [dict(item, radar_lane=lane) for item in rows if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    rows: list[dict[str, Any]] = []
    for key in ("pass", "near", "new", "hot", "coins", "rows", "results", "items", "tokens"):
        value = payload.get(key)
        if isinstance(value, list):
            rows.extend(dict(item, radar_lane=key if key in {"pass", "near", "new", "hot"} else lane)
                        for item in value if isinstance(item, dict))
    if not rows and any(k in payload for k in ("mint", "address", "token_address")):
        rows.append(dict(payload, radar_lane=lane))
    return rows


def merge_rows(*feeds: tuple[str, Any]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for lane, payload in feeds:
        for row in flatten_feed(payload, lane):
            mint = first_value(row, "mint", "address", "token_address")
            if not mint:
                continue
            key = str(mint)
            current = merged.setdefault(key, {})
            current.update(row)
            if "radar_lane" not in current:
                current["radar_lane"] = lane
    return list(merged.values())


class PumpDataClient:
    def __init__(self, api_key: str | None = None, timeout: int = 12):
        self.api_key = api_key.strip() if api_key else None
        self.timeout = timeout

    def get(self, path: str) -> Any:
        url = BASE_URL + path
        headers = {"User-Agent": "AiCryptoTrader-PumpFunRadar/1.0", "Accept": "application/json"}
        if self.api_key:
            headers["x-api-key"] = self.api_key
        request = Request(url, headers=headers, method="GET")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            body = exc.read(800).decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {exc.code} from {path}: {body}") from exc
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"request failed for {path}: {exc}") from exc

    def fetch_screen(self) -> Any:
        return self.get("/screener.json")

    def fetch_trending(self) -> Any:
        return self.get("/trending.json?" + urlencode({"window": "6h"}))

    def check_coin(self, mint: str) -> Any:
        path = f"/check/{mint}.json" if self.api_key else f"/free/check/{mint}.json"
        return self.get(path)


class Radar:
    def __init__(self, client: PumpDataClient, output_dir: Path, max_checks_per_hour: int = 6):
        self.client = client
        self.output_dir = output_dir
        self.max_checks_per_hour = max_checks_per_hour
        self.check_times: deque[float] = deque()
        self.checked_mints: set[str] = set()
        self.outcomes: dict[str, dict[str, Any]] = {}
        self.csv_path = output_dir / "scan_history.csv"
        self.snapshots_path = output_dir / "snapshots.jsonl"
        self.summary_path = output_dir / "coin_summary.json"
        self.check_dir = output_dir / "coin_checks"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.check_dir.mkdir(parents=True, exist_ok=True)
        if not self.csv_path.exists():
            with self.csv_path.open("w", newline="", encoding="utf-8") as handle:
                csv.DictWriter(handle, fieldnames=CSV_FIELDS).writeheader()

    def _may_check(self) -> bool:
        now = time.monotonic()
        while self.check_times and now - self.check_times[0] >= 3600:
            self.check_times.popleft()
        return len(self.check_times) < self.max_checks_per_hour

    def _check_coin(self, mint: str) -> None:
        if mint in self.checked_mints or not self._may_check():
            return
        self.check_times.append(time.monotonic())
        self.checked_mints.add(mint)
        try:
            result = self.client.check_coin(mint)
            path = self.check_dir / f"{mint}.json"
            path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
            logging.info("Saved deeper coin check: %s", mint)
        except RuntimeError as exc:
            logging.warning("Deeper check unavailable for %s: %s", mint, exc)

    def _record_rows(self, rows: list[dict[str, Any]], observed_at: str) -> list[dict[str, Any]]:
        prepared: list[dict[str, Any]] = []
        for row in rows:
            mint = str(first_value(row, "mint", "address", "token_address"))
            market_cap = as_float(first_value(row, "market_cap_usd", "mcap", "market_cap"))
            score, label, strengths, risks = score_candidate(row)
            item = {
                **row,
                "mint": mint,
                "market_cap_usd": market_cap,
                "observed_at": observed_at,
                "score": score,
                "label": label,
                "strengths": strengths,
                "risks": risks,
                "target_stage": target_stage(market_cap),
            }
            prepared.append(item)

            record = self.outcomes.setdefault(mint, {
                "mint": mint,
                "symbol": row.get("symbol"),
                "first_seen": observed_at,
                "last_seen": observed_at,
                "observations": 0,
                "first_cross_100k": None,
                "max_market_cap_usd": 0.0,
                "last_market_cap_usd": None,
                "best_score": 0,
            })
            record["last_seen"] = observed_at
            record["observations"] += 1
            record["last_market_cap_usd"] = market_cap
            if market_cap is not None:
                record["max_market_cap_usd"] = max(record["max_market_cap_usd"], market_cap)
                if market_cap >= 100_000 and record["first_cross_100k"] is None:
                    record["first_cross_100k"] = observed_at
            record["best_score"] = max(record["best_score"], score)

            csv_row = {
                "observed_at": observed_at,
                "lane": row.get("radar_lane", "feed"),
                "symbol": row.get("symbol"),
                "name": row.get("name"),
                "mint": mint,
                "age_min": first_value(row, "age_min", "age_minutes"),
                "market_cap_usd": market_cap,
                "volume_12h_usd": row.get("volume_12h_usd"),
                "volume_to_mcap": row.get("volume_to_mcap"),
                "net_sol": first_value(row, "net_sol_6h_or_12h", "net_sol", "net_sol_1h"),
                "top10_share": row.get("top10_share"),
                "bundle_share": row.get("bundle_share"),
                "holders": row.get("holders"),
                "trades_per_s": row.get("trades_per_s"),
                "below_high_pct": row.get("below_high_pct"),
                "bots": row.get("bots"),
                "misses": ",".join(row.get("misses", [])) if isinstance(row.get("misses", []), list) else row.get("misses"),
                "score": score,
                "label": label,
                "target_stage": item["target_stage"],
            }
            with self.csv_path.open("a", newline="", encoding="utf-8") as handle:
                csv.DictWriter(handle, fieldnames=CSV_FIELDS).writerow(csv_row)
        return prepared

    def scan_once(self) -> dict[str, Any]:
        observed_at = utc_now().isoformat()
        errors: list[str] = []
        screen: Any = {}
        trending: Any = {}
        try:
            screen = self.client.fetch_screen()
        except RuntimeError as exc:
            errors.append(str(exc))
        try:
            trending = self.client.fetch_trending()
        except RuntimeError as exc:
            errors.append(str(exc))

        rows = merge_rows(("screener", screen), ("trending", trending))
        prepared = self._record_rows(rows, observed_at)
        self._save_snapshot(observed_at, screen, trending, errors, prepared)
        self._save_summary()

        candidates = sorted(
            (item for item in prepared
             if item["score"] >= 60 and item.get("target_stage") in {"EARLY", "NEAR_100K", "HIT_100K"}),
            key=lambda item: (item["score"], as_float(item.get("net_sol_6h_or_12h") or item.get("net_sol")) or 0),
            reverse=True,
        )
        for item in candidates[:2]:
            self._check_coin(item["mint"])

        return {"observed_at": observed_at, "rows": prepared, "candidates": candidates, "errors": errors}

    def _save_snapshot(self, observed_at: str, screen: Any, trending: Any,
                       errors: list[str], prepared: list[dict[str, Any]]) -> None:
        entry = {
            "observed_at": observed_at,
            "screen": screen,
            "trending": trending,
            "errors": errors,
            "ranked": [
                {key: item.get(key) for key in (
                    "mint", "symbol", "name", "market_cap_usd", "volume_to_mcap",
                    "net_sol_6h_or_12h", "net_sol", "top10_share", "bundle_share",
                    "holders", "trades_per_s", "below_high_pct", "bots",
                    "misses", "score", "label", "target_stage", "radar_lane",
                )}
                for item in sorted(prepared, key=lambda r: r.get("score", 0), reverse=True)
            ],
        }
        with self.snapshots_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n")

    def _save_summary(self) -> None:
        summary = sorted(
            self.outcomes.values(),
            key=lambda item: (item["first_cross_100k"] is not None, item["max_market_cap_usd"]),
            reverse=True,
        )
        self.summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def print_scan(result: dict[str, Any]) -> None:
        print("\n" + "=" * 94)
        print(f"Pump.fun radar · {result['observed_at']} · {len(result['rows'])} tracked rows")
        if result["errors"]:
            for error in result["errors"]:
                print(f"DATA WARNING: {error}")
        candidates = result["candidates"]
        if not candidates:
            print("No candidates currently meet the watch threshold. That is a valid result.")
            return
        print(f"{'SCORE':>5}  {'MCAP':>11}  {'NET SOL':>9}  {'TOP10':>6}  {'BUNDLE':>7}  {'PACE':>6}  COIN / STATUS")
        for row in candidates[:12]:
            mcap = as_float(row.get("market_cap_usd"))
            net = as_float(first_value(row, "net_sol_6h_or_12h", "net_sol", "net_sol_1h"))
            top10 = as_float(row.get("top10_share"))
            bundle = as_float(row.get("bundle_share"))
            pace = as_float(row.get("trades_per_s"))
            print(
                f"{row['score']:>5}  "
                f"{('$'+format(mcap, ',.0f')) if mcap is not None else 'n/a':>11}  "
                f"{(format(net, '+.1f')) if net is not None else 'n/a':>9}  "
                f"{(format(top10*100, '.1f')+'%') if top10 is not None else 'n/a':>6}  "
                f"{(format(bundle*100, '.1f')+'%') if bundle is not None else 'n/a':>7}  "
                f"{(format(pace, '.1f')) if pace is not None else 'n/a':>6}  "
                f"{str(row.get('symbol') or row.get('name') or row['mint'])[:20]} / {row['label']}"
            )
            if row.get("risks"):
                print("       risks: " + "; ".join(row["risks"][:3]))
        crossed = [item for item in candidates if item["target_stage"] == "HIT_100K"]
        if crossed:
            print(f"  {len(crossed)} visible candidates are already at/above $100K market cap; these are not early entries.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only six-hour Pump.fun research radar.")
    parser.add_argument("--hours", type=float, default=6.0, help="monitor duration in hours (default: 6)")
    parser.add_argument("--interval", type=int, default=60, help="seconds between scans (minimum: 30)")
    parser.add_argument("--once", action="store_true", help="perform one scan and exit")
    parser.add_argument("--output", type=Path, default=DATA_DIR, help="folder for CSV, JSONL and coin checks")
    parser.add_argument("--max-checks-per-hour", type=int, default=6,
                        help="deeper check requests per hour without a key (default: 6)")
    args = parser.parse_args()
    if args.hours <= 0 or args.hours > 24:
        parser.error("--hours must be greater than 0 and no more than 24")
    if args.interval < 30:
        parser.error("--interval must be at least 30 seconds to keep polling conservative")
    if args.max_checks_per_hour < 0 or args.max_checks_per_hour > 30:
        parser.error("--max-checks-per-hour must be between 0 and 30")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    api_key = os.getenv("PUMPDATA_API_KEY")
    if not api_key:
        logging.info("No PUMPDATA_API_KEY found; using public endpoints and limiting deep checks to %s/hour.",
                     args.max_checks_per_hour)
    else:
        logging.info("PumpData API key detected; it will be sent only as an HTTPS request header.")

    radar = Radar(PumpDataClient(api_key=api_key), args.output, args.max_checks_per_hour)
    end_at = time.monotonic() + (args.hours * 3600)
    scan_count = 0
    try:
        while True:
            started = time.monotonic()
            result = radar.scan_once()
            scan_count += 1
            Radar.print_scan(result)
            if args.once or time.monotonic() >= end_at:
                break
            delay = max(0, args.interval - (time.monotonic() - started))
            if delay:
                time.sleep(min(delay, max(0, end_at - time.monotonic())))
    except KeyboardInterrupt:
        logging.info("Stopped by user. Collected data has been saved.")
    except Exception:
        logging.exception("Radar stopped after an unexpected error; saved files are preserved.")
        return 2
    print("\nRadar finished.")
    print(f"Scans: {scan_count}")
    print(f"CSV: {radar.csv_path}")
    print(f"Snapshots: {radar.snapshots_path}")
    print(f"Coin summary: {radar.summary_path}")
    print("Read-only research only. No wallet connection or trading is implemented.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
