# app/routes/metrics_routes.py
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from app.core import firebase
from datetime import datetime
from google.api_core.exceptions import ResourceExhausted, RetryError
import time

router = APIRouter(prefix="/metrics", tags=["metrics"])

# In-memory buffer for batching (prevents quota exhaustion)
impression_buffer = []
click_buffer = []
BATCH_SIZE = 50  # Flush after 50 items


class ImpressionReq(BaseModel):
    uid: Optional[str] = None
    surface: str = "for_you"
    items: List[str]
    ts: Optional[str] = None


class ClickReq(BaseModel):
    uid: Optional[str] = None
    surface: str = "for_you"
    url: str
    ts: Optional[str] = None


def safe_firestore_write(collection: str, doc: dict, max_retries: int = 2):
    """
    Write to Firestore with quota-aware retry logic.
    Returns True on success, False on failure.
    """
    db = firebase.db
    
    for attempt in range(max_retries):
        try:
            db.collection(collection).add(doc)
            return True
        except (ResourceExhausted, RetryError) as e:
            if "Quota exceeded" in str(e):
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt  # Exponential backoff: 1s, 2s
                    print(f"⚠️ Firestore quota exceeded (attempt {attempt+1}/{max_retries}), waiting {wait_time}s...")
                    time.sleep(wait_time)
                else:
                    print(f"❌ Firestore quota exhausted after {max_retries} attempts, skipping write")
                    return False
            else:
                print(f"⚠️ Firestore write error: {e}")
                return False
        except Exception as e:
            print(f"⚠️ Unexpected Firestore error: {e}")
            return False
    
    return False


def flush_buffers():
    """
    Flush buffered impressions and clicks to Firestore in batches.
    This reduces write operations and prevents quota exhaustion.
    """
    global impression_buffer, click_buffer
    
    db = firebase.db
    total_written = 0
    
    # Flush impressions
    if impression_buffer:
        try:
            batch = db.batch()
            for doc_data in impression_buffer[:BATCH_SIZE]:
                doc_ref = db.collection("interactions").document()
                batch.set(doc_ref, doc_data)
            
            batch.commit()
            count = min(len(impression_buffer), BATCH_SIZE)
            impression_buffer = impression_buffer[BATCH_SIZE:]
            total_written += count
            print(f"✅ Flushed {count} impressions to Firestore")
        except (ResourceExhausted, RetryError):
            print("⚠️ Quota exceeded during impression flush, keeping buffer")
        except Exception as e:
            print(f"⚠️ Impression flush failed: {e}")
    
    # Flush clicks
    if click_buffer:
        try:
            batch = db.batch()
            for doc_data in click_buffer[:BATCH_SIZE]:
                doc_ref = db.collection("interactions").document()
                batch.set(doc_ref, doc_data)
            
            batch.commit()
            count = min(len(click_buffer), BATCH_SIZE)
            click_buffer = click_buffer[BATCH_SIZE:]
            total_written += count
            print(f"✅ Flushed {count} clicks to Firestore")
        except (ResourceExhausted, RetryError):
            print("⚠️ Quota exceeded during click flush, keeping buffer")
        except Exception as e:
            print(f"⚠️ Click flush failed: {e}")
    
    return total_written


@router.post("/impression")
def log_impression(req: ImpressionReq):
    """
    Log impression with batching to prevent quota exhaustion.
    Buffers in memory and flushes periodically.
    """
    doc = {
        "type": "impression",
        "surface": req.surface,
        "items": req.items,
        "uid": req.uid,
        "timestamp": req.ts or datetime.utcnow().isoformat()
    }
    
    # Add to buffer
    impression_buffer.append(doc)
    
    # Auto-flush if buffer is full
    if len(impression_buffer) >= BATCH_SIZE:
        flushed = flush_buffers()
        return {"ok": True, "buffered": True, "flushed": flushed}
    
    return {"ok": True, "buffered": True, "buffer_size": len(impression_buffer)}


@router.post("/click")
def log_click(req: ClickReq):
    """
    Log click with batching to prevent quota exhaustion.
    Buffers in memory and flushes periodically.
    """
    doc = {
        "type": "reco_click",
        "surface": req.surface,
        "article_id": req.url,
        "uid": req.uid,
        "timestamp": req.ts or datetime.utcnow().isoformat()
    }
    
    # Add to buffer
    click_buffer.append(doc)
    
    # Auto-flush if buffer is full
    if len(click_buffer) >= BATCH_SIZE:
        flushed = flush_buffers()
        return {"ok": True, "buffered": True, "flushed": flushed}
    
    return {"ok": True, "buffered": True, "buffer_size": len(click_buffer)}


@router.post("/flush")
def manual_flush():
    """
    Manually flush all buffered metrics to Firestore.
    Useful for testing or scheduled flushes.
    """
    flushed = flush_buffers()
    return {
        "ok": True,
        "flushed": flushed,
        "remaining_impressions": len(impression_buffer),
        "remaining_clicks": len(click_buffer)
    }


@router.get("/buffer_status")
def buffer_status():
    """
    Check current buffer status without flushing.
    """
    return {
        "impressions_buffered": len(impression_buffer),
        "clicks_buffered": len(click_buffer),
        "batch_size": BATCH_SIZE
    }


@router.get("/summary")
def metrics_summary():
    """
    Get CTR summary with quota-safe queries.
    """
    db = firebase.db
    
    try:
        # Use limit to avoid scanning entire collection
        clicks = db.collection("interactions")\
                   .where("type", "==", "reco_click")\
                   .limit(1000)\
                   .stream()
        
        imps = db.collection("interactions")\
                 .where("type", "==", "impression")\
                 .limit(1000)\
                 .stream()
        
        n_clicks = sum(1 for _ in clicks)
        n_imps = sum(1 for _ in imps)
        ctr = (n_clicks / n_imps) if n_imps else 0.0
        
        return {
            "impressions": n_imps,
            "clicks": n_clicks,
            "ctr": round(ctr, 4),
            "note": "Limited to last 1000 entries"
        }
    
    except (ResourceExhausted, RetryError):
        return {
            "error": "Quota exceeded",
            "message": "Firestore read quota exhausted. Try again later."
        }
    except Exception as e:
        print(f"⚠️ Summary query failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))