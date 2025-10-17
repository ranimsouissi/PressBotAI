# backend/app/services/rss_service.py
import feedparser
from app.models.article import Article
from app.services.preprocessing_service import NewsPreprocessor

# RSS sources - Enhanced with more French sources
RSS_FEEDS = {
    # English sources
    "BBC World": "http://feeds.bbci.co.uk/news/world/rss.xml",
    "CNN Top Stories": "http://rss.cnn.com/rss/edition.rss",
    "The Guardian World": "https://www.theguardian.com/world/rss",
    "Reuters World": "https://www.reutersagency.com/feed/?taxonomy=best-topics&post_type=best",
    
    # Arabic sources
    "Al Jazeera": "https://www.aljazeera.com/xml/rss/all.xml",
    "Al Jazeera Arabic": "https://www.aljazeera.net/xml/rss/all.xml",
    "BBC Arabic": "http://feeds.bbci.co.uk/arabic/rss.xml",
    
    # French sources
    "France24 FR": "https://www.france24.com/fr/rss",
    "Le Monde": "https://www.lemonde.fr/rss/une.xml",
    "RFI": "https://www.rfi.fr/fr/rss",
    "Libération": "https://www.liberation.fr/arc/outboundfeeds/rss-all/?outputType=xml",
    "Le Figaro": "https://www.lefigaro.fr/rss/figaro_actualites.xml",
    "France Info": "https://www.francetvinfo.fr/titres.rss",
    "20 Minutes": "https://www.20minutes.fr/feeds/rss-une.xml",
    "Courrier International": "https://www.courrierinternational.com/feed/all/rss.xml"
}

preprocessor = NewsPreprocessor()

def fetch_rss(preprocess: bool = True):
    """
    Fetch RSS articles. If preprocess=True, clean and tokenize before returning.
    Returns: (articles, preprocessed_articles)
    """
    articles = []
    preprocessed_articles = []

    for source, url in RSS_FEEDS.items():
        try:
            print(f"📡 Fetching {source}...")
            feed = feedparser.parse(url)

            # Check if feed was parsed successfully
            if not feed.entries:
                print(f"⚠️  No entries found for {source}")
                continue

            for entry in feed.entries:
                # Get published date with fallback
                published = entry.get("published") or entry.get("updated") or None
                
                article = Article(
                    source=source,
                    title=entry.title,
                    link=entry.link,
                    published=published,
                    summary=entry.get("summary") or entry.get("description", None)
                )
                article_dict = article.dict()
                
                # Add language hint based on source
                if "FR" in source or any(fr_src in source for fr_src in ["Le Monde", "RFI", "Libération", "Le Figaro", "France Info", "20 Minutes", "Courrier"]):
                    article_dict["language"] = "fr"
                elif "Arabic" in source or "العربية" in source or source in ["Al Jazeera Arabic", "BBC Arabic"]:
                    article_dict["language"] = "ar"
                else:
                    article_dict["language"] = "en"
                
                articles.append(article_dict)

                # 🔹 Preprocess text if requested
                if preprocess:
                    full_text = f"{entry.title} {entry.get('summary', '') or entry.get('description', '')}"
                    processed = preprocessor.preprocess(full_text)

                    preprocessed_article = {
                        **article_dict,
                        "processed_text": processed["final_text"],
                        "tokens": processed["tokens"]
                    }
                    preprocessed_articles.append(preprocessed_article)

        except Exception as e:
            print(f"❌ Error fetching {source}: {str(e)}")
            continue

    print(f"✅ Collected {len(articles)} articles | Preprocessed: {len(preprocessed_articles)}")
    
    # Print language distribution
    lang_counts = {}
    for article in articles:
        lang = article.get("language", "unknown")
        lang_counts[lang] = lang_counts.get(lang, 0) + 1
    
    print(f"📊 Language distribution: {lang_counts}")
    
    return articles, preprocessed_articles


# Optional: Function to test individual feeds
def test_feed(source_name: str):
    """Test a specific RSS feed"""
    if source_name not in RSS_FEEDS:
        print(f"❌ Source '{source_name}' not found")
        return
    
    url = RSS_FEEDS[source_name]
    print(f"🧪 Testing {source_name}: {url}")
    
    feed = feedparser.parse(url)
    print(f"   Entries found: {len(feed.entries)}")
    
    if feed.entries:
        entry = feed.entries[0]
        print(f"   Sample title: {entry.title}")
        print(f"   Link: {entry.link}")
    
    return feed