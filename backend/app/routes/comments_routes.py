# app/routes/comments_routes.py
from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Optional
from datetime import datetime, timezone
from app.core import firebase

router = APIRouter(prefix="/comments", tags=["comments"])

class CommentIn(BaseModel):
    uid: str
    url: str
    text: str
    source: Optional[str] = None
    title: Optional[str] = None
    ts: Optional[str] = None

@router.post("")
def add_comment(c: CommentIn):
    db = firebase.get_db()
    doc = {
        "type": "comment",
        "uid": c.uid,
        "url": c.url,
        "text": c.text,
        "source": c.source or "",
        "title": c.title or "",
        "timestamp": c.ts or datetime.now(timezone.utc).isoformat()
    }
    # we save comments in the same "interactions" collection
    ref = db.collection("interactions").add(doc)[1]
    return {"ok": True, "id": ref.id}

@router.post("/counts")
def comment_counts(urls: List[str]) -> Dict[str, Dict[str, int]]:
    db = firebase.get_db()

    counts: Dict[str, int] = {u: 0 for u in urls}
    docs = db.collection("interactions").where("type", "==", "comment").stream()
    for d in docs:
        it = d.to_dict() or {}
        u = it.get("url")
        if u in counts:
            counts[u] += 1
    return {"counts": counts}

@router.get("/by_article")
def by_article(url: str = Query(...)):
    db = firebase.get_db()

    out = []
    docs = (db.collection("interactions")
              .where("type","==","comment")
              .where("url","==",url)
              .stream())
    for d in docs:
        it = d.to_dict() or {}
        out.append({
            "id": d.id,                                # <-- include ID
            "uid": it.get("uid"),
            "text": it.get("text"),
            "timestamp": it.get("timestamp"),
            "source": it.get("source") or "",
            "title": it.get("title") or "",
            "url": it.get("url") or url,
        })
    out.sort(key=lambda x: x.get("timestamp") or "", reverse=True)
    return {"items": out}

# simple ownership-checked delete
class DeleteIn(BaseModel):
    uid: str

@router.delete("/{comment_id}")
def delete_comment(comment_id: str, body: DeleteIn):
    db = firebase.get_db()

    ref = db.collection("interactions").document(comment_id)
    snap = ref.get()
    if not snap.exists:
        raise HTTPException(status_code=404, detail="Comment not found")
    data = snap.to_dict() or {}
    if data.get("uid") != body.uid:
        raise HTTPException(status_code=403, detail="Only author can delete")
    ref.delete()
    return {"ok": True}
