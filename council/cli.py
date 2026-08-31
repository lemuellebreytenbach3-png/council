"""Council CLI: MCP-compatible JSON, cron-ready, typer."""
import json, sys
from typing import Optional, List
import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from council.alpaca_client import AlpacaClient
from council.orchestrator import Council

app = typer.Typer(add_completion=False, help="COUNCIL - Autonomous trading floor on Alpaca")
console = Console()

def _json_out(obj): typer.echo(json.dumps(obj, indent=2, default=str))

@app.command()
def debate(symbol: str = typer.Argument(..., help="Ticker e.g. AAPL"),
           execute: bool = typer.Option(False, "--execute", help="Actually place order (paper/mock)"),
           notional: float = typer.Option(1000, help="Notional USD if chair doesn't specify"),
           json_out: bool = typer.Option(False, "--json", help="JSON output for MCP/CLI piping")):
    """Run full council debate for a symbol."""
    council = Council()
    dec = council.debate(symbol.upper(), execute=execute, notional=notional)
    if json_out:
        _json_out({"symbol": dec.symbol, "action": dec.action, "qty": dec.qty, "consensus": dec.consensus, "thesis": dec.thesis, "votes": dec.votes, "order": dec.order, "mode": dec.mode})
        return
    # rich
    t = Table(title=f"COUNCIL DEBATE: {dec.symbol} -> {dec.action.upper()}  (consensus {dec.consensus:.0%})  [{dec.mode}]")
    t.add_column("Agent"); t.add_column("Signal"); t.add_column("Conf"); t.add_column("Reason", max_width=60)
    for v in dec.votes:
        color = "green" if v["signal"]=="bullish" else "red" if v["signal"]=="bearish" else "yellow"
        t.add_row(v["agent"], f"[{color}]{v['signal']}[/{color}]", f"{v['confidence']:.2f}", v["reason"][:90])
    console.print(t)
    console.print(Panel(dec.thesis, title="Chair Thesis", border_style="blue"))
    if dec.order: console.print(f"[bold]Order:[/bold] {dec.order}")
    elif dec.action != "hold": console.print(f"[dim]Dry run: would {dec.action} {dec.qty} of {dec.symbol} (add --execute to place)[/dim]")

@app.command()
def scan(symbols: str = typer.Argument(..., help="Comma-separated e.g. AAPL,MSFT,NVDA,TSLA"),
         execute: bool = typer.Option(False, "--execute"),
         json_out: bool = typer.Option(False, "--json")):
    """Scan multiple symbols."""
    council = Council()
    syms = [s.strip().upper() for s in symbols.split(",") if s.strip()]
    decs = council.scan(syms, execute=execute)
    if json_out:
        _json_out([{"symbol": d.symbol, "action": d.action, "qty": d.qty, "consensus": d.consensus, "thesis": d.thesis, "order": d.order} for d in decs]); return
    t = Table(title="COUNCIL SCAN")
    t.add_column("Symbol"); t.add_column("Action"); t.add_column("Qty"); t.add_column("Consensus"); t.add_column("Thesis", max_width=50)
    for d in decs:
        c = "green" if d.action=="buy" else "red" if d.action=="sell" else "yellow"
        t.add_row(d.symbol, f"[{c}]{d.action}[/{c}]", str(d.qty), f"{d.consensus:.0%}", d.thesis[:80])
    console.print(t)

