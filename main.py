"""Windows-friendly entry point. Default behavior is paper trading only."""
import argparse
import json
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_crypto_trader.backtest import run_backtest
from ai_crypto_trader.config import Settings
from ai_crypto_trader.dashboard import start_dashboard
from ai_crypto_trader.engine import TradingEngine, write_runtime_status
from ai_crypto_trader.envfile import load_local_env
from ai_crypto_trader.evaluation import run_parameter_robustness, run_walk_forward
from ai_crypto_trader.paper_trader import PaperTrader, archive_existing_run_state


def main() -> int:
    parser = argparse.ArgumentParser(description="Solana paper-trading research agent (no live trading).")
    parser.add_argument("--once", action="store_true", help="run exactly one market scan and exit")
    parser.add_argument("--show-status", action="store_true", help="print portfolio status and exit")
    parser.add_argument("--fresh-paper-run", action="store_true", help="archive the previous paper run and initialize a clean account, then exit")
    parser.add_argument("--backtest", metavar="JSONL_PATH", help="replay timestamped market snapshots without network access")
    parser.add_argument("--walk-forward", metavar="JSONL_PATH", help="run chronological out-of-sample validation folds")
    parser.add_argument("--robustness", metavar="JSONL_PATH", help="compare nearby score/liquidity thresholds")
    parser.add_argument("--dashboard", action="store_true", help="serve a read-only local dashboard at http://127.0.0.1:8765")
    parser.add_argument("--dashboard-port", type=int, default=8765, help="local dashboard port (default: 8765)")
    args = parser.parse_args()
    if args.fresh_paper_run and any((args.once, args.show_status, args.backtest, args.walk_forward, args.robustness, args.dashboard)):
        parser.error("--fresh-paper-run must be run by itself; start the bot normally afterward")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    server = None
    settings = None
    try:
        load_local_env(ROOT / ".env")
        settings = Settings.from_env()
        if args.fresh_paper_run:
            archived = archive_existing_run_state(settings.data_dir)
            trader = PaperTrader(settings.data_dir, settings.starting_balance,
                                 settings.entry_fee_pct, settings.exit_fee_pct, settings.slippage_pct, settings.network_fee_usd)
            print(json.dumps({
                "fresh_paper_run_ready": True,
                "starting_balance_usd": trader.state["starting_balance"],
                "position_size_usd": settings.position_size_usd,
                "max_open_positions": ("balance-limited" if settings.max_open_positions == 0 else settings.max_open_positions),
                "daily_loss_limit_usd": settings.daily_loss_limit_usd,
                "entry_fee_pct": settings.entry_fee_pct,
                "exit_fee_pct": settings.exit_fee_pct,
                "slippage_pct_per_side": settings.slippage_pct,
                "network_fee_usd_per_side": settings.network_fee_usd,
                "archived_previous_run": archived,
                "next_step": "Run main.py --dashboard to begin a clean paper session."
            }, indent=2, allow_nan=False))
            return 0
        if args.backtest:
            report = run_backtest(args.backtest, settings)
            print(json.dumps(report, indent=2, allow_nan=False))
            return 0
        if args.walk_forward:
            report = run_walk_forward(args.walk_forward, settings)
            print(json.dumps(report, indent=2, allow_nan=False))
            return 0
        if args.robustness:
            report = run_parameter_robustness(args.robustness, settings)
            print(json.dumps(report, indent=2, allow_nan=False))
            return 0
        trader = PaperTrader(settings.data_dir, settings.starting_balance,
                             settings.entry_fee_pct, settings.exit_fee_pct, settings.slippage_pct, settings.network_fee_usd)
        if args.show_status:
            print(json.dumps(trader.summary(), indent=2, allow_nan=False))
            return 0
        engine = TradingEngine(settings, trader)
        if args.once and args.dashboard:
            parser.error("--once and --dashboard cannot be used together; dashboard mode is continuous")
        if args.once:
            print(json.dumps(engine.cycle(), indent=2, allow_nan=False))
            return 0
        if args.dashboard:
            server = start_dashboard(settings.data_dir, port=args.dashboard_port)
            logging.info("Read-only dashboard: http://127.0.0.1:%s", server.server_address[1])
        write_runtime_status(settings.data_dir, process_status="running",
                             scan_status="waiting", error=None)
        logging.info("Starting paper-only scan loop every %s seconds. Press Ctrl+C to stop.", settings.poll_seconds)
        while True:
            cycle_started = time.monotonic()
            result = engine.cycle()
            logging.info("Cycle result: %s", result)
            # Keep scan starts roughly poll_seconds apart without overlapping cycles.
            # If an upstream request takes longer than the interval, begin the next
            # cycle immediately instead of adding another full interval of delay.
            remaining = settings.poll_seconds - (time.monotonic() - cycle_started)
            if remaining > 0:
                time.sleep(remaining)
    except KeyboardInterrupt:
        logging.info("Shutdown requested; paper state has been persisted.")
        if settings:
            write_runtime_status(settings.data_dir, process_status="stopped", scan_status="stopped")
        return 0
    except (ValueError, OSError) as exc:
        logging.error("Startup failed: %s", exc)
        if settings:
            try:
                write_runtime_status(settings.data_dir, process_status="error", scan_status="error", error=str(exc))
            except OSError:
                pass
        return 2
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
