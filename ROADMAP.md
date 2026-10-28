# Canonical Roadmap & AI Handoff

Last updated: 2026-10-28
Project: demonfuel14-prog/Ai-crypto-trader
Current state: Phases 0 and 6 implemented; Phases 1–5 have code in place, with Windows/local-network acceptance checks still required. Recent CI runs cover dashboard, evaluation, diagnostics, env-file loading, and ledger recovery; see the latest Actions run before claiming final test status.

## Mission
Build a clean, modular Solana market research and autonomous paper-trading agent inspired by the user's video. It discovers markets, validates untrusted data, scores opportunities, applies centralized risk controls, simulates entries/exits, persists an auditable ledger, and exposes a local monitoring dashboard. Runs on the user's Windows PC; always-on hosting is not required.

## Non-negotiable boundaries
1. This repository is independent of `ai-meme-coin-sniper`; never modify that repository.
2. PAPER ONLY. No wallet signing, private keys, or real trades without an explicit user request and separate security review.
3. Do not claim local Windows or live-endpoint tests passed unless actually run.
4. No paid AI API is required for the baseline. Use deterministic rules and public data, with pacing and bounded retries.
5. Never request or store a seed phrase/private key.
6. Preserve portfolio state; never reset the ledger without explicit consent.

## Phase tracker

| Phase | Status | Notes |
|---|---|---|
| 0 — Repository safety | COMPLETE | Separate repo and no-live-trading boundary documented. |
| 1 — Reliable foundation | IMPLEMENTED; local acceptance pending | Config, scanner, explainable scoring, risk controls, paper ledger, engine, CLI, CI. |
| 2 — Market-data quality | IMPLEMENTED; provider freshness limitation remains | Request pacing/cache/retries, pair-age gate, rejection diagnostics. Upstream quote timestamp unavailable. |
| 3 — Simulation realism | CORE COMPLETE; partial exits deferred | Fees/slippage estimates, atomic JSON writes, state validation, accounting invariant, restart and orphan-temp-file tests. |
| 4 — Strategy evaluation | IMPLEMENTED; representative data needed | Chronological replay, walk-forward windows, threshold sensitivity. Not profitability evidence. |
| 5 — Windows operations | IMPLEMENTED; local verification pending | Windows launcher, safe automatic `.env` loader, status command, operational guide. User PC and real endpoint still need smoke tests. |
| 6 — Dashboard/monitoring | IMPLEMENTED | Read-only localhost dashboard, portfolio/PnL estimates, recent paper activity, last scan/error, data freshness caveat, validation diagnostics. |
| 7 — Live trading | NOT AUTHORIZED | Out of scope; requires explicit request and separate security/threat review. |

## Implemented functionality
- DexScreener token-profile discovery and Solana pair filtering; selects a valid base-token pair with strongest liquidity.
- Timeouts, configurable request pacing, short successful-response cache, bounded retries for transient/429/5xx errors, and no retries for ordinary 4xx errors.
- Diagnostics for malformed pair responses, rejected pairs, non-Solana pairs, base-token mismatches, invalid price/pair IDs, and accepted tokens.
- Optional minimum pair-age gate; rejects future-dated pair timestamps.
- Explainable deterministic scoring; centralized position, liquidity, duplicate-position, stop-loss, take-profit, and daily-realized-loss controls.
- Paper portfolio with estimated fees/slippage, atomic state writes, finite-number/schema checks, accounting invariant, restart persistence, and no same-cycle re-entry after exit.
- CLI: `--once`, `--show-status`, `--backtest PATH`, `--walk-forward PATH`, `--robustness PATH`, `--dashboard`.
- Dashboard binds to localhost only; read-only, no order or risk-setting controls.
- Simple dependency-free `.env` loader accepts only `TRADER_*` keys and never overrides existing environment variables.
- CI matrix targets Python 3.11 and 3.12. All unit tests run offline and do not require API credentials.

## Remaining acceptance checks
1. Run latest GitHub Actions matrix to green after the latest commit; report the exact run URL and test counts.
2. On the user's Windows clone, run unit tests, backtest/walk-forward/robustness sample commands, `--once`, `--show-status`, then continuous `--dashboard`.
3. Confirm the public DexScreener endpoint works and respects current provider rate limits from the user's network.
4. Inspect runtime output and persisted files without resetting `data/paper_state.json`.

## Known limitations / risks
- The adapter has no provider quote timestamp; it records local observation time but cannot prove upstream freshness.
- The bundled history is a tiny smoke-test fixture, not an evaluation dataset. Walk-forward folds each start with fresh virtual cash; baseline parameters are not trained on warm-up data.
- Parameter robustness compares nearby score/liquidity thresholds; it does not optimize or guarantee a winner.
- Partial exits are not implemented.
- Paper fills cannot reproduce on-chain fees, latency, MEV, failed transactions, or all pool changes/slippage.
- The bot stops when the PC sleeps/shuts down or loses connectivity.
- External push notifications are not configured; runtime errors and recent paper activity are shown in the local dashboard and console logs.
- No profitability claim is justified until broad, representative out-of-sample data has been evaluated after estimated costs.

## Protocol for future work
1. Read this roadmap, README, CHANGELOG, `docs/DECISIONS.md`, and `docs/OPERATIONS.md`.
2. Inspect current code and latest CI run before assuming it works.
3. Add tests for each behavior change, run available tests, and report exact results.
4. Update this file and CHANGELOG with actual status, remaining work, and verification links.
5. Never modify `ai-meme-coin-sniper`; never enable real-money trading.

## Latest handoff
- Repository: `demonfuel14-prog/Ai-crypto-trader`, default branch `main`.
- Local clone reported by user: `C:\Users\remin\Projects\Ai-crypto-trader`.
- Current feature additions: dashboard/runtime status, market rejection diagnostics, walk-forward and parameter sensitivity reports, safe `.env` loader, orphan-temp ledger recovery tests.
- CI status: check newest run at https://github.com/demonfuel14-prog/Ai-crypto-trader/actions before declaring all tests green. Prior green run 40630030219 covered dashboard rendering; prior green run 40630098075 covered CLI integration; subsequent additions are pending validation at time of this edit.
- Manual check needed: user's local Windows smoke test and real public endpoint.
