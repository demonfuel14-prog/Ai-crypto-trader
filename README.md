# Ai-crypto-trader

An independent, Windows-friendly Solana market research and autonomous **paper-trading** agent. This repository is separate from `ai-meme-coin-sniper`.

## Safety

**Paper trading only.** There is no wallet integration, private-key handling, signing, or real-money execution. Never place secrets or seed phrases in this repository. Market data can be stale or incomplete; profitability is not guaranteed.

## Windows quick start

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe main.py --once
.\.venv\Scripts\python.exe main.py --show-status
```

Run continuously with `.\.venv\Scripts\python.exe main.py`, or double-click `run_windows.bat`. Stop with Ctrl+C. The default scan interval is 10 seconds (configurable with `TRADER_POLL_SECONDS`, minimum 5 seconds). Market-data caching is 5 seconds by default to avoid immediately reusing stale cached results. The process runs only while your PC and terminal process are on.

## Local dashboard

```powershell
.\.venv\Scripts\python.exe main.py --dashboard
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). The read-only dashboard updates data every five seconds without full-page reloads and shows total P&L history, cash/equity, realized/unrealized P&L, fees, win rate, profit factor, drawdown, open positions with stop-loss/take-profit levels, configured risk limits, last scan status, errors, data-freshness caveats, and market validation diagnostics. It cannot place trades or bypass risk controls. It binds only to localhost.

## Historical replay and evaluation

```powershell
.\.venv\Scripts\python.exe main.py --backtest examples/sample_snapshots.jsonl
.\.venv\Scripts\python.exe main.py --walk-forward examples/sample_snapshots.jsonl
.\.venv\Scripts\python.exe main.py --robustness examples/sample_snapshots.jsonl
```

Replay requires timestamped JSONL snapshots in strict chronological order. Once the bot has collected enough real scans, run `.\.venv\Scripts\python.exe main.py --backtest data/market_snapshots.jsonl` to evaluate its observed market history; the file is created after the first successful scan. Walk-forward runs successive later windows with fresh simulated balances; robustness compares nearby score/liquidity thresholds. These tools use supplied data only, do not alter the live paper ledger, and do not prove profitability. The bundled example is a smoke-test fixture, not a meaningful performance sample.

## Adaptive learning brain\n\nThe paper engine now writes `data/adaptive_brain.json`, linking entry-time market features and the strategy score to each completed paper trade. It tracks after-cost realized PnL, wins/losses, returns, exit reasons, and descriptive outcomes for selected market patterns. The dashboard shows the brain status and its active entry-score threshold.\n\nThe brain starts learning immediately, but it does **not** retune on a handful of trades: it waits for at least 40 completed paper trades, then compares a small set of score thresholds using a chronological 70%/30% split and a minimum holdout sample. It only changes the active score threshold if an alternative improves average holdout return after costs without materially degrading win rate; otherwise it keeps the current threshold. Changes and recent evidence are persisted. Other risk limits, security gates, liquidity/age gates, position sizing, and exit protections are not automatically relaxed. This is cautious online strategy adaptation, not a trained neural network, and historical trade selection can bias comparisons. The brain cannot guarantee improvement or profit; leave it in paper mode while collecting enough observations. Existing open positions from before the brain was installed may not have entry feature memory.\n\n## Architecture\n
- `market_data.py`: DexScreener discovery, Solana pair validation, pacing, retry/backoff, cache, rejection diagnostics, and available 5m/1h/6h/24h price/volume/transaction signals plus liquidity, market cap and FDV metadata.
- `security.py`: cached RugCheck summary checks for normalized risk score, risk flags and reported LP-lock percentage; new entries fail closed when the report is unavailable, and no more than five new candidate reports are requested per scan.
- `strategy.py` and `risk.py`: explainable multi-timeframe heuristic scoring, minimum pair-age checks, extreme 5m spike avoidance, and centralized entry/exit guardrails.
- `paper_trader.py`: persistent virtual portfolio, estimated fees/slippage, atomic writes, ledger validation and accounting invariants.
- `engine.py`: autonomous scan/analyze/manage/record loop, persistent timestamped market snapshots (`data/market_snapshots.jsonl`), equity history, and runtime diagnostics. Snapshot retention is bounded at 100 MiB (keeps the newest 5,000 scans when trimming).
- `backtest.py` and `evaluation.py`: chronological replay, walk-forward validation, parameter sensitivity.
- `dashboard.py`: local read-only monitoring UI with closed-trade count, win rate, profit factor, estimated fees, recorded-equity drawdown, and missing-position-quote warnings.
- `envfile.py` and `.env.example`: safe local configuration.
- `tests/`: offline tests that do not require the live API.

See [ROADMAP.md](ROADMAP.md), [CHANGELOG.md](CHANGELOG.md), and [docs/OPERATIONS.md](docs/OPERATIONS.md). GitHub Actions tests Python 3.11 and 3.12; local Windows endpoint behavior still needs a smoke test.

## Research principles applied

The project adopts practices used in systematic trading research: explicit fees and slippage, paper-only forward testing, chronological walk-forward validation, parameter robustness checks, transparent drawdown/profit-factor reporting, explainable decisions, and bounded historical snapshots. No public bot technique can make a strategy 100% profitable. We do not copy unverifiable profit claims or repeatedly optimize on the same data used to judge a strategy; candidate improvements require out-of-sample validation.

## Important limitations

The API does not expose quote timestamps through this adapter, so upstream freshness cannot be proven. The default entry gates are deliberately stricter (at least 60 minutes of verifiable pair age, $20k liquidity, $15k 24h volume, and score 65). Held token mints are included in each market request so position monitoring is not limited to current discovery results; if a held token has no usable quote, the dashboard warns and the last mark remains stale rather than fabricating a price. The agent currently uses deterministic heuristics, not a trained AI model. RugCheck provides an additional risk summary, but the report can be stale or incomplete and is not a guarantee; holder concentration, mint/freeze authority, LP lock status and other risks are only screened when the upstream report exposes them. This is not a complete on-chain audit. Strategy scores are heuristics. Simulated fills cannot reproduce on-chain execution, MEV, failed transactions, or all pool-level slippage. Live trading is out of scope unless explicitly requested and separately reviewed.
