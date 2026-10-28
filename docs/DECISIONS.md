# Architecture Decisions

## 2026-10-28 — Separate codebase
The user explicitly wants Ai-crypto-trader to be a clean independent project. The existing ai-meme-coin-sniper must remain untouched.

## 2026-10-28 — Windows-first, no always-on requirement
The agent can run while the user's Windows PC is on. Do not block core development on cloud hosting.

## 2026-10-28 — Paper trading first
No wallet connection, private keys, signing, swaps, or live-money execution in the initial system. The simulation must be auditable and persistent.

## 2026-10-28 — No mandatory paid AI API
Baseline analysis uses deterministic, explainable scoring. Optional model integrations, if ever considered, must be swappable, rate-limited, and unable to bypass risk controls.

## 2026-10-28 — Public market-data adapter
Start with DexScreener public token profiles and pair endpoints. Validate all external data as untrusted. Handle rate limits, timeouts, missing fields, and schema changes.

## 2026-10-28 — Simple persistence
Use atomic JSON writes and a local data directory for initial paper state. Keep runtime data out of version control. Consider SQLite only if concurrency/reporting needs justify it.

## 2026-10-28 — Explicit risk gates
All entries and exits pass through risk-management rules. Default safe mode, max position size, max concurrent positions, daily loss threshold, stop-loss, take-profit, and cooldown are configurable. Risk checks must not be optional side effects of strategy scoring.
