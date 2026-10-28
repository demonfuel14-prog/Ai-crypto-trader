# Windows Operations Guide

## First setup
1. Install Python 3.11+ from python.org and enable the Python launcher.
2. Clone the private repository from GitHub to a folder such as C:\Users\YOUR_USER\Projects\Ai-crypto-trader.
3. Open PowerShell in that folder.
4. Run: py -3 -m venv .venv
5. Run: ..\.venv\Scripts\python.exe -m pip install -r requirements.txt
6. Run: ..\.venv\Scripts\python.exe -m unittest discover -s tests -v
7. Run one simulated cycle: ..\.venv\Scripts\python.exe main.py --once
8. Check saved state: ..\.venv\Scripts\python.exe main.py --show-status

You may also double-click run_windows.bat for continuous paper-only operation. It installs the small runtime dependency if needed. Use Ctrl+C to stop it.

## Historical replay

Run the bundled, offline example dataset with:

```powershell
.\.venv\Scripts\python.exe main.py --backtest examples/sample_snapshots.jsonl
```

Replay input is newline-delimited JSON. Every row must have a timezone-aware ISO-8601 `timestamp` and a `markets` array. Rows must be strictly increasing in time; malformed records and duplicate token addresses fail with an error. Backtest mode does not initialize or modify `data/paper_state.json`.

## Configuration
Copy .env.example to .env only if using a local environment loader in a future version; the current runner reads environment variables directly and does not automatically load .env. In PowerShell, set a variable for the current terminal with $env:TRADER_POLL_SECONDS = "60". Environment values are documented in .env.example. `TRADER_MIN_PAIR_AGE_MINUTES` defaults to `0` (no minimum-age filter); setting it above zero excludes pairs that are younger than the threshold or whose creation age cannot be verified. Future-dated pair timestamps are always rejected.

## Files
- data/paper_state.json — persistent virtual cash, positions, and trade ledger.
- Console logs — cycle activity and upstream errors. Market-data requests use bounded retries, short in-memory caching, and request pacing.
- Market-data defaults: 2 retries for transient errors, exponential backoff starting at 0.5 seconds, at least 0.25 seconds between requests, and a 15-second in-memory cache. These are configurable through the `TRADER_HTTP_*` and `TRADER_MARKET_CACHE_TTL_SECONDS` variables.
- ROADMAP.md — authoritative next steps and status for future AI conversations.

## Safety
This version has no wallet integration and does not submit blockchain transactions. Never share a seed phrase/private key. Local state files are ignored by Git. Do not delete data/paper_state.json to troubleshoot without first backing it up.
