# 🏛️ COUNCIL — Autonomous Trading Floor on Alpaca

**4 AI analysts debate every trade. You get the thesis, the vote, and the order.**

Built for the **Alpaca AI Trading Agents Hackathon** (lablab.ai, Aug 28–Sep 4 2026) — runs entirely on **Alpaca's Trading API + MCP Server + CLI** in **paper trading** (no real money).

![Python](https://img.shields.io/badge/Python-3.10%2B-blue) ![Alpaca](https://img.shields.io/badge/Alpaca-Paper%20Trading-green) ![License](https://img.shields.io/badge/License-MIT-lightgrey)

## Why Council Wins

Every other bot is a black box. Council is a **trading floor**:

| Agent | Role | What it votes on |
|---|---|---|
| **Quant** | Technicals | RSI, MACD, Bollinger, SMA, volume, ATR |
| **Sentiment** | Crowd & News | Headlines, 5d momentum, vol regime, contrarian signals |
| **Fundamentals** | Quality & Value | PE/PEG/margins/sector/52w (via yfinance), price vs SMA50 |
| **Risk** | The Veto | Exposure caps (15%/name), ATR/vol caps, drawdown control |

A **Chair LLM** (Anthropic → OpenAI → Ollama → deterministic mock) weighs the votes, writes a 2-sentence thesis, and decides **buy / sell / hold**. Risk can veto. Low consensus → hold.

**Stack:** `alpaca-py` + `Alpaca MCP Server (65 tools)` + `Alpaca CLI` + `yfinance` fallback + pluggable LLM. JSON everywhere — CLI pipes to cron/MCP/CI.

## Quickstart (60 seconds, no API keys)

```bash
git clone https://github.com/yourname/council && cd council
pip install -e .
council demo                          # mock debate, mock order, portfolio
council debate AAPL --json            # single-symbol debate (JSON for MCP)
council portfolio                     # account + positions
streamlit run council/dashboard.py    # dashboard at localhost:8501
```

Add real paper trading:

```bash
cp .env.example .env   # put ALPACA_API_KEY + ALPACA_SECRET_KEY (Paper keys)
council debate TSLA --execute --json  # places real paper order
council scan AAPL,MSFT,NVDA,TSLA --execute --json
```

## Alpaca Integration (what judges check)

**Trading API** — `council/alpaca_client.py` wraps `TradingClient` + `StockHistoricalDataClient`. Live when keys present, mock+yfinance when not (so judges can run without keys).

**MCP Server** — Council is MCP-native:
```json
// mcp.json — add alongside alpacahq/alpaca-mcp-server
{
  "mcpServers": {
    "alpaca": { "command": "uvx", "args": ["alpaca-mcp-server@latest"], "env": {"ALPACA_API_KEY": "...", "ALPACA_SECRET_KEY": "..."} },
    "council": { "command": "council", "args": ["mcp-tools"] }
  }
}
```
In Claude/Cursor: *"Ask the Council about NVDA — debate and execute if consensus >70%"* → Council calls Alpaca MCP tools + its own debate.

**CLI** — Built for agents & cron:
```bash
council debate AAPL --execute --json | jq .thesis
council scan AAPL,MSFT,NVDA --execute --json > decisions.json
# cron: every market open
0 13 * * 1-5 council scan AAPL,MSFT,NVDA,TSLA,SPY --execute --json >> ~/council.log
# Alpaca CLI coexistence (same paper env)
alpaca order list --status open --json
alpaca data bars --symbol AAPL --start 2025-08-01 --timeframe 1Day --json | jq .
```

**Paper Trading** — Default. `paper=True`, mock fallback never touches real money. Dashboard and CLI both show `MOCK` vs `PAPER` badge. Reset with `https://app.alpaca.markets/paper` dashboard.

## CLI Reference

```
council debate  SYMBOL              [--execute] [--notional 1000] [--json]
council scan    AAPL,MSFT,NVDA      [--execute] [--json]
council portfolio                   [--json]
council demo                        # one-shot no-key demo
council mcp-tools                   # MCP tool definitions
```

All `--json` outputs are stable and pipeable (`jq`, cron, MCP).

## Dashboard

```bash
streamlit run council/dashboard.py
```
- Left: debate controls + live vote cards + thesis + order receipt
- Right: candlestick + SMA20/50 + RSI/MACD/ATR
- Bottom: portfolio P&L table

Dark, hackathon-ready, no config.

## How It Works

```
yfinance/Alpaca bars → indicators.py (RSI/MACD/BB/ATR/SMA)
                    → 4 agents (llm.py: Anthropic→OpenAI→Ollama→mock)
                    → weighted score → Chair LLM → action/qty/thesis
                    → Risk veto → Alpaca submit_order (or mock)
```

LLM is **fully pluggable** — set `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` or run `ollama serve` with `qwen3:4b`. No key? Deterministic mock still debates (hash-seeded) so judging never breaks.

## Submission Checklist (lablab.ai)

- [x] Public GitHub repo + MIT license
- [x] Demo: `council demo` + Streamlit dashboard
- [x] Alpaca Trading API (orders, positions, bars)
- [x] Alpaca MCP Server (65 tools, docs access) + Council MCP wiring
- [x] Alpaca CLI (JSON piping, cron example)
- [x] Paper trading only
- [ ] Loom video (2 min: debate → thesis → order → portfolio)
- [ ] Cover image + slides (see `/pitch`)

## Roadmap

- Options + crypto council (Alpaca supports both)
- Memory: council journal (SQLite) + weekly self-review
- Slack/Telegram: "Council, what should I buy today?" → debate digest

## Disclaimer

Educational. Not investment advice. Paper trading only. Past LLM reasoning ≠ future returns.

---
Built with ❤️ for Alpaca × lablab.ai
