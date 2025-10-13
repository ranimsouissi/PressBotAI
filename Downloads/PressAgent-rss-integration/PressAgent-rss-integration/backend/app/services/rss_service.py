# backend/app/services/rss_service.py
import feedparser
from app.models.article import Article
from app.services.preprocessing_service import NewsPreprocessor

# RSS sources
RSS_FEEDS = {
    "BBC World": "http://feeds.bbci.co.uk/news/world/rss.xml",
    "CNN Top Stories": "http://rss.cnn.com/rss/edition.rss",
    "Al Jazeera": "https://www.aljazeera.com/xml/rss/all.xml",
    "Al Jazeera (AR)": "https://www.aljazeera.net/aljazeera/ar/arabic/all/rss.xml",
    "The Guardian World": "https://www.theguardian.com/world/rss",
    "France24 World": "https://www.france24.com/en/rss",
    "France24 World (FR)": "https://www.france24.com/fr/rss"
}

preprocessor = NewsPreprocessor()

def fetch_rss(preprocess: bool = True):
    """
    Fetch RSS articles. If preprocess=True, clean and tokenize before returning.
    """
    articles = []
    preprocessed_articles = []

    for source, url in RSS_FEEDS.items():
        print(f"📡 Fetching {source}...")
        feed = feedparser.parse(url)

        for entry in feed.entries:
            article = Article(
                source=source,
                title=entry.title,
                link=entry.link,
                published=entry.get("published", None),
                summary=entry.get("summary", None)
            )
            article_dict = article.dict()
            articles.append(article_dict)

            # 🔹 Preprocess text if requested
            if preprocess:
                full_text = f"{entry.title} {entry.get('summary', '')}"
                processed = preprocessor.preprocess(full_text)

                preprocessed_article = {
                    **article_dict,
                    "processed_text": processed["final_text"],
                    "tokens": processed["tokens"]
                }
                preprocessed_articles.append(preprocessed_article)

    print(f"✅ Collected {len(articles)} articles | Preprocessed: {len(preprocessed_articles)}")
    return articles, preprocessed_articles
