"""LLM helper: tries Anthropic -> OpenAI -> Ollama -> deterministic mock."""
import os, json, hashlib

PROMPT_VERSION = "council-v1"

def _mock_llm(prompt: str, system: str = "") -> str:
    """Deterministic mock that still produces varied reasoning based on prompt hash."""
    h = int(hashlib.md5(prompt.encode()).hexdigest()[:8], 16)
    # produce structured JSON expected by agents
    signals = ["bullish", "bearish", "neutral"]
    signal = signals[h % 3]
    confidence = 0.55 + (h % 40) / 100  # 0.55-0.94
    reasons = [
        "momentum divergence and volume confirmation",
        "mean-reversion near support with RSI recovery",
        "earnings sentiment tailwind and sector rotation",
        "overbought conditions with weakening breadth",
        "breakout above 20-day MA with follow-through",
    ]
    reason = reasons[h % len(reasons)]
    return json.dumps({"signal": signal, "confidence": round(confidence,2), "reason": reason, "key_levels": {"support": 95, "resistance": 105}})

def call_llm(prompt: str, system: str = "", model: str = None, temperature: float = 0.7) -> str:
    model = model or os.getenv("COUNCIL_MODEL", "mock")
    # 1. Anthropic
    if os.getenv("ANTHROPIC_API_KEY"):
        try:
            import anthropic
            client = anthropic.Anthropic()
            r = client.messages.create(model="claude-3-5-haiku-20241022", max_tokens=800, system=system, messages=[{"role":"user","content": prompt}])
            return r.content[0].text
        except Exception: pass
    # 2. OpenAI
    if os.getenv("OPENAI_API_KEY"):
        try:
            from openai import OpenAI
            client = OpenAI()
            m = model if "gpt" in model else "gpt-4o-mini"
            r = client.chat.completions.create(model=m, messages=[{"role":"system","content": system},{"role":"user","content": prompt}], temperature=temperature, max_tokens=800)
            return r.choices[0].message.content
        except Exception: pass
    # 3. Ollama local
    ollama_url = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    try:
        import httpx
        # quick probe
        resp = httpx.post(f"{ollama_url}/api/generate", json={"model": "qwen3:4b", "prompt": system + "\n\n" + prompt, "stream": False}, timeout=12)
        if resp.status_code == 200:
            return resp.json().get("response", "")
    except Exception: pass
    # 4. mock
    return _mock_llm(prompt, system)
