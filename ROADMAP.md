# Canonical Roadmap & AI Handoff

Last updated: 2026-10-28
Project: demonfuel14-prog/Ai-crypto-trader
Status: Phase 1 foundation implementation; paper-only.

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
- [x] Separate repository confirmed: demonfuel14-prog/Ai-crypto-trader (private).
- [x] Initial README and roadmap established.
- [ ] Complete modular source files, tests, CI, and Windows launcher.
- [ ] Run tests in GitHub Actions / local Windows and record truthful results.
- [ ] Run the user's first one-cycle paper smoke test and inspect logs.
- [ ] Verify live market-data endpoint behavior and rate limits.
- [ ] Add robust exit monitoring, fee/slippage modeling, and reporting.
- [ ] Validate on historical/replay data before extended paper operation.
- [ ] Add optional dashboard only after core engine is stable.
- [ ] Consider real execution only after explicit approval, threat modeling, and independent security review.

## Phases and acceptance criteria

### Phase 0 — Repository safety and scope
- Confirm repository identity and permissions.
- Keep all work inside this repository.
- Document no-wallet/no-live-trading boundary.
- Acceptance: original repository untouched; new repo contains canonical roadmap.

### Phase 1 — Reliable foundation
- Config with safe defaults and environment overrides.
- Market data client with timeouts, HTTP error handling, schema validation, Solana-chain filtering, deduplication.
- Explainable strategy score and explicit reasons.
- Risk manager with position cap, max open positions, stop loss, take profit, cooldown, daily loss guard.
- Persistent paper ledger with atomic JSON writes and restart recovery.
- Engine loop, structured logs, one-shot mode, clean shutdown.
- Unit tests requiring no internet.
- Acceptance: tests pass; one-shot works offline with mocked data; live API errors do not crash the loop.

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
- Windows launcher, .env.example, rotating logs, health/status output, graceful Ctrl+C.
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
- DexScreener public endpoints are not guaranteed to be stable or unlimited.
- Heuristic scoring does not establish expected profitability.
- Paper fills cannot fully model on-chain fees, latency, MEV, failed transactions, or pool changes.
- A local PC process stops when the PC sleeps, shuts down, or loses connectivity.
- The user still needs to run the initial setup and smoke test on Windows.

## Protocol for every new AI/conversation
1. Read this file, README.md, docs/DECISIONS.md, CHANGELOG.md, and current Git status/branch.
2. Inspect the latest code and CI results before assuming anything works.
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
