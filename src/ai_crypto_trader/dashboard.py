"""Read-only localhost dashboard for the paper-trading agent."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html import escape
import json
import logging
from pathlib import Path
import threading

log = logging.getLogger(__name__)

def _read(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}

def render_dashboard(data_dir):
    directory = Path(data_dir)
    runtime = _read(directory / "runtime_status.json")
    state = _read(directory / "paper_state.json")
    cash = float(state.get("cash", 0) or 0)
    positions = state.get("positions", {})
    trades = state.get("trades", [])
    realized = sum(float(t.get("realized_pnl", 0) or 0) for t in trades if isinstance(t, dict) and t.get("side") == "sell")
    rows, market_value, unrealized = [], 0.0, 0.0
    if isinstance(positions, dict):
        for address, p in positions.items():
            if not isinstance(p, dict):
                continue
            qty = float(p.get("quantity", 0) or 0)
            entry = float(p.get("entry_price", 0) or 0)
            price = float(p.get("last_price", entry) or entry)
            value = qty * price
            pnl = value - float(p.get("cost_basis", 0) or 0)
            market_value += value
            unrealized += pnl
            rows.append("<tr><td>{}</td><td>{}</td><td>USD {:,.8f}</td><td>USD {:,.2f}</td><td>USD {:,.2f}</td></tr>".format(
                escape(str(p.get("symbol", address))), escape(str(address)), entry, value, pnl))
    trade_rows = []
    for trade in reversed(trades[-10:] if isinstance(trades, list) else []):
        if not isinstance(trade, dict):
            continue
        side = escape(str(trade.get("side", "unknown")).upper())
        symbol = escape(str(trade.get("symbol", "unknown")))
        stamp = escape(str(trade.get("timestamp", "unknown")))
        reason = escape(str(trade.get("reason", "—")))
        pnl = float(trade.get("realized_pnl", 0) or 0)
        fee = float(trade.get("fee_usd", 0) or 0)
        trade_rows.append("<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>USD {:,.2f}</td><td>USD {:,.2f}</td></tr>".format(
            stamp, side, symbol, reason, pnl, fee))
    error = runtime.get("error")
    error_html = ('<p class="error"><b>Latest error:</b> {}</p>'.format(escape(str(error))) if error else '<p class="good">No error reported by the latest cycle.</p>')
    status = escape(str(runtime.get("process_status", "Not started")))
    updated = escape(str(runtime.get("updated_at", "No status yet")))
    scan = escape(str(runtime.get("scan_status", "Not run yet")))
    freshness = escape(str(runtime.get("data_freshness", "Unknown")))
    metrics = {k: escape(str(runtime.get(k, "—"))) for k in ("markets", "entries", "exits")}
    diagnostics = escape(json.dumps(runtime.get("diagnostics", {}), sort_keys=True))
    equity = cash + market_value
    body = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="5">
<title>AI Crypto Trader — Paper Dashboard</title><style>
:root{color-scheme:dark}body{font:16px system-ui,sans-serif;background:#0b1020;color:#e8eefc;margin:0;padding:24px}
main{max-width:1100px;margin:auto}h1{margin-bottom:4px}.muted{color:#9eaccb}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}
.card{background:#151e33;border:1px solid #2b3855;border-radius:12px;padding:16px}.value{font-size:1.5rem;font-weight:700;margin-top:6px}
.good{color:#83e0b1}.error{color:#ff9b9b;background:#351c2a;padding:12px;border-radius:8px}
table{width:100%;border-collapse:collapse;background:#151e33}th,td{text-align:left;padding:12px;border-bottom:1px solid #2b3855;overflow-wrap:anywhere}
th{color:#9eaccb}.pill{display:inline-block;border:1px solid #3d527a;border-radius:99px;padding:4px 9px;color:#a9c8ff}
section{margin-top:24px}footer{margin-top:28px;color:#9eaccb;font-size:.9rem}
</style></head><body><main><h1>AI Crypto Trader</h1>
<p class="muted">Local monitoring · read-only · simulated portfolio · refreshes every 5 seconds</p>
<p><span class="pill">PAPER MODE — NO LIVE TRADES</span></p>
<div class="grid">
<div class="card">Process status<div class="value">STATUS</div></div>
<div class="card">Virtual cash<div class="value">CASHVAL</div></div>
<div class="card">Estimated equity<div class="value">EQUITYVAL</div></div>
<div class="card">Realized P&amp;L<div class="value">REALIZEDVAL</div></div>
<div class="card">Unrealized P&amp;L estimate<div class="value">UNREALIZEDVAL</div></div>
<div class="card">Open positions<div class="value">COUNT</div></div></div>
<section><h2>Runtime health</h2><div class="card"><p><b>Last status update:</b> UPDATED</p>
<p><b>Latest scan:</b> SCAN</p><p><b>Markets received:</b> MARKETS · <b>Entries:</b> ENTRIES · <b>Exits:</b> EXITS</p>
<p><b>Data freshness:</b> FRESHNESS</p><p><b>Validation diagnostics:</b> DIAGNOSTICS</p>ERROR</div></section>
<section><h2>Open paper positions</h2><table><thead><tr><th>Symbol</th><th>Token address</th><th>Entry price</th><th>Market value estimate</th><th>Unrealized P&amp;L estimate</th></tr></thead>
<tbody>ROWS</tbody></table></section>
<section><h2>Recent paper activity</h2><table><thead><tr><th>Timestamp</th><th>Side</th><th>Symbol</th><th>Reason</th><th>Realized P&amp;L</th><th>Fee estimate</th></tr></thead><tbody>RECENT_ACTIVITY</tbody></table></section>
<footer>Quotes are provider snapshots, not guaranteed real-time data. This dashboard cannot place orders, change risk limits, or enable live trading. Stop the agent in its terminal with Ctrl+C.</footer>
</main></body></html>"""
    replacements = {
        "STATUS": status, "CASHVAL": "USD " + format(cash, ",.2f"),
        "EQUITYVAL": "USD " + format(equity, ",.2f"), "REALIZEDVAL": "USD " + format(realized, ",.2f"),
        "UNREALIZEDVAL": "USD " + format(unrealized, ",.2f"), "COUNT": str(len(rows)),
        "UPDATED": updated, "SCAN": scan, "MARKETS": metrics["markets"],
        "ENTRIES": metrics["entries"], "EXITS": metrics["exits"], "FRESHNESS": freshness,
        "DIAGNOSTICS": diagnostics, "ERROR": error_html, "ROWS": "".join(rows) or '<tr><td colspan="5" class="muted">No open positions.</td></tr>',
        "RECENT_ACTIVITY": "".join(trade_rows) or '<tr><td colspan="6" class="muted">No paper trades recorded.</td></tr>',
    }
    for key, value in replacements.items():
        body = body.replace(key, value)
    return body

def start_dashboard(data_dir, host="127.0.0.1", port=8765):
    """Start a read-only localhost HTTP dashboard in a daemon thread."""
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Dashboard binds to localhost only for safety")
    directory = Path(data_dir)
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in ("/", "/index.html"):
                self.send_error(404)
                return
            body = render_dashboard(directory).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, fmt, *args):
            log.info("Dashboard: " + fmt, *args)
    server = ThreadingHTTPServer((host, port), Handler)
    threading.Thread(target=server.serve_forever, name="paper-dashboard", daemon=True).start()
    return server
