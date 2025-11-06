# backend/app/main.py
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from fastapi.responses import FileResponse
from pathlib import Path
from fastapi.responses import FileResponse
from app.core.metrics import TimingMiddleware
from app.core import firebase
from fastapi import FastAPI, HTTPException
# 🚦 routers
from app.routes import (
    rss_routes,
    newsapi_routes,
    user_routes,
    preprocess_routes,
    rag_routes,
    reco_routes,
    metrics_routes,
)
from app.routes import interaction_routes  # ✅ interactions (like/save/view)
from app.routes import comments_routes     # ✅ comments (create/list/delete + counts)
from app.routes import profile_routes      # ✅ profile (saved/likes/comments lists)
from app.routes import auth_routes
from app.services import rss_service
from app.services.scheduler import start_sync_scheduler, get_scheduler  # ✅ NEW: RAG scheduler

from dotenv import load_dotenv
load_dotenv()

FETCH_ON_STARTUP = os.getenv("FETCH_ON_STARTUP", "1") == "1"


# ✅ Lifespan context manager for startup/shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Handle startup and shutdown events.
    Starts RSS fetch and RAG sync scheduler on startup.
    """
    print("=" * 60)
    print("🚀 Starting PressBot API...")
    print("=" * 60)
    
    # 1. Fetch RSS on startup (existing logic)
    if FETCH_ON_STARTUP:
        print("\n📡 Fetching RSS news on startup...")
        try:
            articles, preprocessed = rss_service.fetch_rss(preprocess=True)
            print(f"✅ Collected {len(articles)} articles | Preprocessed: {len(preprocessed)}")
            
            if articles:
                firebase.save_articles_to_firebase("rss_news", articles)
            if preprocessed:
                firebase.save_articles_to_firebase("preprocessed_news", preprocessed)
            print("✅ Startup news fetch complete!\n")
        except Exception as e:
            print(f"⚠️ RSS fetch failed: {e} - continuing startup anyway\n")
    else:
        print("⏭️  FETCH_ON_STARTUP=0 → skipping RSS fetch.\n")
    
    # 2. Start RAG sync scheduler (NEW)
    print("🔄 Starting RAG sync scheduler...")
    try:
        start_sync_scheduler()
        print("✅ RAG scheduler started (syncs every 30 minutes)\n")
    except Exception as e:
        print(f"⚠️ RAG scheduler failed to start: {e}\n")
    
    print("=" * 60)
    print("✅ PressBot API ready!")
    print("=" * 60)
    
    yield  # App is running
    
    # Shutdown
    print("\n🛑 Shutting down PressBot API...")
    try:
        scheduler = get_scheduler()
        scheduler.stop()
        print("✅ RAG scheduler stopped")
    except Exception as e:
        print(f"⚠️ Scheduler shutdown issue: {e}")
    print("👋 Goodbye!\n")


# Create FastAPI app with lifespan
app = FastAPI(
    title="PressBot API",
    description="News aggregation and RAG chatbot with automated synchronization",
    version="2.0.0",
    lifespan=lifespan
)

# ✅ Middleware
app.add_middleware(TimingMiddleware)

# ✅ CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ✅ Routes
app.include_router(rss_routes.router)
app.include_router(newsapi_routes.router)
app.include_router(user_routes.router)
app.include_router(preprocess_routes.router)
app.include_router(rag_routes.router)
app.include_router(reco_routes.router)
app.include_router(metrics_routes.router)
app.include_router(interaction_routes.router)  # ← important
app.include_router(comments_routes.router)     # ← important
app.include_router(profile_routes.router)      # ← important
app.include_router(auth_routes.router)


@app.get("/")
def root():
    return {
        "message": "🚀 PressBot API with Firebase & RAG is running!",
        "version": "2.0.0",
        "features": [
            "RSS news aggregation",
            "Automated RAG synchronization (every 30 min)",
            "Semantic search with Chroma",
            "User interactions & comments",
            "Multilingual support (EN/FR)"
        ]
    }


@app.get("/health")
def health():
    return {"status": "ok", "service": "pressbot-api"}
# Serve la vidéo directement
@app.get("/weekly_recap_{date}.mp4")
async def get_weekly_recap(date: str):
    path = Path(f"weekly_recap_{date}.mp4")
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Video not found at {path}")
    return FileResponse(path)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)