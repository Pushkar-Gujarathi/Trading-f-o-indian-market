import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from google import genai

from api.skills.groww_data_skill import skill_fetch_market_data
from api.skills.news_sentiment_skill import skill_scan_breaking_news
from api.skills.option_sim_skill import skill_simulate_strategies

IST = ZoneInfo("Asia/Kolkata")

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"])


def run_gemini_copilot(market: dict, headlines: list, ranked_strategies: list) -> str:
    gemini_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not gemini_key:
        return "Add GEMINI_API_KEY in Vercel/GitHub Secrets to unlock AI News & Risk Co-Pilot."

    try:
        client = genai.Client(api_key=gemini_key)
        prompt = f"""
You are an Indian NSE/BSE F&O Quantitative & Macro Risk Analyst.
Index: {market['index']} | Spot: {market['spot']} | IV: {market['iv']}% | PCR: {market['pcr']}
Top Simulated Setups (Post-Tax): {json.dumps(ranked_strategies[:3])}
Breaking News Headlines: {json.dumps(headlines)}

Write a concise 4-bullet mobile morning plan (max 125 words):
1. News & Macro Impact: How today's headlines affect {market['index']} (breakout vs IV crush).
2. Best Option Plan & Why: Pick the safest simulated strategy for today's conditions.
3. Exact Chart Entry, Target & Stop-Loss discipline (spot reference levels).
4. Event / Expiry Trap Warning: When to stay in cash.
"""
        resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
        return (resp.text or "").strip()
    except Exception as e:
        return f"Gemini AI Co-Pilot unavailable: {str(e)}"


@app.get("/api/simulate")
def run_full_agent(index: str = "NIFTY", capital: float = 50000):
    market = skill_fetch_market_data(index_name=index)
    headlines = skill_scan_breaking_news(limit=6)
    ranked = skill_simulate_strategies(market=market, capital=capital)
    ai_plan = run_gemini_copilot(market=market, headlines=headlines, ranked_strategies=ranked)

    top = ranked[0]
    now_ist = datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST")
    return {
        "timestamp": now_ist,
        "mode": market["mode"],
        "index": market["index"],
        "spot": market["spot"],
        "candles": market["candles"],
        "chart_signal": top["chart_levels"],
        "top_pick": top,
        "all_strategies": ranked,
        "option_chain_rows": market["chain_rows"],
        "headlines": headlines,
        "ai_copilot_plan": ai_plan,
    }
