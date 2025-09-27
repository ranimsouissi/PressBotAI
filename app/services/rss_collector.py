import os
import feedparser
import json
from datetime import datetime

# Liste des flux RSS
rss_feeds = {
    "BBC": "http://feeds.bbci.co.uk/news/rss.xml",
    "Al Jazeera": "https://www.aljazeera.com/xml/rss/all.xml",
    "France24": "https://www.france24.com/fr/rss",
    "Le Monde": "https://www.lemonde.fr/rss/une.xml"
}

def collect_news(limit=10):
    all_articles = []

    # Create folder if it doesn't exist
    os.makedirs("data", exist_ok=True)

    for source, url in rss_feeds.items():
        print(f"📡 Lecture du flux : {source}")
        feed = feedparser.parse(url)
        for entry in feed.entries[:limit]:
            article = {
                "source": source,
                "title": entry.title,
                "link": entry.link,
                "summary": entry.get("summary", ""),
                "published": entry.get("published", str(datetime.now()))
            }
            all_articles.append(article)

    # Save locally
    with open("data/articles.json", "w", encoding="utf-8") as f:
        json.dump(all_articles, f, ensure_ascii=False, indent=4)

    return all_articles
