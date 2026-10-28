# Ai-crypto-trader

An independent, Windows-friendly Solana market research and paper-trading agent. This repository is separate from `ai-meme-coin-sniper`.

## Safety status

**Paper trading only.** No wallet integration, private keys, signing, or real-money execution is implemented. Market data is untrusted and may be stale or incomplete. Profitability is not guaranteed.

## Quick start (Windows)

1. Install Python 3.11 or newer.
2. Clone this repository and open its folder in PowerShell.
3. Run `py -3 -m venv .venv`
4. Install dependencies with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`
5. Run offline tests with `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`
6. Run `.\.venv\Scripts\python.exe main.py --once` for one paper-only cycle, or `.\.venv\Scripts\python.exe main.py` for continuous scanning.

The default data directory is `data/`. It is created automatically. `Ctrl+C` stops the loop cleanly. Never put secrets in source control.

## Historical replay/backtesting

A deterministic JSONL replay mode is available without network access and does not touch the paper portfolio state:

```powershell
.\.venv\Scripts\python.exe main.py --backtest examples/sample_snapshots.jsonl
```

The input is one JSON object per line with a timezone-aware `timestamp` and a `markets` array. Each market needs `address`, `pair_address`, `symbol`, `name`, `price_usd`, `liquidity_usd`, `volume_24h_usd`, `buys_24h`, `sells_24h`, and optional `pair_created_at_ms`. Snapshots must be strictly chronological. The report includes closed trades, net realized PnL, win rate, profit factor, estimated fees, drawdown, and hold time. Replay quality depends on the coverage and accuracy of the supplied snapshots; it is not evidence of future profitability.

## Current architecture

- `src/ai_crypto_trader/market_data.py`: DexScreener discovery, Solana pair validation, request pacing, bounded retry/backoff, and short-lived in-memory caching.
- `src/ai_crypto_trader/strategy.py`: deterministic, explainable scoring rules and optional minimum pair-age filter.
- `src/ai_crypto_trader/risk.py`: entry/exit sizing and guardrails.
- `src/ai_crypto_trader/paper_trader.py`: persistent simulated portfolio, trade ledger, strict state validation, and accounting invariants.
- `src/ai_crypto_trader/engine.py`: scan/analyze/manage/record cycle.
- `src/ai_crypto_trader/backtest.py`: chronological JSONL replay and performance metrics.
- `src/ai_crypto_trader/config.py`: environment-backed configuration.
- `tests/`: offline unit tests; no live API required to run tests.

## Roadmap and handoff

The canonical cross-conversation roadmap is [`ROADMAP.md`](ROADMAP.md). Every AI continuing this project should read `README.md`, `ROADMAP.md`, and `docs/DECISIONS.md` first, then inspect the current repository and test results before editing. Update `ROADMAP.md` and `CHANGELOG.md` with every meaningful change, test result, known issue, and next action.

## Important operating notes

- The public market-data API can rate-limit, fail, or return malformed data. The client uses timeouts, request pacing, bounded retries, a short-lived cache, and response validation. A minimum pair-age filter is available but disabled by default to avoid automatically excluding new pairs.
- Token scores are heuristics, not an AI guarantee or financial advice.
- Paper fills are estimates and cannot fully reproduce on-chain execution, MEV, failed transactions, or live slippage.
- Live execution is explicitly out of scope until separate security review, a secure signing design, and user approval.
