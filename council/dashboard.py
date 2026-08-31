"""Streamlit dashboard for Council."""
import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from council.alpaca_client import AlpacaClient
from council.orchestrator import Council
from council.indicators import compute_features

st.set_page_config(page_title="COUNCIL - Trading Floor", layout="wide", page_icon="🏛️")

st.markdown("""
<style>
  .stApp { background: #0a0e1a; }
  h1, h2, h3 { color: #e2e8f0 !important; }
  [data-testid="stMetricValue"] { color: #f1f5f9; }
</style>
""", unsafe_allow_html=True)

st.title("🏛️ COUNCIL — Autonomous Trading Floor")
st.caption("4 AI analysts debate every trade · Alpaca Paper Trading · MCP + CLI + API")

client = AlpacaClient()
council = Council(client)
acct = client.get_account()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Equity", f"${acct.equity:,.0f}")
c2.metric("Cash", f"${acct.cash:,.0f}")
c3.metric("Positions", len(client.get_positions()))
c4.metric("Mode", "MOCK (no keys)" if client.is_mock() else "PAPER ✓")

st.divider()

colL, colR = st.columns([1, 1.2])

with colL:
    st.subheader("🗳️ Run Debate")
    symbol = st.text_input("Symbol", "AAPL").upper().strip()
    notional = st.slider("Notional $", 100, 5000, 1000, 100)
    do_execute = st.checkbox("Execute (paper/mock) — place real paper order", value=False)
    if st.button("⚡ Council Debate", type="primary", use_container_width=True):
        with st.spinner(f"Council debating {symbol}..."):
            dec = council.debate(symbol, execute=do_execute, notional=notional)
        st.session_state["last_dec"] = dec
        st.session_state["last_symbol"] = symbol

    if "last_dec" in st.session_state:
        dec = st.session_state["last_dec"]
        color = {"buy":"#22c55e","sell":"#ef4444","hold":"#eab308"}[dec.action]
        st.markdown(f"<div style='background:{color}22;border:1px solid {color};padding:12px;border-radius:10px'><b style='color:{color};font-size:18px'>{dec.symbol} → {dec.action.upper()}</b> · consensus {dec.consensus:.0%} · <span style='color:#94a3b8'>{dec.mode}</span><br><span style='color:#cbd5e1'>{dec.thesis}</span></div>", unsafe_allow_html=True)
        st.write("")
        for v in dec.votes:
            icon = "🟢" if v["signal"]=="bullish" else "🔴" if v["signal"]=="bearish" else "🟡"
            with st.expander(f"{icon} {v['agent']}: {v['signal']} ({v['confidence']:.0%})"):
                st.write(v["reason"])
                if v.get("risks"): st.warning(v["risks"])
        if dec.order:
            st.success(f"Order {dec.order['id']} — {dec.order['status']} @ {dec.order.get('filled_price','?')} qty {dec.order['qty']}")

with colR:
    st.subheader("📈 Chart + Signals")
    sym_chart = st.session_state.get("last_symbol", symbol)
    df = client.get_bars(sym_chart, days=90)
    if not df.empty:
        feat = compute_features(df)
        # candlestick
        fig = go.Figure(data=[go.Candlestick(x=df["timestamp"], open=df["open"], high=df["high"], low=df["low"], close=df["close"], name=sym_chart)])
        fig.add_scatter(x=df["timestamp"], y=df["close"].rolling(20).mean(), mode="lines", name="SMA20", line=dict(color="#38bdf8", width=1))
        fig.add_scatter(x=df["timestamp"], y=df["close"].rolling(50).mean(), mode="lines", name="SMA50", line=dict(color="#a78bfa", width=1))
        fig.update_layout(height=360, margin=dict(l=0,r=0,t=10,b=0), paper_bgcolor="#0a0e1a", plot_bgcolor="#0a0e1a", font=dict(color="#94a3b8"), xaxis_rangeslider_visible=False, showlegend=True)
        st.plotly_chart(fig, use_container_width=True)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("RSI", f"{feat['rsi']:.0f}")
        m2.metric("MACD hist", f"{feat['macd_hist']:.2f}")
        m3.metric("5d", f"{feat['ret_5d']:+.1f}%")
        m4.metric("ATR", f"{feat['atr']:.2f}")

st.divider()
st.subheader("💼 Portfolio")
poss = client.get_positions()
if poss:
    dfp = pd.DataFrame([{"Symbol":p.symbol,"Qty":p.qty,"Avg":p.avg_price,"Now":p.current_price,"P&L":p.pnl,"P&L%":p.pnl_pct} for p in poss])
    st.dataframe(dfp.style.format({"Avg":"{:.2f}","Now":"{:.2f}","P&L":"{:+.2f}","P&L%":"{:+.1f}%"}), use_container_width=True)
else:
    st.info("No positions yet — run a debate with Execute checked to seed the mock portfolio.")

st.caption("Built for Alpaca AI Trading Agents Hackathon · Alpaca Trading API + MCP + CLI · Paper trading · No real money · github.com/yourname/council")
