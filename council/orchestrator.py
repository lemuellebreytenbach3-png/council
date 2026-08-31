"""Council Orchestrator: runs debate, vote, execute."""
from dataclasses import dataclass, asdict
from typing import List
import json
from .alpaca_client import AlpacaClient
from .indicators import compute_features
from .agents import QuantAgent, SentimentAgent, FundamentalsAgent, RiskAgent, AgentVote
from .llm import call_llm

@dataclass
class CouncilDecision:
    symbol: str
    action: str  # buy / sell / hold
    qty: float
    votes: List[dict]
    consensus: float  # 0-1 agreement
    thesis: str
    order: dict = None
    mode: str = "paper"

class Council:
    def __init__(self, client: AlpacaClient = None):
        self.client = client or AlpacaClient()
        self.quant = QuantAgent(); self.sentiment = SentimentAgent()
        self.fund = FundamentalsAgent(); self.risk = RiskAgent()

    def debate(self, symbol: str, execute: bool = False, notional: float = 1000) -> CouncilDecision:
        df = self.client.get_bars(symbol, days=60)
        features = compute_features(df)
        bars_tail = ", ".join(f"{x:.2f}" for x in df["close"].tail(10).tolist())
        account = self.client.get_account()
        positions = self.client.get_positions()

        # parallel-ish agent votes (sequential but fast with mock)
        v_quant = self.quant.analyze(symbol, features, bars_tail)
        v_sent = self.sentiment.analyze(symbol, features)
        v_fund = self.fund.analyze(symbol, features)
        v_risk = self.risk.analyze(symbol, features, account, positions)
        votes: List[AgentVote] = [v_quant, v_sent, v_fund, v_risk]

        # consensus: map signals to +1/-1/0
        score_map = {"bullish": 1, "bearish": -1, "neutral": 0}
        weighted = sum(score_map[v.signal] * v.confidence for v in votes) / max(sum(v.confidence for v in votes), 1)
        # consensus strength = agreement magnitude
        consensus = abs(weighted)

        # LLM chair summarizes thesis + final action
        vote_summary = "\n".join([f"- {v.agent}: {v.signal} ({v.confidence:.2f}) - {v.reason}" for v in votes])
        chair_prompt = f"""You are the Council Chair. 4 analysts voted on {symbol}:
{vote_summary}
Features: price {features['price']:.2f}, RSI {features['rsi']:.0f}, SMA20 {features['sma20']:.2f}, 5d {features['ret_5d']:.1f}%, 20d {features['ret_20d']:.1f}%, vol_ratio {features['vol_last']/max(features['vol_avg20'],1):.2f}
Account: cash {account.cash:.0f}, equity {account.equity:.0f}, mock={self.client.is_mock()}
Weighted score {weighted:.2f} (positive=bullish). Consensus {consensus:.2f}.
Decide ONE action: buy, sell, or hold. If buy/sell, suggest qty or notional. Be decisive. Return JSON: {{"action": "buy|sell|hold", "qty": number, "notional": number, "thesis": "2-3 sentences"}}. If consensus <0.4, lean hold."""
        chair_raw = call_llm(chair_prompt, "You are the Council Chair. Decide trades. JSON only.")
        try:
            import re, json
            m = re.search(r"\{.*\}", chair_raw, re.DOTALL)
            chair = json.loads(m.group(0)) if m else {}
        except Exception: chair = {}
        action = chair.get("action")
        # fallback: if LLM didn't return valid action (mock often returns signal not action), use weighted vote
        if action not in ("buy","sell","hold"):
            action = "hold" if abs(weighted) < 0.30 else ("buy" if weighted > 0 else "sell")
        # enforce consensus guardrail
        if consensus < 0.25: action = "hold"
        # veto if Risk bearish with high confidence and action is buy
        if v_risk.signal == "bearish" and v_risk.confidence > 0.75 and action == "buy":
            action = "hold"; chair["thesis"] = (chair.get("thesis","") + " | RISK VETO override.").strip()

        thesis = chair.get("thesis") or f"Council weighted {weighted:+.2f}, consensus {consensus:.1%}. Quant {v_quant.signal}, Sentiment {v_sent.signal}, Fundamentals {v_fund.signal}, Risk {v_risk.signal}."

        qty = chair.get("qty") or 0
        notional_chair = chair.get("notional")
        # normalize qty
        price = features["price"]
        if action in ("buy","sell") and not qty and notional_chair: qty = round(notional_chair / price, 4)
        elif action in ("buy","sell") and not qty: qty = round(notional / price, 4)
        # cap to max position pct
        if action == "buy" and qty:
            max_notional = account.equity * 0.15
            if qty * price > max_notional: qty = round(max_notional / price, 4)

        order_dict = None
        if execute and action in ("buy","sell") and qty and qty > 0:
            side = "buy" if action == "buy" else "sell"
            order = self.client.submit_order(symbol, side, qty=qty, reason=thesis[:200])
            order_dict = {"id": order.id, "status": order.status, "filled_price": order.filled_price, "qty": order.qty}

        return CouncilDecision(symbol=symbol, action=action, qty=qty if action!="hold" else 0, votes=[v.to_dict() for v in votes], consensus=round(consensus,3), thesis=thesis, order=order_dict, mode="mock" if self.client.is_mock() else "paper")

    def scan(self, symbols: list[str], execute: bool = False) -> list[CouncilDecision]:
        return [self.debate(s, execute=execute) for s in symbols]
