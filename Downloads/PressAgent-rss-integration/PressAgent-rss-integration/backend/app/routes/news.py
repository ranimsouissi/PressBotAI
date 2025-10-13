from fastapi import APIRouter
from app.services.rss_collector import collect_news

router = APIRouter()

@router.get("/news")
def get_news():
    articles = collect_news(limit=10)
    return {"articles": articles}
