# backend/app/main.py
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.metrics import TimingMiddleware
from app.core import firebase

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
from dotenv import load_dotenv
load_dotenv()

app = FastAPI(title="PressBot API")

# ✅ Middleware (après création de app)
app.add_middleware(TimingMiddleware)

# ✅ CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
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

FETCH_ON_STARTUP = os.getenv("FETCH_ON_STARTUP", "1") == "1"

@app.on_event("startup")
async def fetch_on_startup():
    if not FETCH_ON_STARTUP:
        print("⏭️  FETCH_ON_STARTUP=0 → on saute le fetch/save Firebase.")
        return

    print("📡 Fetching RSS news on startup...")
    articles, preprocessed = rss_service.fetch_rss(preprocess=True)
    print(f"✅ Collected {len(articles)} articles | Preprocessed: {len(preprocessed)}")

    try:
        print("🗂️  Saving to Firestore...")
        if articles:
            firebase.save_articles_to_firebase("rss_news", articles)
        if preprocessed:
            firebase.save_articles_to_firebase("preprocessed_news", preprocessed)
        print("✅ Startup news fetch complete!")
    except Exception as e:
        print(f"⚠️  Firestore save skipped (reason: {e}) - continuing startup.")

@app.get("/")
def root():
    return {"message": "🚀 PressBot API with Firebase is running!"}

@app.get("/health")
def health():
    return {"status": "ok"}
