import requests
from app.models.article import Article

NEWSAPI_KEY = "ecea2f396eea4fb2b277afd93fd3970f"
NEWSAPI_URL = "https://newsapi.org/v2/everything"

def fetch_newsapi_global(query="*", language="ar", page_size=30):
    params = {
        "apiKey": NEWSAPI_KEY,
        "q": query,
        "language": language,
        "sortBy": "publishedAt",
        "pageSize": page_size
    }
    response = requests.get(NEWSAPI_URL, params=params)
    data = response.json()
    articles = []
    if data.get("status") == "ok":
        for a in data["articles"]:
            article = Article(
                source=a["source"]["name"],
                title=a["title"],
                link=a["url"],
                published=a.get("publishedAt"),
                summary=a.get("description")
            )
            articles.append(article.dict())
    return articles
