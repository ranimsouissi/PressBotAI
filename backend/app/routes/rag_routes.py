from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import List, Dict, Optional
import time
from datetime import datetime

from app.services.rag_pipeline import RAGPipeline
from app.services.sync_service import get_sync_service

router = APIRouter(prefix="/rag", tags=["rag"])

# ---------------------------
# Schemas
# ---------------------------
class SyncReq(BaseModel):
    force: bool = False

class SyncResp(BaseModel):
    status: str
    new_articles: int
    new_chunks: int
    elapsed_seconds: float
    last_sync: Optional[str] = None

class QueryReq(BaseModel):
    question: str
    top_k: int = 5

class QueryResp(BaseModel):
    answer: str
    sources: List[Dict]
    confidence: Optional[str] = None

# ---------------------------
# Initialize RAG pipeline
# ---------------------------
rag_pipeline = RAGPipeline(top_k=5)

# ---------------------------
# Endpoints
# ---------------------------
@router.post("/sync", response_model=SyncResp)
async def sync_chroma(req: SyncReq = SyncReq()):
    """Manually trigger Chroma sync with Firestore."""
    print("🚀 Manual sync triggered")
    try:
        sync_service = get_sync_service()
        stats = sync_service.sync()
        return SyncResp(
            status=stats["status"],
            new_articles=stats["new_articles"],
            new_chunks=stats["new_chunks"],
            elapsed_seconds=stats["elapsed_seconds"],
            last_sync=stats.get("last_sync")
        )
    except Exception as e:
        print(f"❌ Sync failed: {e}")
        raise HTTPException(status_code=500, detail=f"Sync failed: {str(e)}")

@router.post("/query", response_model=QueryResp)
async def rag_query(req: QueryReq, background_tasks: BackgroundTasks):
    """Pure RAG query using RAGPipeline."""
    if not req.question.strip():
        return QueryResp(answer="Please provide a question.", sources=[], confidence="low")

    start_time = time.time()
    try:
        result = rag_pipeline.query(req.question)
        confidence = "high" if len(result.get("sources", [])) >= 3 else "medium"
        elapsed = time.time() - start_time
        print(f"⏱ Query completed in {elapsed:.2f}s | Sources used: {len(result.get('sources', []))}")
        return QueryResp(answer=result.get("answer", ""), sources=result.get("sources", []), confidence=confidence)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return QueryResp(answer="An error occurred while processing your query.", sources=[], confidence="error")

@router.get("/health")
async def health_check():
    """Check RAG system health and stats."""
    try:
        sync_service = get_sync_service()
        stats = sync_service.get_vectorstore_stats()
        return {
            "status": "healthy",
            "vectorstore": stats,
            "last_sync": sync_service.get_last_sync_time().isoformat(),
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }

@router.get("/stats")
async def get_stats():
    """Get detailed RAG system statistics."""
    try:
        sync_service = get_sync_service()
        return {
            "vectorstore": sync_service.get_vectorstore_stats(),
            "last_sync": sync_service.get_last_sync_time().isoformat(),
            "sync_interval": "30 minutes",
            "embedding_model": "nomic-embed-text",
            "llm_model": "qwen2.5:3b-instruct"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
@router.post("/refresh-news")
async def refresh_news(background_tasks: BackgroundTasks):
    """Force fetch latest news from RSS feeds and sync to vector store"""
    try:
        # Import your RSS scraper
        from app.services.rss_service import scrape_all_sources  # 👈 Adjust import path if needed
        
        # Scrape in background to avoid timeout
        background_tasks.add_task(scrape_all_sources)
        
        return {
            "status": "started", 
            "message": "News refresh started in background",
            "timestamp": datetime.utcnow().isoformat()
        }
    except ImportError:
        raise HTTPException(
            status_code=500, 
            detail="RSS service not found. Check your import path."
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Refresh failed: {str(e)}")