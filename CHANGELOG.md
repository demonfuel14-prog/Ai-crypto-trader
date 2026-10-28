# Changelog

All meaningful changes and validation results should be recorded here.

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