@app.command()
def portfolio(json_out: bool = typer.Option(False, "--json")):
    """Show account + positions (paper or mock)."""
    client = AlpacaClient()
    acct = client.get_account(); poss = client.get_positions(); orders = client.get_orders(10)
    if json_out:
        _json_out({"account": {"cash": acct.cash, "equity": acct.equity, "buying_power": acct.buying_power}, "positions": [p.__dict__ for p in poss], "orders": [o.__dict__ for o in orders], "mode": "mock" if client.is_mock() else "paper"}); return
    console.print(Panel(f"Cash ${acct.cash:,.2f}  Equity ${acct.equity:,.2f}  Buying Power ${acct.buying_power:,.2f}  [{('MOCK' if client.is_mock() else 'PAPER')}]", title="Account"))
    if poss:
        t = Table()
        t.add_column("Symbol"); t.add_column("Qty"); t.add_column("Avg"); t.add_column("Now"); t.add_column("P&L"); t.add_column("P&L%")
        for p in poss:
            c = "green" if p.pnl >=0 else "red"
            t.add_row(p.symbol, str(p.qty), f"{p.avg_price:.2f}", f"{p.current_price:.2f}", f"[{c}]{p.pnl:+.2f}[/{c}]", f"[{c}]{p.pnl_pct:+.1f}%[/{c}]")
        console.print(t)
    else: console.print("[dim]No positions.[/dim]")
    if orders:
        t2 = Table(title="Recent Orders")
        t2.add_column("ID"); t2.add_column("Symbol"); t2.add_column("Side"); t2.add_column("Qty"); t2.add_column("Status")
        for o in orders: t2.add_row(o.id[:8], o.symbol, o.side, str(o.qty), o.status)
        console.print(t2)

@app.command()
def demo():
    """One-shot demo without keys: debates AAPL, shows portfolio, scans watchlist."""
    console.print("[bold blue]COUNCIL DEMO[/bold blue] - mock mode, no API keys needed\n")
    council = Council()
    for sym in ["AAPL", "TSLA"]:
        dec = council.debate(sym, execute=True, notional=500)
        console.print(f"  [bold]{sym}[/bold] -> [bold]{dec.action.upper()}[/bold] ({dec.consensus:.0%}) - {dec.thesis[:110]}")
        if dec.order: console.print(f"    order {dec.order['id']} {dec.order['status']} qty {dec.order['qty']} @ {dec.order.get('filled_price','?')}")
    console.print()
    # show portfolio from SAME client (so demo actually shows the filled orders)
    client = council.client
    acct = client.get_account(); poss = client.get_positions(); orders = client.get_orders(10)
    console.print(Panel(f"Cash ${acct.cash:,.2f}  Equity ${acct.equity:,.2f}  Buying Power ${acct.buying_power:,.2f}  [{('MOCK' if client.is_mock() else 'PAPER')}]", title="Account (after demo trades)"))
    if poss:
        t = Table()
        t.add_column("Symbol"); t.add_column("Qty"); t.add_column("Avg"); t.add_column("Now"); t.add_column("P&L"); t.add_column("P&L%")
        for p in poss:
            c = "green" if p.pnl >=0 else "red"
            t.add_row(p.symbol, str(p.qty), f"{p.avg_price:.2f}", f"{p.current_price:.2f}", f"[{c}]{p.pnl:+.2f}[/{c}]", f"[{c}]{p.pnl_pct:+.1f}%[/{c}]")
        console.print(t)
    else: console.print("[dim]No positions (all holds).[/dim]")
    if orders:
        t2 = Table(title="Recent Orders")
        t2.add_column("ID"); t2.add_column("Symbol"); t2.add_column("Side"); t2.add_column("Qty"); t2.add_column("Status")
        for o in orders: t2.add_row(o.id[:8], o.symbol, o.side, str(o.qty), o.status)
        console.print(t2)

@app.command()
def mcp_tools():
    """Print MCP tool definitions for Alpaca MCP server wiring."""
    tools = [
        {"name": "council_debate", "description": "Run Council debate for a symbol", "args": {"symbol": "str", "execute": "bool"}},
        {"name": "council_scan", "description": "Scan watchlist", "args": {"symbols": "comma-separated"}},
        {"name": "council_portfolio", "description": "Get portfolio + orders", "args": {}},
    ]
    _json_out(tools)

if __name__ == "__main__": app()
