# app/routes/rss_routes.py
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from app.services import rss_service

router = APIRouter(prefix="/rss", tags=["rss"])

@router.get("")
def get_rss():
    """
    Renvoie les articles RSS agrégés. Ne sauvegarde rien.
    En cas d'erreur réseau/parsing, renvoie un JSON vide au lieu d'un 500.
    """
    try:
        articles, _ = rss_service.fetch_rss(preprocess=False)  # (articles, preprocessed)
        # Le frontend attend { articles: [...] } puis fait .flat()
        return {"articles": articles}
    except Exception as e:
        # Pas de 500: on renvoie une réponse OK avec info d'erreur
        return JSONResponse(
            status_code=200,
            content={"articles": [], "error": f"rss_fetch_failed: {type(e).__name__}: {e}"}
        )
