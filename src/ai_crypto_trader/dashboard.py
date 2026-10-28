"""Polished, read-only localhost dashboard for the Solana paper-trading agent."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html import escape
import math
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
    stop_loss_pct = float(runtime.get("stop_loss_pct", 10.0) or 10.0)
    take_profit_pct = float(runtime.get("take_profit_pct", 20.0) or 20.0)
    exit_fee_pct = float(runtime.get("exit_fee_pct", 0.5) or 0.0)
    slippage_pct = float(runtime.get("slippage_pct", 1.0) or 0.0)
    network_fee_usd = float(runtime.get("network_fee_usd", 0.01) or 0.0)
    positions = state.get("positions", {})
    trades = state.get("trades", [])
    closed_trades = [t for t in trades if isinstance(t, dict) and t.get("side") == "sell"] if isinstance(trades, list) else []
    closed_pnls = [float(t.get("realized_pnl", 0) or 0) for t in closed_trades]
    realized = sum(closed_pnls)
    wins = [p for p in closed_pnls if p > 0]
    losses = [p for p in closed_pnls if p < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    win_rate = (len(wins) / len(closed_pnls) * 100) if closed_pnls else 0.0
    profit_factor = (gross_profit / gross_loss) if gross_loss else (float("inf") if gross_profit > 0 else 0.0)
    fees_total = sum(float(t.get("fee_usd", 0) or 0) for t in trades if isinstance(t, dict)) if isinstance(trades, list) else 0.0
    history = runtime.get("equity_history", [])
    equity_points = [float(p.get("equity", 0)) for p in history if isinstance(p, dict) and isinstance(p.get("equity"), (int, float))] if isinstance(history, list) else []
    peak = float(state.get("starting_balance", 1000) or 1000)
    max_drawdown = 0.0
    for point in equity_points:
        peak = max(peak, point)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - point) / peak * 100)
    unquoted = runtime.get("unquoted_positions", [])
    unquoted_html = ('<div class="notice error"><span class="dot"></span><div><b>Held position quote missing</b><p>{}</p></div></div>'.format(escape(", ".join(map(str, unquoted)))) if unquoted else "")
    rows, market_value, liquidation_value, unrealized = [], 0.0, 0.0, 0.0
    if isinstance(positions, dict):
        for address, p in positions.items():
            if not isinstance(p, dict):
                continue
            qty = float(p.get("quantity", 0) or 0)
            entry = float(p.get("entry_price", 0) or 0)
            price = float(p.get("last_price", entry) or entry)
            value = qty * price
            exit_gross = value * (1 - slippage_pct / 100)
            net_liquidation = max(0.0, exit_gross - exit_gross * exit_fee_pct / 100 - network_fee_usd)
            pnl = net_liquidation - float(p.get("cost_basis", 0) or 0)
            market_value += value
            liquidation_value += net_liquidation
            unrealized += pnl
            pnl_class = "positive" if pnl >= 0 else "negative"
            rows.append(
                "<tr><td><span class='coin'>{}</span><span class='sub mono'>{}</span></td>"
                "<td class='mono'>${:,.8f}</td><td class='mono'>${:,.8f}</td>"
                "<td class='negative mono'>${:,.8f}<span class='sub'>−{:.1f}%</span></td>"
                "<td class='positive mono'>${:,.8f}<span class='sub'>+{:.1f}%</span></td>"
                "<td>${:,.2f}</td><td class='{}'>{:+,.2f}</td><td class='{}'>{:+.2f}%</td></tr>".format(
                    escape(str(p.get("symbol", address))), escape(str(address)), entry, price,
                    entry * (1 - stop_loss_pct / 100), stop_loss_pct,
                    entry * (1 + take_profit_pct / 100), take_profit_pct,
                    value, pnl_class, pnl,
                    "positive" if entry > 0 and price >= entry else "negative",
                    (pnl / float(p.get("cost_basis", 0) or 0) * 100) if float(p.get("cost_basis", 0) or 0) > 0 else 0.0
                )
            )
    trade_rows = []
    for trade in reversed(trades[-12:] if isinstance(trades, list) else []):
        if not isinstance(trade, dict):
            continue
        side_raw = str(trade.get("side", "unknown")).upper()
        side = escape(side_raw)
        side_class = "buy" if side_raw == "BUY" else "sell"
        symbol = escape(str(trade.get("symbol", "unknown")))
        stamp = escape(str(trade.get("timestamp", "unknown")))
        reason = escape(str(trade.get("reason", "—")))
        pnl = float(trade.get("realized_pnl", 0) or 0)
        fee = float(trade.get("fee_usd", 0) or 0)
        pnl_class = "positive" if pnl >= 0 else "negative"
        trade_rows.append(
            "<tr><td class='sub'>{}</td><td><span class='tag {}'>{}</span></td>"
            "<td class='coin'>{}</td><td class='sub reason'>{}</td>"
            "<td class='{}'>{:+,.2f}</td><td class='sub'>${:,.2f}</td></tr>".format(
                stamp, side_class, side, symbol, reason, pnl_class, pnl, fee
            )
        )
    error = runtime.get("error")
    error_html = (
        '<div class="notice error"><span class="dot"></span><div><b>Latest cycle reported an error</b>'
        '<p>{}</p></div></div>'.format(escape(str(error)))
        if error else
        '<div class="notice ok"><span class="dot"></span><div><b>System healthy</b>'
        '<p>No error reported by the latest cycle.</p></div></div>'
    )
    status_raw = str(runtime.get("process_status", "Not started"))
    status = escape(status_raw)
    status_class = "live" if status_raw.lower() == "running" else "idle"
    updated = escape(str(runtime.get("updated_at", "No status yet")))
    scan = escape(str(runtime.get("scan_status", "Not run yet")))
    freshness = escape(str(runtime.get("data_freshness", "Unknown")))
    metrics = {k: escape(str(runtime.get(k, "—"))) for k in ("markets", "entries", "exits")}
    diagnostics = escape(json.dumps(runtime.get("diagnostics", {}), sort_keys=True))
    scanner_candidates = runtime.get("scanner_candidates", [])
    if not isinstance(scanner_candidates, list):
        scanner_candidates = []
    scanner_rows = []
    for rank, candidate in enumerate(scanner_candidates[:50], start=1):
        if not isinstance(candidate, dict):
            continue
        symbol = escape(str(candidate.get("symbol", "UNKNOWN")))
        address = escape(str(candidate.get("address", "")))
        pair_address = escape(str(candidate.get("pair_address", "")))
        score = float(candidate.get("score", 0) or 0)
        liquidity = float(candidate.get("liquidity_usd", 0) or 0)
        volume = float(candidate.get("volume_24h_usd", 0) or 0)
        change5 = float(candidate.get("price_change_5m_pct", 0) or 0)
        age = candidate.get("age_minutes")
        age_label = "unknown" if age is None else "{:.0f}m".format(float(age))
        eligible = bool(candidate.get("eligible", False))
        reason_items = candidate.get("reasons", [])
        reason_text = escape("; ".join(str(item) for item in reason_items[:2])) if isinstance(reason_items, list) else ""
        decision_label = "SIGNAL PASS" if eligible else "FILTERED"
        decision_class = "positive" if eligible else "negative"
        link = ("<a href='https://dexscreener.com/solana/{}' target='_blank' rel='noopener noreferrer'>{}</a>".format(pair_address, symbol)
                if pair_address and pair_address.isalnum() else symbol)
        scanner_rows.append(
            "<tr><td class='sub mono'>{}</td><td><span class='coin'>{}</span><span class='sub mono'>{}</span></td>"
            "<td class='mono'>{:.0f}</td><td class='mono'>USD {:,.0f}</td><td class='mono'>USD {:,.0f}</td>"
            "<td class='{} mono'>{:+.1f}%</td><td class='sub'>{}</td><td class='{}'>{}</td><td class='sub'>{}</td></tr>".format(
                rank, link, address, score, liquidity, volume,
                "positive" if change5 >= 0 else "negative", change5, age_label,
                decision_class, decision_label, reason_text
            )
        )
    scanner_rows_html = "".join(scanner_rows) or '<tr><td colspan="9" class="sub" style="padding:22px">Waiting for first successful discovery scan.</td></tr>'
    brain = runtime.get("adaptive_brain", {})
    if not isinstance(brain, dict) or not brain:
        # Fall back to the persisted brain file so the dashboard can still render
        # useful values before the first fresh runtime-status write.
        persisted_brain = _read(directory / "adaptive_brain.json")
        analysis = persisted_brain.get("last_analysis", {})
        brain = dict(analysis) if isinstance(analysis, dict) else {}
        brain.setdefault("closed_trades", len(persisted_brain.get("closed_trades", [])))
        brain.setdefault("learning_sample_trades", brain.get("closed_trades", 0))
        brain.setdefault("active_min_score", persisted_brain.get("active_min_score", "—"))
        brain.setdefault("tuning_status", "Waiting for first completed paper trade")
        brain.setdefault("insights", [])
    brain_closed = escape(str(brain.get("closed_trades", 0)))
    brain_samples = escape(str(brain.get("learning_sample_trades", brain.get("closed_trades", 0))))
    brain_score = escape(str(brain.get("active_min_score", "—")))
    brain_tuning = escape(str(brain.get("tuning_status", "Waiting for first completed paper trade")))
    brain_insights = escape("; ".join(
        "{}: {} trades, {:.1f}% win rate, {:.2f}% avg return".format(
            item.get("pattern", "pattern"), int(item.get("sample_size", 0)),
            float(item.get("win_rate_pct", 0)), float(item.get("avg_return_pct", 0)))
        for item in brain.get("insights", [])[:3] if isinstance(item, dict)
    ) or "Collecting trade outcomes; insights appear after at least five matching trades.")
    starting_balance = float(state.get("starting_balance", 100) or 100)
    equity = cash + liquidation_value
    equity_change = equity - starting_balance
    equity_class = "positive" if equity_change >= 0 else "negative"
    chart_equities = equity_points[-100:] or [starting_balance]
    if not math.isclose(chart_equities[-1], equity, rel_tol=1e-8, abs_tol=1e-6):
        chart_equities.append(equity)
    chart_pnls = [point - starting_balance for point in chart_equities]
    chart_min, chart_max = min(chart_pnls + [0.0]), max(chart_pnls + [0.0])
    chart_span = max(chart_max - chart_min, 1.0)
    chart_coords = [(40 + i * 920 / max(len(chart_pnls) - 1, 1), 18 + (chart_max - value) / chart_span * 190) for i, value in enumerate(chart_pnls)]
    pnl_path = " ".join(("M" if i == 0 else "L") + "{:.2f},{:.2f}".format(x, y) for i, (x, y) in enumerate(chart_coords))
    zero_y = 18 + chart_max / chart_span * 190
    pnl_fill = pnl_path + " L{:.2f},218 L40,218 Z".format(chart_coords[-1][0])
    pnl_chart = ('<svg viewBox="0 0 1000 250" role="img" aria-label="Total portfolio P and L history" preserveAspectRatio="none">'
        '<defs><linearGradient id="pnlArea" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#53dfaa" stop-opacity=".28"/><stop offset="100%" stop-color="#53dfaa" stop-opacity="0"/></linearGradient></defs>'
        '<line x1="40" y1="{:.2f}" x2="960" y2="{:.2f}" stroke="#52637b" stroke-dasharray="5 7"/>'
        '<path d="{}" fill="url(#pnlArea)" stroke="none"/><path d="{}" fill="none" stroke="{}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>'
        '<text x="40" y="242" fill="#8393ad" font-size="14">Earlier</text><text x="960" y="242" fill="#8393ad" font-size="14" text-anchor="end">Latest</text></svg>'
        ).format(zero_y, zero_y, pnl_fill, pnl_path, "#53dfaa" if equity_change >= 0 else "#ff7f96")
    body = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">

<meta name="theme-color" content="#080d18">
<title>Orbit | Solana Paper Trader</title>
<style>
:root{color-scheme:dark;--bg:#080d18;--panel:#101827;--panel2:#131f31;--line:#243249;--muted:#8393ad;--text:#edf4ff;--blue:#64a9ff;--cyan:#61e4db;--green:#53dfaa;--red:#ff7f96}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 65% -20%,#172d4b 0,transparent 42%),var(--bg);color:var(--text);font:14px/1.5 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:inherit;text-decoration:none}button{font:inherit} .shell{min-height:100vh;display:grid;grid-template-columns:224px minmax(0,1fr)}
aside{border-right:1px solid var(--line);background:rgba(8,13,24,.78);padding:26px 16px;display:flex;flex-direction:column;gap:28px}
.brand{display:flex;align-items:center;gap:11px;padding:0 9px}.logo{height:38px;width:38px;border-radius:12px;display:grid;place-items:center;background:linear-gradient(145deg,#6de8df,#4e8fff);color:#081321;font-weight:900;font-size:20px;box-shadow:0 0 28px #54b9f433}
.brand strong{display:block;letter-spacing:.14em;font-size:13px}.brand small{color:var(--muted);font-size:10px;letter-spacing:.12em}
.navlabel{font-size:10px;letter-spacing:.16em;color:#63748e;padding:0 12px;margin-bottom:8px}
nav{display:grid;gap:5px}.navitem{display:flex;align-items:center;gap:11px;padding:11px 12px;border-radius:9px;color:#91a1ba;font-weight:550}
.navitem.active{background:linear-gradient(90deg,#1c3554,#15253a);color:#eaf5ff;border:1px solid #2a4667}.navicon{width:20px;text-align:center;color:var(--cyan);font-size:16px}
.asidebottom{margin-top:auto;border:1px solid var(--line);border-radius:12px;padding:14px;background:#0e1726}.asidebottom b{font-size:12px}.asidebottom p{color:var(--muted);font-size:11px;margin:6px 0 0}
main{min-width:0;padding:30px clamp(18px,3.5vw,48px) 36px;max-width:1600px;width:100%;margin:0 auto}
.topbar{display:flex;justify-content:space-between;align-items:center;gap:18px;margin-bottom:28px}.eyebrow{font-size:10px;color:var(--cyan);letter-spacing:.19em;font-weight:750;text-transform:uppercase}
h1{font-size:clamp(25px,3vw,34px);line-height:1.2;letter-spacing:-.045em;margin:7px 0 5px}.subtitle{color:var(--muted);margin:0}
.topright{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.status{display:flex;align-items:center;gap:8px;border:1px solid var(--line);background:#111b2b;padding:9px 12px;border-radius:9px;font-size:12px;color:#c3d0e3}
.pulse{width:7px;height:7px;border-radius:50%;background:var(--green);box-shadow:0 0 12px #53dfaa88}.idle .pulse{background:#8794a8;box-shadow:none}
.mode{border:1px solid #28615e;background:#102a2b;color:#8bf0d7;padding:9px 12px;border-radius:9px;font-size:11px;letter-spacing:.08em;font-weight:800}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px}.card{background:linear-gradient(145deg,rgba(19,31,49,.97),rgba(13,22,36,.97));border:1px solid var(--line);border-radius:13px;padding:18px;min-width:0;box-shadow:0 8px 24px #00000012}
.metrichead{display:flex;align-items:center;justify-content:space-between;color:#a0afc5;font-size:12px;gap:8px}.metricicon{width:29px;height:29px;border-radius:9px;background:#1a2b42;color:var(--blue);display:grid;place-items:center;font-size:15px}
.value{font-size:clamp(22px,2.2vw,29px);font-weight:750;letter-spacing:-.04em;margin:14px 0 5px;white-space:nowrap;transition:color .35s ease,opacity .35s ease,transform .35s ease}.pnl-card{margin-bottom:4px}.pnl-head{display:flex;align-items:center;justify-content:space-between;gap:12px}.pnl-legend{font-size:11px;color:var(--muted);display:flex;align-items:center;gap:8px}.pnl-legend span{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--green)}#pnl-chart{height:220px;max-width:100%;transition:opacity .2s ease}#pnl-chart svg{width:100%;height:100%;overflow:visible}.hint{font-size:11px;color:var(--muted)}.positive{color:var(--green)!important}.negative{color:var(--red)!important}
.sectionhead{display:flex;justify-content:space-between;align-items:end;gap:12px;margin:28px 0 13px}.sectionhead h2{font-size:16px;letter-spacing:-.02em;margin:0 0 3px}.sectionhead p{font-size:12px;color:var(--muted);margin:0}.count{font-size:11px;border:1px solid var(--line);padding:5px 9px;border-radius:7px;color:#b3c4dc}
.panel{border:1px solid var(--line);border-radius:13px;overflow:hidden;background:#0f1827} .tablewrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;min-width:620px}th{text-align:left;color:#7f91ac;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.1em;background:#111d2d;padding:13px 16px;white-space:nowrap}
td{padding:14px 16px;border-top:1px solid #202d40;color:#dce6f6;font-size:12px;vertical-align:middle}tbody tr:hover{background:#172338}
.coin{font-weight:750;color:#eef5ff;display:block}.coin a{color:#eef5ff;text-decoration:none}.coin a:hover{color:var(--cyan);text-decoration:underline}.sub{display:block;font-size:10px;color:#788aa5;overflow-wrap:anywhere}.mono{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}.tag{display:inline-flex;border-radius:6px;padding:4px 7px;font-size:10px;font-weight:800;letter-spacing:.05em}.buy{background:#123b34;color:#73e7bb}.sell{background:#3b202c;color:#ff9aae}
.notice{display:flex;gap:11px;align-items:flex-start;border-radius:10px;padding:13px 15px;margin-top:17px;border:1px solid #23433f;background:#0f2526}.notice .dot{flex:none;width:8px;height:8px;border-radius:50%;background:var(--green);margin-top:6px}.notice b{font-size:12px}.notice p{color:#9eb4c4;font-size:11px;margin:2px 0 0;overflow-wrap:anywhere}.notice.error{border-color:#5a2b3a;background:#2a1823}.notice.error .dot{background:var(--red)}
.healthgrid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.healthitem{padding:14px 16px;background:#101a29;border:1px solid var(--line);border-radius:10px;min-width:0}.healthitem span{display:block;color:var(--muted);font-size:11px;margin-bottom:5px}.healthitem b{font-size:12px;overflow-wrap:anywhere}
footer{display:flex;justify-content:space-between;gap:12px;margin-top:26px;padding-top:16px;border-top:1px solid var(--line);font-size:10px;color:#71829b;flex-wrap:wrap}
@media(max-width:1100px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.healthgrid{grid-template-columns:repeat(2,minmax(0,1fr))}.shell{grid-template-columns:190px minmax(0,1fr)}}
@media(max-width:700px){.shell{display:block}aside{display:none}main{padding:22px 14px}.topbar{align-items:flex-start;flex-direction:column}.topright{width:100%}.grid{gap:9px}.card{padding:13px}.value{font-size:22px}.healthgrid{grid-template-columns:repeat(2,minmax(0,1fr))}.sectionhead{margin-top:23px}}
@media(max-width:390px){.grid{grid-template-columns:1fr 1fr}.metrichead{font-size:10px}.value{font-size:19px}}
</style></head><body>
<div class="shell"><aside>
<div class="brand"><div class="logo">◈</div><div><strong>ORBIT</strong><small>SOLANA RESEARCH</small></div></div>
<div><div class="navlabel">WORKSPACE</div><nav>
<a class="navitem active" href="#overview"><span class="navicon">▦</span>Overview</a>
<a class="navitem" href="#scanner"><span class="navicon">⌕</span>DEX scanner</a>
<a class="navitem" href="#positions"><span class="navicon">◉</span>Open positions</a>
<a class="navitem" href="#activity"><span class="navicon">↗</span>Trade activity</a>
<a class="navitem" href="#health"><span class="navicon">⌁</span>System health</a>
</nav></div>
<div class="asidebottom"><b>Paper environment</b><p>Virtual funds only. This dashboard is read-only and cannot send transactions to Solana.</p></div>
</aside><main id="overview">
<header class="topbar"><div><div class="eyebrow">Trading intelligence / Local instance</div><h1>Paper trading overview</h1><p class="subtitle">A live view of your simulated Solana strategy.</p></div>
<div class="topright"><div class="status STATUSCLASS"><span class="pulse"></span><span>STATUS</span></div><div class="mode">PAPER MODE · SIMULATION</div></div></header>
<div class="grid">
<div class="card"><div class="metrichead">Portfolio equity <span class="metricicon">◈</span></div><div class="value" data-live="equity-val">EQUITYVAL</div><div class="hint EQUITYCLASS" data-live="equity-change">EQUITYCHANGE vs starting balance</div></div>
<div class="card"><div class="metrichead">Available cash <span class="metricicon">▤</span></div><div class="value" data-live="cash-val">CASHVAL</div><div class="hint">Virtual buying power</div></div>
<div class="card"><div class="metrichead">Realized P&amp;L <span class="metricicon">↗</span></div><div class="value REALIZEDCLASS" data-live="realized-val">REALIZEDVAL</div><div class="hint">Closed paper positions</div></div>
<div class="card"><div class="metrichead">Unrealized P&amp;L <span class="metricicon">⌁</span></div><div class="value UNREALIZEDCLASS" data-live="unrealized-val">UNREALIZEDVAL</div><div class="hint">Estimate on open positions</div></div>
</div>
<div class="grid analytics">
<div class="card"><div class="metrichead">Closed trades</div><div class="value" data-live="closed-count">CLOSEDCOUNT</div><div class="hint">Completed paper positions</div></div>
<div class="card"><div class="metrichead">Win rate</div><div class="value" data-live="win-rate">WINRATE</div><div class="hint">Winners / all closed trades</div></div>
<div class="card"><div class="metrichead">Profit factor</div><div class="value" data-live="profit-factor">PROFITFACTOR</div><div class="hint">Gross wins / gross losses</div></div>
<div class="card"><div class="metrichead">Fees paid est.</div><div class="value" data-live="fees-total">FEESTOTAL</div><div class="hint">Swap fees plus network-fee estimates</div></div>
<div class="card"><div class="metrichead">Max drawdown</div><div class="value" data-live="drawdown">DRAWDOWN</div><div class="hint">From recorded equity snapshots</div></div>
</div>
<div class="sectionhead" id="performance"><div><h2>Total P&amp;L</h2><p>Estimated liquidation equity minus starting balance, after modeled exit costs.</p></div><span class="count">LAST 100 SCANS</span></div>
<div class="card pnl-card"><div class="pnl-head"><div><div class="metrichead">Total portfolio P&amp;L</div><div class="value EQUITYCLASS" data-live="pnl-total">EQUITYCHANGE</div></div><div class="pnl-legend"><span></span>Simulated equity change</div></div><div id="pnl-chart" data-live="pnl-chart">PNLCHART</div><div class="hint">Historical points are recorded scan snapshots. The latest point estimates net liquidation of open positions; missing quotes can make this estimate stale.</div></div>
<div class="sectionhead" id="scanner"><div><h2>DEX scanner</h2><p>Broad Solana discovery, ranked signals, and hard-filter visibility. A signal pass is not security approval.</p></div><span class="count"><span data-live="scanner-count">SCANNERTOTAL</span> scanned · <span data-live="scanner-eligible">SCANNERELIGIBLE</span> signal pass</span></div>
<div class="panel tablewrap"><table style="min-width:850px"><thead><tr><th>#</th><th>Token / mint</th><th>Score</th><th>Liquidity</th><th>24h volume</th><th>5m change</th><th>Pair age</th><th>Strategy gate</th><th>Signal notes</th></tr></thead><tbody data-live="scanner-rows">SCANNERROWS</tbody></table></div>
<div class="hint" style="margin-top:8px">Discovery combines latest profiles, boosts, community takeovers, and rotating DEX search queries. This is broad coverage, not every Solana mint. Strategy filters, balance checks, loss lockout, cooldown, and RugCheck still gate entries.</div>
<div class="sectionhead" id="positions"><div><h2>Open paper positions</h2><p>Current simulated holdings and estimated value.</p></div><span class="count">COUNT OPEN</span></div>
<div class="panel tablewrap"><table><thead><tr><th>Asset / mint</th><th>Entry price</th><th>Mark price</th><th>Stop loss</th><th>Take profit</th><th>Market value</th><th>Unrealized P&amp;L</th><th>Return</th></tr></thead><tbody data-live="position-rows">ROWS</tbody></table></div>
<div class="sectionhead" id="activity"><div><h2>Recent paper activity</h2><p>Latest paper orders recorded by the strategy.</p></div><span class="count">LAST 12 EVENTS</span></div>
<div class="panel tablewrap"><table><thead><tr><th>Timestamp</th><th>Side</th><th>Asset</th><th>Reason</th><th>Realized P&amp;L</th><th>Fee est.</th></tr></thead><tbody data-live="trade-rows">RECENT_ACTIVITY</tbody></table></div>
<div class="sectionhead" id="brain"><div><h2>Adaptive strategy brain</h2><p>Persistent trade memory and cautious score-threshold learning.</p></div><span class="count">PAPER LEARNING</span></div>
<div class="healthgrid">
<div class="healthitem"><span>Closed trades / learning samples</span><b data-live="brain-closed">BRAINCLOSED / BRAINSAMPLES</b></div>
<div class="healthitem"><span>Active entry score threshold</span><b data-live="brain-score">BRAINSCORE</b></div>
<div class="healthitem" style="grid-column:span 2"><span>Learning / tuning status</span><b data-live="brain-tuning">BRAINTUNING</b></div>
<div class="healthitem" style="grid-column:span 4"><span>Observed market-pattern outcomes (descriptive, not causal proof)</span><b data-live="brain-insights">BRAININSIGHTS</b></div>
</div>
<div class="sectionhead" id="health"><div><h2>Runtime health</h2><p>Agent state and latest scan telemetry.</p></div><span class="count">REFRESHES EVERY 5 SEC</span></div>
<div class="healthgrid">
<div class="healthitem"><span>Last status update</span><b data-live="updated">UPDATED</b></div>
<div class="healthitem"><span>Latest scan</span><b data-live="scan">SCAN</b></div>
<div class="healthitem"><span>Markets received</span><b data-live="markets">MARKETS</b></div>
<div class="healthitem"><span>Data freshness</span><b data-live="freshness">FRESHNESS</b></div>
<div class="healthitem"><span>Stop loss / position</span><b data-live="risk-stop">RISKSTOP</b></div>
<div class="healthitem"><span>Take profit / position</span><b data-live="risk-take">RISKTAKE</b></div>
<div class="healthitem"><span>Position size / max positions</span><b data-live="risk-size">RISKSIZE</b></div>
<div class="healthitem"><span>Daily loss limit</span><b data-live="risk-daily">RISKDAILY</b></div>
<div class="healthitem"><span>Entries this cycle</span><b data-live="entries">ENTRIES</b></div>
<div class="healthitem"><span>Exits this cycle</span><b data-live="exits">EXITS</b></div>
<div class="healthitem"><span>Market snapshots saved</span><b data-live="snapshots">SNAPSHOTS</b></div>
<div class="healthitem"><span>RugCheck reports checked</span><b data-live="security-checks">SECURITYCHECKS</b></div>
<div class="healthitem"><span>RugCheck risk rejects</span><b data-live="security-rejected">SECURITYREJECTED</b></div>
<div class="healthitem"><span>RugCheck unavailable</span><b data-live="security-unavailable">SECURITYUNAVAILABLE</b></div>
<div class="healthitem" style="grid-column:span 2"><span>Validation diagnostics</span><b data-live="diagnostics">DIAGNOSTICS</b></div>
</div>
<div data-live="unquoted-notice">UNQUOTEDNOTICE</div>
<div data-live="error-notice">ERROR</div>
<footer><span>ORBIT · Solana paper-trading research terminal</span><span>Quotes are provider snapshots, not guaranteed real-time data. No live trading.</span></footer>
</main></div><script>
(()=>{let busy=false;async function refreshLiveData(){if(busy||document.hidden)return;busy=true;try{const r=await fetch("/",{cache:"no-store"});if(!r.ok)throw Error();const p=new DOMParser().parseFromString(await r.text(),"text/html");document.querySelectorAll("[data-live]").forEach(t=>{const k=t.getAttribute("data-live"),s=p.querySelector('[data-live="'+k+'"]');if(!s)return;if(k==="pnl-chart"){t.style.opacity=".3";setTimeout(()=>{t.innerHTML=s.innerHTML;t.style.opacity="1"},120)}else{if(t.innerHTML!==s.innerHTML)t.innerHTML=s.innerHTML;if(s.className)t.className=s.className}});const a=document.querySelector(".status"),b=p.querySelector(".status");if(a&&b){a.className=b.className;a.innerHTML=b.innerHTML};const e=document.querySelector('[data-live="error-notice"]'),f=p.querySelector('[data-live="error-notice"]');if(e&&f)e.innerHTML=f.innerHTML;const u=document.querySelector('[data-live="unquoted-notice"]'),v=p.querySelector('[data-live="unquoted-notice"]');if(u&&v)u.innerHTML=v.innerHTML}catch(_){}finally{busy=false}}setInterval(refreshLiveData,5000)})();
</script></body></html>"""
    replacements = {
        "STATUSCLASS": status_class,
        "STATUS": status,
        "CASHVAL": "USD " + format(cash, ",.2f"),
        "EQUITYVAL": "USD " + format(equity, ",.2f"),
        "EQUITYCLASS": equity_class,
        "EQUITYCHANGE": ("+" if equity_change >= 0 else "") + "USD " + format(equity_change, ",.2f"),
        "UNREALIZEDVAL": ("+" if unrealized >= 0 else "") + "USD " + format(unrealized, ",.2f"),
        "UNREALIZEDCLASS": "positive" if unrealized >= 0 else "negative",
        "REALIZEDVAL": ("+" if realized >= 0 else "") + "USD " + format(realized, ",.2f"),
        "REALIZEDCLASS": "positive" if realized >= 0 else "negative",
        "CLOSEDCOUNT": str(len(closed_pnls)),
        "COUNT": str(len(rows)),
        "WINRATE": format(win_rate, ".1f") + "%",
        "PROFITFACTOR": ("∞" if profit_factor == float("inf") else format(profit_factor, ".2f")),
        "FEESTOTAL": "USD " + format(fees_total, ",.2f"),
        "DRAWDOWN": format(max_drawdown, ".2f") + "%",
        "PNLCHART": pnl_chart,
        "SCANNERTOTAL": escape(str(runtime.get("scanner_candidates_total", len(scanner_candidates)))),
        "SCANNERELIGIBLE": escape(str(runtime.get("eligible_candidates", 0))),
        "SCANNERROWS": scanner_rows_html,
        "RISKSTOP": format(stop_loss_pct, ".1f") + "%",
        "RISKTAKE": format(take_profit_pct, ".1f") + "%",
        "RISKSIZE": "USD " + format(float(runtime.get("position_size_usd", 10.0) or 10.0), ".2f") + " / " + ("Balance-limited" if int(runtime.get("max_open_positions", 0) or 0) == 0 else str(runtime.get("max_open_positions"))),
        "RISKDAILY": "USD " + format(float(runtime.get("daily_loss_limit_usd", 5.0) or 5.0), ".2f"),
        "BRAINCLOSED": brain_closed,
        "BRAINSAMPLES": brain_samples,
        "BRAINSCORE": brain_score,
        "BRAINTUNING": brain_tuning,
        "BRAININSIGHTS": brain_insights,
        "UNQUOTEDNOTICE": unquoted_html,
        "UPDATED": updated, "SCAN": scan, "MARKETS": metrics["markets"],
        "ENTRIES": metrics["entries"], "EXITS": metrics["exits"],
        "SNAPSHOTS": escape(str(runtime.get("market_snapshot_count", 0))),
        "SECURITYCHECKS": escape(str(runtime.get("security_checks", 0))),
        "SECURITYREJECTED": escape(str(runtime.get("security_rejected", 0))),
        "SECURITYUNAVAILABLE": escape(str(runtime.get("security_unavailable", 0))),
        "FRESHNESS": freshness, "DIAGNOSTICS": diagnostics,
        "ERROR": error_html,
        "ROWS": "".join(rows) or '<tr><td colspan="8" class="sub" style="padding:22px">No open positions yet.</td></tr>',
        "RECENT_ACTIVITY": "".join(trade_rows) or '<tr><td colspan="6" class="sub" style="padding:22px">No paper activity recorded yet.</td></tr>',
    }
    for key, value in replacements.items():
        body = body.replace(key, value)
    return body


def start_dashboard(data_dir, host="127.0.0.1", port=8765):
    """Start a read-only dashboard on localhost only."""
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
