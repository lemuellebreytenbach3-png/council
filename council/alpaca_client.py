"""Alpaca client: paper trading first, mock fallback. Used by all agents."""
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd

try:
    from alpaca.trading.client import TradingClient
    from alpaca.trading.requests import MarketOrderRequest, GetOrdersRequest
    from alpaca.trading.enums import OrderSide, TimeInForce, QueryOrderStatus
    from alpaca.data.historical import StockHistoricalDataClient, CryptoHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest, CryptoBarsRequest
    from alpaca.data.timeframe import TimeFrame
    HAS_ALPACA = True
except ImportError:
    HAS_ALPACA = False

from dotenv import load_dotenv
load_dotenv()

@dataclass
class Position:
    symbol: str; qty: float; avg_price: float; current_price: float
    @property
    def market_value(self): return self.qty * self.current_price
    @property
    def pnl(self): return (self.current_price - self.avg_price) * self.qty
    @property
    def pnl_pct(self): return (self.current_price / self.avg_price - 1) * 100 if self.avg_price else 0

@dataclass
class Account:
    cash: float = 100000.0; equity: float = 100000.0; buying_power: float = 100000.0
    positions: list = field(default_factory=list)

@dataclass
class Order:
    id: str; symbol: str; side: str; qty: float; status: str
    created_at: str = ""; filled_price: Optional[float] = None

