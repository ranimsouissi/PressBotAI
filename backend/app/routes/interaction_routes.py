# backend/app/routes/interaction_routes.py
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
from datetime import datetime
from app.core import firebase

router = APIRouter(prefix="/interactions", tags=["interactions"])

class Interaction(BaseModel):
    uid: str
    article_id: str
    type: str  # 'like' | 'bookmark' | 'view'
    timestamp: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

@router.post("")
def add_interaction(inter: Interaction):
    if inter.type not in {"like", "bookmark", "view"}:
        raise HTTPException(status_code=400, detail="Invalid type")
    db = firebase.get_db()
    db.collection("interactions").add({
        "uid": inter.uid,
        "article_id": inter.article_id,
        "type": inter.type,
        "timestamp": inter.timestamp or datetime.utcnow().isoformat(),
        "metadata": inter.metadata or {},
    })
    return {"ok": True}

@router.get("/{uid}")
def list_interactions(uid: str) -> List[Dict[str, Any]]:
    db = firebase.get_db()
    docs = db.collection("interactions").where("uid", "==", uid).stream()
    out: List[Dict[str, Any]] = []
    for d in docs:
        x = d.to_dict()
        x["id"] = d.id
        out.append(x)
    return out
