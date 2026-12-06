import feedparser

def skill_scan_breaking_news(limit: int = 8) -> list:
    """Fetches real-time Indian market headlines affecting Nifty 50, Sensex & Bankex."""
    rss_feeds = [
        "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "https://www.livemint.com/rss/markets"
    ]
    headlines = []
    for url in rss_feeds:
        try:
            parsed = feedparser.parse(url)
            for entry in parsed.entries[:limit]:
                title = entry.get("title", "").strip()
                if title and title not in headlines:
                    headlines.append(title)
        except Exception:
            continue
    return headlines[:limit]