class AlpacaClient:
    """Wraps alpaca-py, falls back to mock + yfinance for demo/judging without keys."""
    def __init__(self, paper: bool = True):
        self.paper = paper
        self.api_key = os.getenv("ALPACA_API_KEY", "")
        self.secret = os.getenv("ALPACA_SECRET_KEY", "")
        self.has_keys = bool(self.api_key and self.secret and "your_" not in self.api_key)
        self._mock_positions: dict[str, Position] = {}
        self._mock_cash = 100000.0
        self._mock_orders: list[Order] = []

        if HAS_ALPACA and self.has_keys:
            try:
                self.trading = TradingClient(self.api_key, self.secret, paper=paper)
                self.data_client = StockHistoricalDataClient(self.api_key, self.secret)
                try: self.crypto_client = CryptoHistoricalDataClient(self.api_key, self.secret)
                except: self.crypto_client = None
                self.live = True
            except Exception:
                self.live = False
                self.trading = None; self.data_client = None; self.crypto_client = None
        else:
            self.live = False; self.trading = None; self.data_client = None; self.crypto_client = None

    # --- Account ---
    def get_account(self) -> Account:
        if self.live:
            try:
                a = self.trading.get_account()
                return Account(cash=float(a.cash), equity=float(a.equity), buying_power=float(a.buying_power))
            except Exception: pass
        # mock
        equity = self._mock_cash + sum(p.market_value for p in self._mock_positions.values())
        return Account(cash=self._mock_cash, equity=equity, buying_power=self._mock_cash, positions=list(self._mock_positions.values()))

    def get_positions(self) -> list[Position]:
        if self.live:
            try:
                poss = self.trading.get_all_positions()
                return [Position(symbol=p.symbol, qty=float(p.qty), avg_price=float(p.avg_entry_price), current_price=float(p.current_price)) for p in poss]
            except Exception: pass
        return list(self._mock_positions.values())

    # --- Market Data ---
    def get_bars(self, symbol: str, days: int = 60) -> pd.DataFrame:
        """Fetch daily bars via Alpaca or yfinance fallback."""
        is_crypto = "/" in symbol
        if self.live and self.data_client:
            try:
                if is_crypto and getattr(self, 'crypto_client', None):
                    req = CryptoBarsRequest(symbol_or_symbols=symbol, timeframe=TimeFrame.Day, start=datetime.now() - timedelta(days=days+5))
                    bars = self.crypto_client.get_crypto_bars(req)
                    df = bars.df
                    if not df.empty:
                        if isinstance(df.index, pd.MultiIndex): df = df.xs(symbol, level=0)
                        df = df.reset_index()
                        # normalize crypto cols: timestamp/open/high/low/close/volume
                        if "close" not in df.columns and "Close" in df.columns:
                            df.rename(columns={"Timestamp":"timestamp","Open":"open","High":"high","Low":"low","Close":"close","Volume":"volume"}, inplace=True)
                        return df
                else:
                    req = StockBarsRequest(symbol_or_symbols=symbol, timeframe=TimeFrame.Day, start=datetime.now() - timedelta(days=days+5))
                    bars = self.data_client.get_stock_bars(req)
                    df = bars.df
                    if not df.empty:
                        if isinstance(df.index, pd.MultiIndex): df = df.xs(symbol, level=0)
                        df = df.reset_index()
                        return df
            except Exception: pass
        # yfinance fallback (free, no key) — skip for crypto (yahoo brittle)
        if not is_crypto:
            try:
                import yfinance as yf
                df = yf.download(symbol, period=f"{days}d", interval="1d", progress=False, auto_adjust=True)
                if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
                df = df.reset_index()
                df.rename(columns={"Date":"timestamp","Open":"open","High":"high","Low":"low","Close":"close","Volume":"volume"}, inplace=True)
                if not df.empty and "close" in df.columns: return df
            except Exception: pass
        # synthetic fallback
        import numpy as np
        np.random.seed(hash(symbol) % 2**32)
        base = 50000 if is_crypto else 100
        prices = base + np.cumsum(np.random.randn(days) * (base*0.02))
        prices = np.maximum(prices, base*0.5)
        dates = pd.date_range(end=datetime.now(), periods=days, freq="D")
        return pd.DataFrame({"timestamp": dates, "open": prices, "high": prices*1.02, "low": prices*0.98, "close": prices, "volume": np.random.randint(1e6, 5e6, days)})

    def get_snapshot(self, symbol: str) -> dict:
        df = self.get_bars(symbol, days=5)
        if df is None or df.empty: return {"symbol": symbol, "price": 50000.0 if "/" in symbol else 100.0}
        last = df.iloc[-1]
        return {"symbol": symbol, "price": float(last["close"]), "open": float(last["open"]), "high": float(last["high"]), "low": float(last["low"]), "volume": float(last.get("volume", 0))}

    # --- Orders ---
    def submit_order(self, symbol: str, side: str, qty: float = None, notional: float = None, reason: str = "") -> Order:
        oid = f"mock-{len(self._mock_orders)+1:04d}"
        snap = self.get_snapshot(symbol)
        price = snap["price"]
        effective_qty = qty if qty is not None else (round(notional/price, 4) if notional else 0)
        order = Order(id=oid, symbol=symbol, side=side, qty=effective_qty, status="filled", filled_price=price, created_at=datetime.now().isoformat())
        if self.live:
            try:
                side_enum = OrderSide.BUY if side == "buy" else OrderSide.SELL
                req = MarketOrderRequest(symbol=symbol, qty=qty, notional=notional, side=side_enum, time_in_force=TimeInForce.DAY)
                r = self.trading.submit_order(req)
                order.id = str(r.id); order.status = str(r.status); order.filled_price = float(r.filled_avg_price or price)
                return order
            except Exception as e:
                order.status = f"error: {e}"
                return order
        # mock execution
        cost = (qty or 0) * price if qty else (notional or 0)
        if side == "buy":
            if cost > self._mock_cash: order.status = "rejected: insufficient funds"; return order
            self._mock_cash -= cost
            pos = self._mock_positions.get(symbol)
            if pos: 
                new_qty = pos.qty + (qty or 0)
                pos.avg_price = (pos.avg_price*pos.qty + price*(qty or 0))/new_qty if new_qty else price
                pos.qty = new_qty; pos.current_price = price
            else: self._mock_positions[symbol] = Position(symbol=symbol, qty=qty or 0, avg_price=price, current_price=price)
        else:
            pos = self._mock_positions.get(symbol)
            if not pos or pos.qty < (qty or 0): order.status = "rejected: insufficient shares"; return order
            self._mock_cash += cost
            pos.qty -= qty or 0
            pos.current_price = price
            if pos.qty <= 0: del self._mock_positions[symbol]
        self._mock_orders.append(order)
        return order

    def get_orders(self, limit: int = 20) -> list[Order]:
        if self.live:
            try:
                req = GetOrdersRequest(status=QueryOrderStatus.ALL, limit=limit)
                orders = self.trading.get_orders(req)
                return [Order(id=str(o.id), symbol=o.symbol, side=str(o.side), qty=float(o.qty or 0), status=str(o.status), created_at=str(o.created_at)) for o in orders]
            except Exception: pass
        return self._mock_orders[-limit:]

    def is_mock(self) -> bool: return not self.live
