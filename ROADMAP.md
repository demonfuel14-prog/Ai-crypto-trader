# Canonical Roadmap & AI Handoff

Last updated: 2026-10-28
Project: demonfuel14-prog/Ai-crypto-trader
Status: Phase 1 foundation implemented; Phase 2 request resilience and optional pair-age screening implemented; paper-ledger integrity checks added; basic chronological JSONL backtesting implemented. GitHub Actions run 40629250950 passed 31 tests on Python 3.11 and 3.12. Windows smoke test still required.

## Mission
Build a clean, modular Solana token research and autonomous paper-trading agent inspired by the autonomous operating loop in the user's video. It should discover markets, validate data, score opportunities, apply risk controls, simulate entries/exits, persist state, and produce auditable logs. It runs on the user's Windows PC while it is on; always-on hosting is not a requirement.

## Non-negotiable boundaries
1. This repository is independent of ai-meme-coin-sniper. Never copy into or modify that repository as part of this project.
2. Default and current mode is PAPER ONLY. Do not add live wallet signing, private-key handling, or real trades without explicit user approval and a separate security review.
3. Do not claim tests or local Windows runs passed unless actually executed. GitHub edits alone do not prove the code runs on the user's PC.
4. No paid AI API is required for the baseline. Prefer deterministic rules and public market-data endpoints; respect rate limits.
5. Protect secrets and user funds. Never request a seed phrase or private key in chat.
6. Preserve persistent state. Never reset trade history or portfolio state without explicit consent.

## Current implementation snapshot
- [x] Separate private repository confirmed: demonfuel14-prog/Ai-crypto-trader.
- [x] Canonical README, roadmap, architecture decisions, changelog, and Windows operating guide.
- [x] Modular config, DexScreener market-data adapter, token scoring, centralized risk gates, persistent paper trader, and autonomous cycle engine.
- [x] Windows launcher and one-cycle/status CLI.
- [x] Unit tests for scoring, risk gates, data validation, persistence/restart, outage handling, and same-cycle re-entry prevention.
- [x] GitHub Actions unit tests pass on Python 3.11 and 3.12: 13 tests each, at commit ce6acf9d033b1cdf4e9bd2eec2b019e55bc54792.
- [x] User reports clean Windows setup and automated tests are working (local test output was not independently observed by the assistant).
- [ ] Run the first one-cycle paper smoke test and inspect output/state.
- [ ] Verify live market-data endpoint behavior and rate limits from the user's network.
- [x] Add bounded request pacing, successful-response TTL cache, and retry/backoff for transient transport, rate-limit, and server errors; latest CI run 40628568146 passes 16 tests on Python 3.11 and 3.12.
- [ ] Add explicit stale-data visibility, pair-age validation, and richer malformed-field diagnostics.
- [x] Add first deterministic historical replay runner and report metrics from timestamped JSONL snapshots.
- [ ] Add walk-forward validation, parameter robustness, and richer reporting.
- [ ] Add optional dashboard only after core engine is stable.
- [ ] Consider real execution only after explicit approval, threat modeling, and independent security review.

## Phases and acceptance criteria

### Phase 0 — Repository safety and scope — COMPLETE
- Confirm repository identity and permissions.
- Keep all work inside this repository.
- Document no-wallet/no-live-trading boundary.
- Acceptance: original repository untouched; new repo contains canonical roadmap.

### Phase 1 — Reliable foundation — IMPLEMENTED; LOCAL WINDOWS VALIDATION PENDING
- Config with safe defaults and environment overrides.
- Market data client with timeouts, HTTP error handling, schema validation, Solana-chain filtering, deduplication.
- Explainable strategy score and explicit reasons.
- Risk manager with position cap, max open positions, stop loss, take profit, cooldown-equivalent duplicate prevention, daily loss guard.
- Persistent paper ledger with atomic JSON writes and restart recovery.
- Engine loop, structured logs, one-shot mode, clean Ctrl+C shutdown.
- Unit tests requiring no internet.
- Acceptance so far: 13 tests pass in GitHub Actions on Python 3.11 and 3.12. Still required: local Windows clean setup, one-shot smoke test, and live endpoint check.

### Phase 2 — Market-data quality — IN PROGRESS
- [x] Add configurable request pacing (default minimum 0.25 seconds between network requests).
- [x] Add a process-local successful-response cache with a 15-second default TTL.
- [x] Add bounded exponential backoff (2 retries by default) for transient transport errors, HTTP 429, and HTTP 5xx; do not retry ordinary HTTP 4xx responses.
- [x] Add unit tests for transient retry, cache reuse, and non-retryable HTTP 400 responses.
- [x] Add optional minimum pair-age filter and reject future-dated pair timestamps; minimum age defaults to 0 to avoid filtering new tokens unless configured.
- [ ] Validate liquidity, volume, price, buy/sell counts, mint/pair identifiers more strictly.
- [ ] Make source-data freshness visible in engine results and detect stale quotes; current local cache TTL only bounds this process's cache age, not the provider's upstream timestamp.
- [ ] Add provider abstraction so data sources can be swapped.
- Acceptance: fixtures cover missing fields, malformed payloads, HTTP errors, empty results, duplicates, non-Solana pairs; freshness and age boundaries have explicit tests.

