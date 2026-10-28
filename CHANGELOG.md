## Unreleased — Expanded scanner and re-entry controls

- Broadened Solana discovery using recent profiles, latest/top boosts, community takeovers, and rotating DEX search queries.
- Replaced per-token market lookups with DexScreener's documented batches of up to 30 mints per request; expanded the rotating discovery cap to 180 tokens.
- Added a ranked DEX scanner table to the local dashboard with strategy gate, liquidity, volume, momentum, pair age, and links to DexScreener.
- Broadened default paper-entry gates to 15-minute pair age, $10,000 liquidity, $5,000 24-hour volume, and score 55 while retaining fail-closed RugCheck, stop-loss/take-profit, balance, and daily loss protections.
- Added a persisted 30-minute post-exit re-entry cooldown to reduce repeated stop-loss churn, and rotate capped candidate review across scans so the same first few candidates do not permanently starve the rest.
- Added diagnostics and tests for multi-source discovery, batched market data, scanner state, and re-entry cooldown.

## Balance-limited open positions

- Removed the default three-position cap. With `TRADER_MAX_OPEN_POSITIONS=0`, cash and position sizing determine how many paper positions can be opened; a positive setting remains an optional manual cap.
- Updated risk checks, dashboard wording, and regression tests.

# Changelog

## Overnight $100 paper-readiness audit

- Set defaults to a $100 paper balance, $10 position size, and $5 daily realized-loss entry lockout.
- Added an explicit fresh-run command that archives prior ledger, brain, runtime status, and market snapshots before initializing a clean paper account.
- Excluded closes without entry-feature memory from adaptive threshold tuning and added a positive tuning-path regression test.


All meaningful changes and validation results should be recorded here.

## 2026-10-28 — Phase 2–6 reliability, evaluation, and monitoring
- Added runtime status persistence with atomic writes, scan result/error visibility, local observation timestamps, explicit upstream quote-freshness caveat, and market validation diagnostics.
- Added counts for malformed pair responses, rejected pairs, non-Solana pairs, base-token mismatches, invalid price/pair identifiers, and accepted/rejected token profiles.
- Added a read-only localhost dashboard with paper-mode label, cash/equity and PnL estimates, open positions, latest scan/error, freshness caveat, validation diagnostics, and recent paper-trade activity. It cannot place trades or change risk limits.
- Added chronological walk-forward validation windows and parameter-sensitivity comparisons for nearby score/liquidity thresholds. Each validation fold resets virtual balance; the fixed heuristic is not trained or optimized on the warm-up data.
- Added dependency-free local `.env` parsing for `TRADER_*` settings; existing environment variables take precedence and other keys are rejected.
- Added tests for dashboard output/localhost-only binding, evaluation splits, market rejection diagnostics, safe env loading, and recovery when an orphan temporary state file exists.
- Added operator commands for dashboard, replay, walk-forward, and robustness analysis.
- Validation: GitHub Actions run 40630522907 passed 41 tests on Python 3.11 and 3.12. Run URL: https://github.com/demonfuel14-prog/Ai-crypto-trader/actions/runs/40630522907.
- Remaining: Windows local smoke test, real endpoint validation, representative historical data, upstream quote timestamps/provider abstraction, and optional external notifications. Partial exits remain deferred.

## 2026-10-28 — Phase 4 first historical replay
- Added a deterministic JSONL replay runner with timezone-aware, strictly increasing timestamps and market input validation.
- Replay reports closed trade count, realized PnL, win rate, profit factor, estimated fees, max drawdown, average hold time, and ending equity estimate.
- Added CLI mode `main.py --backtest examples/sample_snapshots.jsonl`; it does not initialize or modify the paper portfolio state.
- Added a small example dataset and offline replay tests. The sample is a smoke-test fixture, not a meaningful performance sample.
- Earlier validation: GitHub Actions run 40629250950 passed 31 tests on Python 3.11 and 3.12; CLI integration run 40629097905 passed.
- Remaining: broader representative out-of-sample data; no profitability claim is justified.

## 2026-10-28 — Phase 3 paper-ledger hardening
- Added strict persisted-state validation for expected schemas, finite numbers, positive prices/quantities, non-negative costs, and matching position keys.
- Added a ledger invariant: cash plus open-position cost basis equals starting balance plus realized PnL within rounding tolerance.
- Rejects NaN/Infinity order values and impossible slippage settings; JSON persistence disallows non-standard NaN/Infinity values.
- Added regression tests for corrupt cash, mismatched accounting, non-finite orders, and configuration bounds.
- Atomic writes use a temporary file and replace the prior ledger only after successful serialization. Partial exits are not implemented.

## 2026-10-28 — Phase 2 market-data resilience
- Added configurable request pacing, a 5-second in-memory successful-response cache, and bounded exponential backoff for transient transport errors, HTTP 429, and HTTP 5xx.
- Ordinary client errors are not retried; failed responses are not cached.
- Added tests for transient retries, cache reuse, and non-retryable client errors.
- Remaining: upstream quote timestamp unavailable; local observed time must not be confused with provider freshness.
