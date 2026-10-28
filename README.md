# Ai-crypto-trader

An independent, Windows-friendly Solana market research and paper-trading agent. This repository is separate from `ai-meme-coin-sniper`.

## Safety status

**Paper trading only.** No wallet integration, private keys, signing, or real-money execution is implemented. Market data is untrusted and may be stale or incomplete. Profitability is not guaranteed.

## Quick start (Windows)

1. Install Python 3.11 or newer.
2. Clone this repository and open its folder in PowerShell.
3. Run `py -m venv .venv`
4. Run `Set-ExecutionPolicy -Scope Process Bypass` only if your local policy prevents activation, then `\.venv\Scripts\Activate.ps1`.
5. Run `py -m pip install -r requirements.txt`
6. Run `py -m unittest discover -s tests -v`
7. Run `py main.py --once` for one paper-only cycle, or `py main.py` for continuous scanning.

The default data directory is `data/`. It is created automatically. `Ctrl+C` stops the loop cleanly. Never put secrets in source control.

## Current architecture

- `src/ai_crypto_trader/market_data.py`: DexScreener discovery and Solana pair validation.
- `src/ai_crypto_trader/strategy.py`: deterministic, explainable scoring rules.
- `src/ai_crypto_trader/risk.py`: entry/exit sizing and guardrails.
- `src/ai_crypto_trader/paper_trader.py`: persistent simulated portfolio and trade ledger.
- `src/ai_crypto_trader/engine.py`: scan/analyze/manage/record cycle.
- `src/ai_crypto_trader/config.py`: environment-backed configuration.
- `tests/`: offline unit tests; no live API required to run tests.

## Roadmap and handoff

The canonical cross-conversation roadmap is [`ROADMAP.md`](ROADMAP.md). Every AI continuing this project should read `README.md`, `ROADMAP.md`, and `docs/DECISIONS.md` first, then inspect the current repository and test results before editing. Update `ROADMAP.md` and `CHANGELOG.md` with every meaningful change, test result, known issue, and next action.

## Important operating notes

- The public market-data API can rate-limit, fail, or return malformed data. The client uses timeouts and validates responses.
- Token scores are heuristics, not an AI guarantee or financial advice.
- Paper fills are estimates and cannot fully reproduce on-chain execution, MEV, failed transactions, or live slippage.
- Live execution is explicitly out of scope until separate security review, a secure signing design, and user approval.
