"""Technical indicators - pure python, no TA-Lib needed."""
import pandas as pd
import numpy as np

def rsi(series: pd.Series, period=14) -> pd.Series:
    delta = series.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
    rs = gain / (loss + 1e-9)
    return 100 - (100 / (1 + rs))

def ema(series: pd.Series, span=20) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()

def macd(series: pd.Series):
    e12 = ema(series, 12); e26 = ema(series, 26)
    line = e12 - e26
    signal = ema(line, 9)
    hist = line - signal
    return line, signal, hist

def bollinger(series: pd.Series, period=20, std=2):
    ma = series.rolling(period).mean()
    sd = series.rolling(period).std()
    return ma + std*sd, ma, ma - std*sd

def atr(df: pd.DataFrame, period=14) -> pd.Series:
    hl = df["high"] - df["low"]
    hc = (df["high"] - df["close"].shift(1)).abs()
    lc = (df["low"] - df["close"].shift(1)).abs()
    tr = pd.concat([hl, hc, lc], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def compute_features(df: pd.DataFrame) -> dict:
    if df is None or df.empty or "close" not in df.columns or len(df) < 2:
        return {"price": 100.0, "sma20": 100.0, "sma50": 100.0, "rsi": 50.0, "macd_line": 0.0, "macd_signal": 0.0, "macd_hist": 0.0, "bb_upper": 105.0, "bb_lower": 95.0, "vol_avg20": 1e6, "vol_last": 1e6, "atr": 1.0, "ret_5d": 0.0, "ret_20d": 0.0}
    c = df["close"]
    r = rsi(c).iloc[-1] if len(c) >= 15 else 50
    m_line, m_sig, m_hist = macd(c)
    bb_u, bb_m, bb_l = bollinger(c)
    features = {
        "price": float(c.iloc[-1]),
        "sma20": float(c.rolling(20).mean().iloc[-1]) if len(c)>=20 else float(c.mean()),
        "sma50": float(c.rolling(50).mean().iloc[-1]) if len(c)>=50 else float(c.mean()),
        "rsi": float(r) if pd.notna(r) else 50,
        "macd_line": float(m_line.iloc[-1]) if pd.notna(m_line.iloc[-1]) else 0,
        "macd_signal": float(m_sig.iloc[-1]) if pd.notna(m_sig.iloc[-1]) else 0,
        "macd_hist": float(m_hist.iloc[-1]) if pd.notna(m_hist.iloc[-1]) else 0,
        "bb_upper": float(bb_u.iloc[-1]) if pd.notna(bb_u.iloc[-1]) else float(c.iloc[-1]*1.05),
        "bb_lower": float(bb_l.iloc[-1]) if pd.notna(bb_l.iloc[-1]) else float(c.iloc[-1]*0.95),
        "vol_avg20": float(df["volume"].rolling(20).mean().iloc[-1]) if len(df)>=20 else float(df["volume"].mean()),
        "vol_last": float(df["volume"].iloc[-1]),
        "atr": float(atr(df).iloc[-1]) if len(df)>=15 else float(c.std()),
        "ret_5d": float(c.pct_change(5).iloc[-1]*100) if len(c)>=6 else 0,
        "ret_20d": float(c.pct_change(20).iloc[-1]*100) if len(c)>=21 else 0,
    }
    return features
