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
from ai_crypto_trader.engine import TradingEngine
from ai_crypto_trader.paper_trader import PaperTrader


def main() -> int:
    parser = argparse.ArgumentParser(description="Solana paper-trading research agent (no live trading).")
    parser.add_argument("--once", action="store_true", help="run exactly one market scan and exit")
    parser.add_argument("--show-status", action="store_true", help="print portfolio status and exit")
    parser.add_argument("--backtest", metavar="JSONL_PATH", help="replay timestamped market snapshots without network access")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        settings = Settings.from_env()
        if args.backtest:
            report = run_backtest(args.backtest, settings)
            print(json.dumps(report, indent=2, allow_nan=False))
            return 0
        trader = PaperTrader(settings.data_dir, settings.starting_balance,
                             settings.entry_fee_pct, settings.exit_fee_pct, settings.slippage_pct)
        if args.show_status:
            print(trader.summary())
            return 0
        engine = TradingEngine(settings, trader)
        if args.once:
            print(engine.cycle())
            return 0
        logging.info("Starting paper-only scan loop every %s seconds. Press Ctrl+C to stop.", settings.poll_seconds)
        while True:
            result = engine.cycle()
            logging.info("Cycle result: %s", result)
            time.sleep(settings.poll_seconds)
    except KeyboardInterrupt:
        logging.info("Shutdown requested; paper state has been persisted.")
        return 0
    except (ValueError, OSError) as exc:
        logging.error("Startup failed: %s", exc)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
