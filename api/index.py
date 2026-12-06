import os
import sys
import json
from datetime import datetime
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from google import genai

# Ensure imports work both on Vercel and in local/GitHub Action scripts
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CURRENT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from api.skills.groww_data_skill import skill_fetch_market_data, INDEX_CONFIG
from api.skills.news_sentiment_skill import skill_scan_breaking_news
from api.skills.option_sim_skill import skill_simulate_strategies, skill_predict_selected_strike

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class ChatRequest(BaseModel):
    message: str
    context: dict = {}

def ask_gemini(prompt: str) -> str:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        return "Add GEMINI_API_KEY in Vercel/GitHub Secrets to unlock live Gemini AI analysis."
    try:
        client = genai.Client(api_key=gemini_key)
        resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
        return (resp.text or "").strip()
    except Exception as e:
        return f"Gemini AI temporarily unavailable: {str(e)}"

@app.get("/api/simulate")
def run_full_agent(index: str = "NIFTY", capital: float = 50000):
    market = skill_fetch_market_data(index_name=index)
    news_data = skill_scan_breaking_news(limit=6)
    ranked = skill_simulate_strategies(market=market, capital=capital)

    prompt = f"""
    You are an Indian NSE/BSE F&O Quantitative & Macro Risk Analyst.
    Index: {market['index']} | Spot: {market['spot']} | IV: {market['iv']}% | PCR: {market['pcr']}
    Live News Data Points: {json.dumps(news_data['data_points'])}
    Headlines: {json.dumps(news_data['headlines'][:4])}
    Top Simulated Setups (Post-Tax): {json.dumps(ranked[:3])}

    Give a crisp 4-bullet mobile morning plan (under 125 words):
    1. Live News & Macro Data Impact on {market['index']} (breakout vs IV crush).
    2. Best Strategy Pick & Why given today's news data points.
    3. Chart Entry, Target & Stop-Loss discipline.
    4. Key Event / Volatility Trap Warning.
    """
    ai_plan = ask_gemini(prompt)
    top = ranked[0]

    return {
        "timestamp": datetime.now().strftime("%d %b %Y, %H:%M:%S IST"),
        "mode": market["mode"],
        "index": market["index"],
        "spot": market["spot"],
        "lot_size": market["lot_size"],
        "atr": market["atr"],
        "dte": market["dte"],
        "candles": market["candles"],
        "chart_signal": top["chart_levels"],
        "top_pick": top,
        "all_strategies": ranked,
        "option_chain_rows": market["chain_rows"],
        "news_data_points": news_data["data_points"],
        "headlines": news_data["headlines"],
        "ai_copilot_plan": ai_plan
    }

@app.get("/api/predict-strike")
def predict_option_strike(index: str = "NIFTY", strike: float = 25650, opt_type: str = "CE", ltp: float = 115.0, iv: float = 14.5, spot: float = 25650.0):
    cfg = INDEX_CONFIG.get(index.upper(), INDEX_CONFIG["NIFTY"])
    news_data = skill_scan_breaking_news(limit=5)
    prediction = skill_predict_selected_strike(
        index_name=index.upper(), spot=spot, strike=strike, opt_type=opt_type,
        ltp=ltp, iv=iv, lot=cfg["lot"], atr=round(cfg["step"] * 0.9, 1)
    )

    prompt = f"""
    A trader selected this exact option contract from the Option Chain:
    {json.dumps(prediction)}
    Current Live Market News Data Points: {json.dumps(news_data['data_points'])}
    Latest Headlines: {json.dumps(news_data['headlines'][:3])}

    Give a razor-sharp 4-bullet prediction (under 110 words) for THIS specific option contract:
    1. What happens if the market moves in favor (Target scenario).
    2. What happens if market goes sideways for 2 hours (Theta decay impact of ₹{prediction['daily_theta_loss_rs']}/day).
    3. News / IV Crush Risk (loss of ₹{prediction['iv_crush_2pct_loss_rs']} if IV drops 2% after news).
    4. Clear Verdict: Good setup or risky trap?
    """
    ai_verdict = ask_gemini(prompt)
    prediction["ai_verdict"] = ai_verdict
    return prediction

@app.post("/api/chat")
def chat_with_copilot(req: ChatRequest):
    prompt = f"""
    You are a helpful, disciplined Indian F&O AI Trading Mentor inside a paper-trading app.
    Live Dashboard Context: {json.dumps(req.context)}
    User Question: {req.message}

    Answer clearly in plain English (under 110 words). Reference exact numbers from the context (spot price, selected strike, news data points, or virtual paper wallet balance) and remind the user to respect stop-losses.
    """
    return {"reply": ask_gemini(prompt)}
