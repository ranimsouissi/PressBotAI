# backend/app/services/rss_service.py
import feedparser
from app.models.article import Article
from app.services.preprocessing_service import NewsPreprocessor

# RSS sources - Enhanced with Sports, Science, Health, Technology, Business, Finance, Entertainment, Climate
RSS_FEEDS = {
    # ==================== WORLD NEWS ====================
    # English sources
    "BBC World": "http://feeds.bbci.co.uk/news/world/rss.xml",
    "CNN Top Stories": "http://rss.cnn.com/rss/edition.rss",
    "The Guardian World": "https://www.theguardian.com/world/rss",
    
    # Arabic sources
    "Al Jazeera": "https://www.aljazeera.com/xml/rss/all.xml",
    "BBC Arabic": "http://feeds.bbci.co.uk/arabic/rss.xml",
    
    # French sources
    "France24 FR": "https://www.france24.com/fr/rss",
    "Le Monde": "https://www.lemonde.fr/rss/une.xml",

    # ==================== SPORTS ====================
    "BBC Sport": "https://feeds.bbci.co.uk/sport/rss.xml",
    
    # ==================== TECHNOLOGY ====================
    "TechCrunch": "https://techcrunch.com/feed/",
    # ==================== SCIENCE ====================
    "Science Daily": "https://www.sciencedaily.com/rss/all.xml",
   "Sciences et Avenir FR": "https://www.sciencesetavenir.fr/rss.xml",
    
    # ==================== HEALTH ====================
    "Santé Magazine FR": "https://www.santemagazine.fr/rss.xml",
    
    # ==================== BUSINESS ====================
    "Forbes": "https://www.forbes.com/business/feed/",
    "Business Insider": "https://www.businessinsider.com/rss",    
    # ==================== FINANCE ====================
    "Yahoo Finance": "https://finance.yahoo.com/news/rssindex",
    
    # ==================== ENTERTAINMENT ====================
    "Variety": "https://variety.com/feed/",
    "Hollywood Reporter": "https://www.hollywoodreporter.com/feed/",
    
    # ==================== CLIMATE ====================
    "The Guardian Climate": "https://www.theguardian.com/environment/climate-crisis/rss",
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
                if "FR" in source or any(fr_src in source for fr_src in ["Le Monde", "RFI", "Libération", "Le Figaro", "France Info", "20 Minutes", "Courrier", "L'Équipe", "RMC Sport", "Numerama", "Sciences et Avenir", "Santé Magazine", "Les Échos", "Investir", "Première", "Reporterre"]):
                    article_dict["language"] = "fr"
                elif "Arabic" in source or "العربية" in source or source in ["Al Jazeera Arabic", "BBC Arabic"]:
                    article_dict["language"] = "ar"
                else:
                    article_dict["language"] = "en"
                
                # Add category based on source name
                if any(sport in source for sport in ["Sport", "ESPN", "Sky Sports", "L'Équipe", "RMC Sport"]):
                    article_dict["category"] = "sports"
                elif any(tech in source for tech in ["Tech", "Verge", "Wired", "Ars Technica", "ZDNet", "Numerama"]):
                    article_dict["category"] = "technology"
                elif any(sci in source for sci in ["Science", "Phys", "Space", "Sciences et Avenir"]):
                    article_dict["category"] = "science"
                elif any(health in source for health in ["Medical", "Health", "WebMD", "Santé Magazine"]):
                    article_dict["category"] = "health"
                elif any(biz in source for biz in ["Forbes", "Business", "CNBC", "Les Échos"]):
                    article_dict["category"] = "business"
                elif any(fin in source for fin in ["Market", "Finance", "Investir"]):
                    article_dict["category"] = "finance"
                elif any(ent in source for ent in ["Variety", "Hollywood", "Rolling Stone", "Première"]):
                    article_dict["category"] = "entertainment"
                elif any(climate in source for climate in ["Climate", "Carbon", "Reporterre"]):
                    article_dict["category"] = "climate"
                else:
                    article_dict["category"] = "world"
                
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
    category_counts = {}
    for article in articles:
        lang = article.get("language", "unknown")
        lang_counts[lang] = lang_counts.get(lang, 0) + 1
        
        cat = article.get("category", "unknown")
        category_counts[cat] = category_counts.get(cat, 0) + 1
    
    print(f"📊 Language distribution: {lang_counts}")
    print(f"📊 Category distribution: {category_counts}")
    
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