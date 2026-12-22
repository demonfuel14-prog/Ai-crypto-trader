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

## Adaptive learning brain

The paper engine writes `data/adaptive_brain.json`, linking entry-time market features and strategy score to each completed paper trade. It tracks after-cost realized PnL, wins/losses, returns, exit reasons, and descriptive outcomes for selected market patterns. The dashboard shows brain status and the active entry-score threshold.

The brain records observations immediately but waits for at least 40 **feature-matched** closed trades before considering a threshold change. It compares a small set of score thresholds using a chronological 70%/30% split and minimum train/holdout sample sizes. It only changes the active score threshold if an alternative improves average holdout return after costs without materially degrading win rate; otherwise it keeps the current threshold. Legacy closes with no saved entry memory count in portfolio statistics but are excluded from threshold tuning. Risk limits, security gates, liquidity/age gates, position sizing, and exit protections are never loosened automatically. This is cautious heuristic adaptation, not a trained neural network, and historical trade selection can bias comparisons. It cannot guarantee improvement or profit.

## Fresh $100 paper session

The default starting balance is **$100**, with a **$10 position size**, no fixed open-position count cap, and a **$5 daily realized-loss entry lockout**. Entry/exit swap-fee estimates default to 0.5% each, slippage to 1% per side, and the fixed network/priority-fee estimate to $0.01 per transaction (`TRADER_NETWORK_FEE_USD`). These are configurable assumptions, not a live quote of actual Solana costs. Set `TRADER_MAX_OPEN_POSITIONS=0` (default) to let available virtual cash and position size determine capacity; a positive value sets a manual cap. Actual entries remain limited by available virtual cash and estimated costs. Existing `.env` values and PowerShell environment variables override these defaults. Check `.env` before starting if you have run an older version.

To preserve the previous run while starting clean, stop any running bot with Ctrl+C, then run this once:
```powershell
.\.venv\Scripts\python.exe main.py --fresh-paper-run
```
It archives the previous paper ledger, adaptive brain, runtime status, and market snapshots under `data/archives/`, then initializes a new paper ledger and exits. Check the printed `starting_balance_usd` is `100.0`; if not, change `TRADER_STARTING_BALANCE=100` in `.env` (and make sure no PowerShell variable overrides it) before running the command again. Then start the overnight paper session with:
```powershell
.\.venv\Scripts\python.exe main.py --dashboard
```
Keep the PC awake, online, and the terminal open. The bot cannot run while the PC sleeps or is off.

## Architecture\n
- `market_data.py`: DexScreener discovery, Solana pair validation, pacing, retry/backoff, cache, rejection diagnostics, and available 5m/1h/6h/24h price/volume/transaction signals plus liquidity, market cap and FDV metadata.
- `security.py`: cached RugCheck summary checks for normalized risk score, risk flags and reported LP-lock percentage; new entries fail closed when the report is unavailable, and no more than five new candidate reports are requested per scan.
- `strategy.py` and `risk.py`: explainable multi-timeframe heuristic scoring, minimum pair-age checks, extreme 5m spike avoidance, and centralized entry/exit guardrails.
- `paper_trader.py`: persistent virtual portfolio, swap-fee/slippage/network-cost estimates, net liquidation valuation, atomic writes, ledger validation and accounting invariants.
- `engine.py`: autonomous scan/analyze/manage/record loop, persistent timestamped market snapshots (`data/market_snapshots.jsonl`), equity history, and runtime diagnostics. Snapshot retention is bounded at 100 MiB (keeps the newest 5,000 scans when trimming).
- `backtest.py` and `evaluation.py`: chronological replay, walk-forward validation, parameter sensitivity.
- `dashboard.py`: local read-only monitoring UI with closed-trade count, win rate, profit factor, estimated fees, recorded-equity drawdown, and missing-position-quote warnings.
- `envfile.py` and `.env.example`: safe local configuration.
- `tests/`: offline tests that do not require the live API.

See [ROADMAP.md](ROADMAP.md), [CHANGELOG.md](CHANGELOG.md), and [docs/OPERATIONS.md](docs/OPERATIONS.md). GitHub Actions tests Python 3.11 and 3.12; local Windows endpoint behavior still needs a smoke test.

## Research principles applied

The project adopts practices used in systematic trading research: explicit fees and slippage, paper-only forward testing, chronological walk-forward validation, parameter robustness checks, transparent drawdown/profit-factor reporting, explainable decisions, and bounded historical snapshots. No public bot technique can make a strategy 100% profitable. We do not copy unverifiable profit claims or repeatedly optimize on the same data used to judge a strategy; candidate improvements require out-of-sample validation.

## Important limitations

The API does not expose quote timestamps through this adapter, so upstream freshness cannot be proven. The default entry gates are now broader but still bounded (at least 15 minutes of verifiable pair age, $10k liquidity, $5k 24h volume, and score 55). Discovery merges latest profiles, latest/top boosts, community takeovers, and rotating DexScreener search queries, then fetches markets in batches of up to 30 mints. The scanner panel shows up to 50 ranked candidates and explains which pass the strategy gate. Re-entry is blocked for 30 minutes after an exit to reduce rapid stop-loss churn. Held token mints are included in each market request so position monitoring is not limited to current discovery results; if a held token has no usable quote, the dashboard warns and the last mark remains stale rather than fabricating a price. The agent currently uses deterministic heuristics, not a trained AI model. RugCheck provides an additional risk summary, but the report can be stale or incomplete and is not a guarantee; holder concentration, mint/freeze authority, LP lock status and other risks are only screened when the upstream report exposes them. This is not a complete on-chain audit. Strategy scores are heuristics. Simulated fills cannot reproduce on-chain execution, MEV, failed transactions, or all pool-level slippage. Live trading is out of scope unless explicitly requested and separately reviewed.


## Pump.fun six-hour research radar

A separate **read-only** scanner tracks Pump.fun coins that are approaching or have crossed $100K market cap. It combines PumpData's live 6-hour net-flow feed with the live screener, then records every observation for later outcome analysis. It does not connect a wallet, sign transactions, or place trades.

Run one scan:
```powershell
py -3 pumpfun_radar.py --once
```

Run a six-hour monitoring session (keep the terminal and PC awake):
```powershell
py -3 pumpfun_radar.py --hours 6
```

The default poll interval is 60 seconds. Results are saved locally to `data/pumpfun_radar/`:
- `scan_history.csv`: one row per coin per observation, suitable for sorting and spreadsheet analysis.
- `snapshots.jsonl`: timestamped raw feed snapshots and ranked explanations.
- `coin_summary.json`: first-seen time, highest observed market cap, whether $100K was crossed during the session, and best research score.
- `coin_checks/`: deeper PumpData coin-check responses for a small number of top watch candidates.

The scanner uses public endpoints by default and limits deeper checks to six per hour. An optional PumpData key can be set as `PUMPDATA_API_KEY` in the environment to increase access. The research score is an explainable sorting heuristic, **not** a probability forecast or a buy signal. A brief $100K print is recorded separately from sustained liquidity or follow-through. Most launches fail; paper-only observation and later validation are required.
