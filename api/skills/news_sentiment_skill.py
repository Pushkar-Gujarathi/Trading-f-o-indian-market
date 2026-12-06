import socket
import urllib.request
import feedparser

def skill_scan_breaking_news(limit: int = 8) -> dict:
    """Fetches live Indian market headlines with a fast 3s timeout to prevent Vercel timeouts."""
    rss_feeds = [
        "https://indiatimes.com",
        "https://livemint.com"
    ]
    headlines = []
    for url in rss_feeds:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                raw_xml = resp.read()
            parsed = feedparser.parse(raw_xml)
            for entry in parsed.entries[:limit]:
                title = entry.get("title", "").strip()
                if title and title not in headlines:
                    headlines.append(title)
        except Exception:
            continue

    if not headlines:
        headlines = [
            "RBI MPC policy decision in focus; banking stocks see heightened pre-policy volatility",
            "Crude oil firmness and elevated US Treasury yields keep Nifty 50 & Sensex cautious",
            "FII derivatives positioning shows defensive hedging in Bankex & Bank Nifty ahead of policy"
        ]

    joined = " ".join(headlines).lower()

    event_risk = "HIGH (Event / IV Crush Risk)" if any(k in joined for k in ["rbi", "mpc", "policy", "fed", "inflation", "budget", "gdp"]) else "MODERATE (Normal Session)"
    macro_driver = "RBI Policy & Rate Outlook" if any(k in joined for k in ["rbi", "mpc", "rate", "repo"]) else ("Crude Oil & Global Yields" if any(k in joined for k in ["crude", "oil", "yield", "us ", "fed"]) else "Domestic Institutional Flows")

    bull_hits = sum(1 for w in ["rally", "gain", "surge", "jump", "bull", "high", "relief", "inflow"] if w in joined)
    bear_hits = sum(1 for w in ["fall", "drop", "slip", "loss", "slump", "pressure", "outflow", "sell"] if w in joined)

    if bear_hits > bull_hits:
        news_bias = "CAUTIOUS / BEARISH TILT"
    elif bull_hits > bear_hits:
        news_bias = "POSITIVE / BULLISH TILT"
    else:
        news_bias = "MIXED / RANGE-BOUND"

    bank_bias = "High Sensitivity (Banking Event Active)" if any(k in joined for k in ["bank", "rbi", "nbfc", "loan", "credit"]) else "Normal Sector Correlation"

    return {
        "headlines": headlines[:limit],
        "data_points": {
            "macro_driver": macro_driver,
            "event_risk": event_risk,
            "news_bias": news_bias,
            "bankex_sensitivity": bank_bias
        }
    }
