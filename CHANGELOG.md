# Changelog

All meaningful changes and validation results should be recorded here.

## 2026-10-28 — Phase 4 first historical replay
- Added a deterministic JSONL replay runner with timezone-aware, strictly increasing timestamps and market input validation.
- Replay reports closed trades, realized PnL, win rate, profit factor, estimated fees, max drawdown, average hold time, and ending equity estimate.
- Added CLI mode `main.py --backtest examples/sample_snapshots.jsonl`; it does not initialize or modify the paper portfolio state.
- Added a small example dataset and five offline replay tests, including a regression test that runs the bundled dataset with default settings.
- Validation: GitHub Actions run 40629250950 passed 31 tests on Python 3.11 and 3.12; CLI integration run 40629097905 passed.
- Remaining: walk-forward validation, parameter robustness, data-gap analysis, and more detailed accounting tests. Replay output is not a profitability guarantee.

## 2026-10-28 — Phase 3 paper-ledger hardening
- Added strict persisted-state validation for expected schemas, finite numbers, positive prices/quantities, non-negative costs, and matching position keys.
- Added a ledger invariant: cash plus open-position cost basis must equal starting balance plus realized PnL within rounding tolerance.
- Rejects NaN/Infinity order values and impossible slippage settings; JSON persistence disallows non-standard NaN/Infinity values.
- Added regression tests for corrupt cash, mismatched accounting, non-finite orders, and configuration bounds.
- Validation: GitHub Actions run 40628868784 passed on Python 3.11 and 3.12, 26 tests on each version.
- Remaining: partial exits are not implemented; add only with explicit cost-basis allocation tests.

## 2026-10-28 — Phase 2 market-data resilience
- Added configurable request pacing (default 250 ms between network requests), 15-second in-memory successful-response cache, and bounded exponential retry backoff for transient transport errors, HTTP 429, and HTTP 5xx responses.
- Ordinary client errors (for example HTTP 400) are not retried; failed responses are not cached.
- Added tests for transient retries, cache reuse, and non-retryable client errors.
- Added environment settings and operator documentation for retry, pacing, and cache behavior.
- Validation: GitHub Actions run 40628568146 passed on Python 3.11 and 3.12, with 16 tests passing on each version. An initial syntax error in engine wiring was caught by CI and fixed before this green run.
- Remaining: freshness visibility, stricter pair-age/data validation, and provider abstraction.

## 2026-10-28 — Phase 1 foundation
- Added modular Python package: config, DexScreener market-data adapter, explainable strategy scoring, risk manager, persistent paper trader, and autonomous scan/manage cycle.
- Added CLI flags for one-cycle paper smoke tests and portfolio status.
- Added Windows batch launcher, environment template, operating guide, and GitHub Actions test workflow.
- Added tests for strategy eligibility, risk gates, API response validation, paper accounting and restart persistence, market-data outage handling, and avoiding same-cycle re-entry after exit.
- Hardened data parsing to reject non-finite numeric values and prevent symbol/price mismatches when a researched token is only the quote token.
- Fixed a floating-point threshold edge case found by CI tests.
- Validation: GitHub Actions run 40626878454 passed on Python 3.11 and 3.12; 13 unit tests passed on each version. Workflow URL: https://github.com/demonfuel14-prog/Ai-crypto-trader/actions/runs/40626878454
- Important limitation: this validates CI unit tests only. The user's Windows environment and live market-data endpoint have not yet been smoke-tested. No real trading or wallet functionality exists.
- Next: user runs the clean Windows setup and test commands in docs/OPERATIONS.md, then a one-cycle paper smoke test. After that, harden data pacing/cache/retry and build replay-based evaluation.
