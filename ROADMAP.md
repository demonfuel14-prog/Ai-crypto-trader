# Canonical Roadmap & AI Handoff

Last updated: 2026-10-28
Project: demonfuel14-prog/Ai-crypto-trader
Status: Phase 1 foundation implemented; CI unit tests pass on Python 3.11 and 3.12. Windows smoke test still required.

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
- [ ] Run a clean Windows setup and local tests on the user's PC.
- [ ] Run the first one-cycle paper smoke test and inspect output/state.
- [ ] Verify live market-data endpoint behavior and rate limits from the user's network.
- [ ] Add stronger request pacing/cache/backoff and stale-data detection.
- [ ] Add historical/replay testing and richer reporting.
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

### Phase 2 — Market-data quality
- Validate pair age, liquidity, volume, price, buy/sell counts, mint/pair identifiers.
- Add request pacing, cache, retry/backoff for transient failures, and clear stale-data handling.
- Add provider abstraction so data sources can be swapped.
- Acceptance: fixtures cover missing fields, malformed payloads, HTTP errors, empty results, duplicates, non-Solana pairs.

### Phase 3 — Simulation realism
- Model entry/exit fees and configurable slippage; clearly label estimates.
- Make exits evaluate on each cycle; guard against duplicate entries and impossible balances.
- Add reconciliation and ledger invariants.
- Acceptance: accounting tests cover partial/complete exits, restart, stop-loss, take-profit, daily loss limits, and zero/negative values.

### Phase 4 — Strategy evaluation
- Add replay/backtesting with timestamped data and no look-ahead.
- Report net realized PnL, win rate, profit factor, drawdown, fees, trade count, and hold time.
- Use chronological train/validation splits and walk-forward testing; avoid optimizing to one dataset.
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
- Current phase:
- Files changed:
- Tests run and exact results:
- Manual checks still needed:
- Known bugs/risks:
- Next 3 actions:
- Last commit:
