# app/routes/metrics_routes.py
from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Optional
from app.core import firebase
from datetime import datetime

router = APIRouter(prefix="/metrics", tags=["metrics"])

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

@router.post("/impression")
def log_impression(req: ImpressionReq):
    db = firebase.db
    doc = {
        "type": "impression",
        "surface": req.surface,
        "items": req.items,
        "uid": req.uid,
        "timestamp": req.ts or datetime.utcnow().isoformat()
    }
    db.collection("interactions").add(doc)
    return {"ok": True}

@router.post("/click")
def log_click(req: ClickReq):
    db = firebase.db
    doc = {
        "type": "reco_click",
        "surface": req.surface,
        "article_id": req.url,
        "uid": req.uid,
        "timestamp": req.ts or datetime.utcnow().isoformat()
    }
    db.collection("interactions").add(doc)
    return {"ok": True}

# ✅ petit résumé CTR
@router.get("/summary")
def metrics_summary():
    db = firebase.db
    clicks = db.collection("interactions").where("type","==","reco_click").stream()
    imps   = db.collection("interactions").where("type","==","impression").stream()
    n_clicks = sum(1 for _ in clicks)
    n_imps   = sum(1 for _ in imps)
    ctr = (n_clicks / n_imps) if n_imps else 0.0
    return {"impressions": n_imps, "clicks": n_clicks, "ctr": ctr}
