"""4 Council Agents + shared types."""
from dataclasses import dataclass, asdict
from typing import Literal
import json, re
from .llm import call_llm

Signal = Literal["bullish", "bearish", "neutral"]

@dataclass
class AgentVote:
    agent: str
    signal: Signal
    confidence: float  # 0-1
    reason: str
    key_levels: dict = None
    risks: str = ""
    def to_dict(self): return asdict(self)

def _parse_llm_json(text: str, fallback_signal="neutral") -> dict:
    try:
        # extract first JSON object
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m: d = json.loads(m.group(0))
        else: d = {}
    except Exception: d = {}
    # accept both {signal} and {action: buy/sell/hold}
    sig = d.get("signal")
    if not sig and "action" in d:
        m_action = {"buy":"bullish","sell":"bearish","hold":"neutral"}
        sig = m_action.get(str(d["action"]).lower())
    if sig not in ("bullish","bearish","neutral"): sig = fallback_signal
    return {"signal": sig, "confidence": float(d.get("confidence", 0.5)), "reason": d.get("reason") or d.get("thesis") or d.get("reasons") or text[:200], "key_levels": d.get("key_levels", {})}

# ---- Agents ----

class QuantAgent:
    name = "Quant"
    system = "You are a ruthless quantitative analyst. You only care about price, volume, and momentum. Be concise. Return JSON with keys: signal (bullish/bearish/neutral), confidence (0-1), reason (1 sentence), key_levels {support, resistance}."
    def analyze(self, symbol: str, features: dict, bars_tail: str) -> AgentVote:
        prompt = f"Symbol {symbol}. Features: {json.dumps(features, indent=2)}\nRecent bars (close): {bars_tail}\nRules: RSI>70 bearish, RSI<30 bullish, MACD hist >0 bullish, price > SMA20 bullish. Vote now. JSON only."
        raw = call_llm(prompt, self.system)
        d = _parse_llm_json(raw)
        # heuristic guardrail: adjust if LLM drifts
        rsi = features.get("rsi", 50)
        if rsi > 75 and d.get("signal") == "bullish": d["confidence"] = min(d.get("confidence",0.6), 0.55)
        if rsi < 25 and d.get("signal") == "bearish": d["confidence"] = min(d.get("confidence",0.6), 0.55)
        return AgentVote(agent=self.name, signal=d.get("signal","neutral"), confidence=float(d.get("confidence",0.5)), reason=d.get("reason","quant view"), key_levels=d.get("key_levels",{}))

class SentimentAgent:
    name = "Sentiment"
    system = "You are a sentiment and news analyst. You read between the lines: headlines, social chatter, fear/greed. Return JSON with signal, confidence, reason, key_levels."
    def analyze(self, symbol: str, features: dict, news_snippet: str = "") -> AgentVote:
        # fetch news snippet via yfinance if not provided - lightweight
        if not news_snippet:
            try:
                import yfinance as yf
                t = yf.Ticker(symbol)
                news = t.news[:3] if hasattr(t, 'news') and t.news else []
                news_snippet = " | ".join([n.get("title","") for n in news]) or "No major headlines. Market chatter neutral."
            except Exception:
                news_snippet = "No news available."
        ret5 = features.get("ret_5d", 0); vol_ratio = features.get("vol_last",0)/max(features.get("vol_avg20",1),1)
        prompt = f"Symbol {symbol}. 5d return {ret5:.2f}%, vol ratio {vol_ratio:.2f}, price {features.get('price')}. News: {news_snippet[:600]}\nIs crowd euphoric or fearful? Contrarian lens welcome. JSON only."
        raw = call_llm(prompt, self.system)
        d = _parse_llm_json(raw)
        return AgentVote(agent=self.name, signal=d.get("signal","neutral"), confidence=float(d.get("confidence",0.5)), reason=d.get("reason","sentiment view") + f" | headlines: {news_snippet[:120]}", key_levels=d.get("key_levels",{}))

class FundamentalsAgent:
    name = "Fundamentals"
    system = "You are a fundamentals analyst. You think in terms of valuation, earnings, sector, and regime. Return JSON with signal, confidence, reason."
    def analyze(self, symbol: str, features: dict) -> AgentVote:
        # pull some fundamentals via yfinance
        info_snip = ""
        try:
            import yfinance as yf
            info = yf.Ticker(symbol).info
            info_snip = f"PE {info.get('trailingPE','?')}, PEG {info.get('pegRatio','?')}, margin {info.get('profitMargins','?')}, sector {info.get('sector','?')}, 52w {info.get('fiftyTwoWeekLow','?')}-{info.get('fiftyTwoWeekHigh','?')}"
        except Exception: info_snip = "No fundamentals fetched."
        prompt = f"Symbol {symbol}. Price {features.get('price')}, SMA50 {features.get('sma50'):.2f}, 20d return {features.get('ret_20d',0):.2f}%. Fundamentals: {info_snip}\nIs this quality or junk? Cheap or expensive? JSON only."
        raw = call_llm(prompt, self.system)
        d = _parse_llm_json(raw)
        return AgentVote(agent=self.name, signal=d.get("signal","neutral"), confidence=float(d.get("confidence",0.5)), reason=d.get("reason","fundamentals view") + f" | {info_snip[:150]}", key_levels=d.get("key_levels",{}))

class RiskAgent:
    name = "Risk"
    system = "You are the Risk Manager. Your job is to VETO bad trades. You care about position sizing, drawdown, volatility, and correlation. Return JSON with signal (bullish=approve long, bearish=approve short/exit, neutral=abstain/reduce), confidence, reason, risks."
    def analyze(self, symbol: str, features: dict, account, positions) -> AgentVote:
        pos = next((p for p in positions if p.symbol == symbol), None)
        exposure = (pos.market_value / max(account.equity,1)*100) if pos else 0
        atr = features.get("atr", 1); price = features.get("price",100)
        vol_pct = atr/price*100 if price else 0
        prompt = f"Symbol {symbol}. Current exposure {exposure:.1f}% of equity, cash {account.cash:.0f}, equity {account.equity:.0f}, ATR {atr:.2f} ({vol_pct:.1f}%), RSI {features.get('rsi',50):.0f}, vol ratio {features.get('vol_last',0)/max(features.get('vol_avg20',1),1):.2f}\nShould we size up, reduce, or veto? Max 15% per name. JSON with signal, confidence, reason, risks."
        raw = call_llm(prompt, self.system)
        d = _parse_llm_json(raw)
        # hard guardrails
        risks = d.get("risks","")
        if exposure > 15 and d.get("signal")=="bullish":
            return AgentVote(agent=self.name, signal="neutral", confidence=0.85, reason="VETO: already over 15% exposure", risks="concentration risk", key_levels={})
        if vol_pct > 5 and d.get("confidence",0) > 0.8:
            d["confidence"] = 0.6; risks += " | high volatility caps confidence"
        return AgentVote(agent=self.name, signal=d.get("signal","neutral"), confidence=float(d.get("confidence",0.5)), reason=d.get("reason","risk view"), risks=risks or d.get("risks",""), key_levels=d.get("key_levels",{}))
