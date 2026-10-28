# Windows Operations Guide

## First setup

1. Install Python 3.11+ from python.org and enable the Python launcher.
2. Clone the private repository into a folder such as `C:\Users\YOUR_USER\Projects\Ai-crypto-trader`.
3. Open PowerShell in that folder.
4. Create the environment: `py -3 -m venv .venv`
5. Install dependencies: `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`
6. Run offline tests: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`
7. Run one simulated live-data cycle: `.\.venv\Scripts\python.exe main.py --once`
8. Inspect portfolio state: `.\.venv\Scripts\python.exe main.py --show-status`

You may double-click `run_windows.bat` for continuous paper-only operation. Use Ctrl+C in its terminal to stop it. The agent stops when the PC sleeps, shuts down, or loses network access.

## Local dashboard (Phase 6)

Start the continuous agent with a read-only dashboard:

```powershell
.\.venv\Scripts\python.exe main.py --dashboard
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765) in your browser. Choose a different local port with `--dashboard-port 8766`. The dashboard binds only to localhost, refreshes every five seconds, and cannot submit trades or change risk settings. Keep the terminal open; Ctrl+C stops the agent and dashboard. Dashboard metrics are estimates from the paper ledger and latest scan.

## Historical replay and evaluation

All evaluation modes below use local historical JSONL snapshots and do not call the live API or modify the persistent paper portfolio.

```powershell
.\.venv\Scripts\python.exe main.py --backtest examples/sample_snapshots.jsonl
.\.venv\Scripts\python.exe main.py --walk-forward examples/sample_snapshots.jsonl
.\.venv\Scripts\python.exe main.py --robustness examples/sample_snapshots.jsonl
```

Each input line must contain a timezone-aware ISO-8601 `timestamp` and a `markets` list. Timestamps must be strictly increasing. Walk-forward validation uses later chronological windows and starts each fold with a fresh virtual balance; the baseline heuristic is not trained on the warm-up window. Robustness runs nearby score and liquidity thresholds without promoting a winner. The bundled sample is intentionally tiny and is only an integration example, not evidence of a profitable strategy. Use a broad, representative, independently collected dataset before interpreting metrics.

## Configuration

Copy `.env.example` to `.env` to customize settings. The app loads simple `TRADER_*=value` lines automatically; existing PowerShell environment variables take precedence. The loader is not a shell parser and rejects non-`TRADER_` keys. The `.env` file is ignored by Git. Example:

```powershell
Copy-Item .env.example .env
notepad .env
```

`TRADER_MIN_PAIR_AGE_MINUTES` defaults to `15`. Pairs younger than the threshold or with unverifiable creation age are excluded. `TRADER_MAX_DISCOVERY_TOKENS` defaults to `180` and caps the rotating discovery set. `TRADER_MIN_LIQUIDITY_USD`, `TRADER_MIN_VOLUME_24H_USD`, and `TRADER_MIN_SCORE` default to `$10,000`, `$5,000`, and `55`. `TRADER_REENTRY_COOLDOWN_MINUTES` defaults to `30` and blocks immediate repurchases after a sell. Future-dated pair timestamps are always rejected. All settings are documented in `.env.example`.

## Execution-cost assumptions

The simulator estimates a 0.5% entry swap fee, 0.5% exit swap fee, 1% slippage on each side, and a configurable $0.01 network fee per transaction (`TRADER_NETWORK_FEE_USD`). These are assumptions rather than live quotes. Net open-position P&L subtracts estimated exit slippage, exit swap fees, and one network fee per open position. The replay uses the same assumptions. Exact priority fees, failed swaps, MEV, quote latency, and pool-level price impact are not fully simulated.

## Fresh $100 overnight paper run

The defaults are a $100 starting balance, $10 per position, no fixed open-position count cap, and a $5 daily realized-loss lockout on new entries. `TRADER_MAX_OPEN_POSITIONS=0` (default) means no fixed count cap; available virtual cash and position size determine capacity. A positive value sets a manual cap. Actual entries remain limited by available virtual cash and estimated costs. Existing `.env` values and PowerShell environment variables override defaults; verify the effective values printed by the fresh-run command.

1. Stop any running bot with Ctrl+C.
2. Run `.\.venv\Scripts\python.exe main.py --fresh-paper-run`. This archives the prior paper ledger, brain, runtime status, and market snapshots to `data/archives/`, initializes a clean paper ledger, and exits.
3. Confirm the output shows `starting_balance_usd: 100.0`. If it does not, set `TRADER_STARTING_BALANCE=100`, `TRADER_POSITION_SIZE_USD=10`, and `TRADER_DAILY_LOSS_LIMIT_USD=5` in `.env`, and check for overriding PowerShell variables.
4. Start `.\.venv\Scripts\python.exe main.py --dashboard` and open the local dashboard.
5. Keep the PC awake, connected to the internet, and the terminal open. Check the dashboard for successful scans, fresh local scan times, unquoted positions, security skips, and the adaptive brain's learning status.

The brain learns only from closed paper trades with matching entry-time feature memory. It requires 40 such closes before considering a score-threshold adjustment. An overnight run may not generate enough completed trades to tune; that is expected, not a malfunction. Never delete state files manually; the reset command archives them first.

## Persistent files and data freshness

- `data/paper_state.json` — virtual cash, open positions, and trade ledger. Back it up before manual repair; never delete it to troubleshoot without consent.
- `data/runtime_status.json` — last scan status, counts, data-freshness caveat, and market validation diagnostics.
- Console logs — entries, exits, and upstream failures.
- Market-data defaults: two retries for transient errors, exponential backoff starting at 0.5 seconds, at least 0.25 seconds between network requests, and a 5-second process-local cache.

The dashboard shows when this app observed its latest scan and explicitly states that the provider does not supply a quote timestamp through this adapter. Local observation time is **not** proof that upstream data is fresh. If a scan fails, the engine preserves the portfolio and reports the error rather than treating it as a zero-priced market.

## Safety

This version has no wallet integration and does not submit blockchain transactions. Never share a seed phrase/private key. Local state files are ignored by Git. The dashboard is read-only and binds to loopback. Paper fills cannot reproduce all on-chain fees, latency, MEV, failed transactions, or pool changes.