### Phase 3 — Simulation realism — IN PROGRESS
- [x] Model entry/exit fees and configurable slippage; clearly label estimates.
- [x] Evaluate exits on each cycle and prevent duplicate same-cycle re-entry.
- [x] Validate persisted state for finite numeric values, expected position/trade schemas, and accounting consistency at startup.
- [x] Check the invariant: cash + open-position cost basis equals starting balance + realized PnL, within a small rounding tolerance.
- [x] Reject non-finite order amounts/prices and impossible slippage settings; JSON state writes disallow NaN/Infinity.
- [ ] Add partial-exit support only with explicit cost-basis allocation tests; it is not currently implemented.
- [ ] Expand ledger reconciliation and test recovery from interrupted writes.
- Acceptance: accounting tests cover complete exits, restart, stop-loss, take-profit, daily loss limits, and invalid/non-finite values; partial exits remain future work.

### Phase 4 — Strategy evaluation — IN PROGRESS
- [x] Add a JSONL historical replay runner; it requires timezone-aware, strictly increasing timestamps and does not use future snapshots to make earlier decisions.
- [x] Report closed trade count, win rate, realized PnL, profit factor, estimated fees, max drawdown, average hold time, ending equity estimate, and closed trade details.
- [x] Add an example dataset and offline tests for replay metrics, invalid prices, timezone handling, and chronology violations.
- [ ] Add chronological train/validation splits and walk-forward testing; avoid optimizing to one dataset.
- [ ] Add parameter robustness and richer diagnostics for open positions/data gaps.
- Acceptance: repeatable test reports and explicit limitations; no claim of profitability from a tiny sample.

### Phase 5 — Operational readiness on Windows
- Windows launcher, .env.example, logs, health/status output, graceful Ctrl+C.
- Test Python 3.11+ and a clean venv on the user's machine.
- Acceptance: setup guide works from a fresh clone; restart preserves paper ledger.

### Phase 6 — Optional dashboard and notifications
- Only after engine stability, add local dashboard and optional alerts.
- Dashboard must show data freshness, simulation mode, balance, open positions, realized/unrealized PnL, errors, and stop status.
- Acceptance: UI cannot silently bypass risk controls.

### Phase 7 — Security review / any live-trading proposal
- Not authorized by this roadmap.
- Requires explicit user request, separate design review, key isolation, limited permissions, transaction simulation, kill switch, spend limits, and manual confirmation.
- Never store seed phrases in repository or plain-text config. Do not enable live trading by default.

## Current known limitations
- DexScreener public endpoints are not guaranteed to be stable or unlimited; current adapter has timeout and schema checks but no persistent cache or retry/backoff.
- Heuristic scoring does not establish expected profitability.
- Paper fills cannot fully model on-chain fees, latency, MEV, failed transactions, or pool changes.
- A local PC process stops when the PC sleeps, shuts down, or loses connectivity.
- The user still needs to run initial setup and smoke test on Windows.
- .env.example documents variables, but main.py does not automatically load a .env file; set environment variables in PowerShell or use the Windows process environment.

## Protocol for every new AI/conversation
1. Read this file, README.md, docs/DECISIONS.md, CHANGELOG.md, and docs/OPERATIONS.md.
2. Inspect the latest code, branch, commit, and CI results before assuming anything works.
3. Identify the current phase, last completed acceptance criteria, known failures, and next unchecked tasks.
4. Make small, reviewable changes only in this repository.
5. Add/update tests with each behavior change.
6. Run all available tests; report exact commands and results honestly.
7. Update CHANGELOG.md and this roadmap with actual outcomes, commit/PR links, and remaining work.
8. Never touch ai-meme-coin-sniper; never switch on real-money execution.

## Handoff template (update at each milestone)
- Date:
- Current phase: Phase 2 market-data quality, Phase 3 simulation hardening, and Phase 4 replay evaluation are in progress.
- Files changed: `market_data.py`, `config.py`, `engine.py`, `strategy.py`, `paper_trader.py`, `tests/test_market_data.py`, `tests/test_strategy_risk.py`, `tests/test_paper_trader.py`, `tests/test_config.py`, `.env.example`, `README.md`, `docs/OPERATIONS.md`.
- Tests run and exact results: GitHub Actions run 40629250950 passed on Python 3.11 and 3.12, 31 tests per version, including execution of the bundled example replay. The CLI integration commit also passed in run 40629097905. Coverage includes transient retry, cache reuse, non-retryable HTTP 400, pair-age filtering, future timestamps, invalid ledger state, accounting mismatch, and non-finite order/config values. Earlier intermediate commits had a syntax error in engine wiring; it was fixed and CI is green.
- Manual checks still needed: one-cycle Windows smoke test; real endpoint behavior from user's network.
- Known bugs/risks: source freshness is not yet surfaced to the engine; minimum pair age is disabled by default; heuristic strategy remains unproven; partial exits are not implemented.
- Next 3 actions: improve replay robustness and add walk-forward validation; add explicit source-data freshness diagnostics and malformed-field tests; continue ledger reconciliation and interrupted-write recovery tests.
- Last verified code/test milestone: 40629250950 (31 tests passing on Python 3.11 and 3.12); documentation changes follow on main.
