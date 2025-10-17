from fastapi import APIRouter
from typing import List
from app.services.newsapi_service import fetch_newsapi_global
from app.core.firebase import save_articles_to_firebase
from app.models.article import Article

router = APIRouter()

@router.get("/newsapi", response_model=List[Article])
def get_newsapi(query: str = "*", language: str = "ar"):
    articles = fetch_newsapi_global(query, language)
    save_articles_to_firebase("newsapi_news", articles)
    return articles
