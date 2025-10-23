# app/routes/profile_routes.py
from fastapi import APIRouter, Query
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from app.core import firebase

router = APIRouter(prefix="/profile", tags=["profile"])


# ---------- Models ----------
class ProfileUpdateReq(BaseModel):
    display_name: Optional[str] = None
    bio: Optional[str] = None
    interests: Optional[List[str]] = None


# ---------- Helpers ----------
def _shape_interaction(doc_id: str, x: Dict[str, Any]) -> Dict[str, Any]:
    meta = x.get("metadata") or {}
    return {
        "id": doc_id,
        "link": x.get("article_id"),
        "title": meta.get("title", ""),
        "source": meta.get("source", ""),
        "published": meta.get("published"),
        "summary": meta.get("summary", ""),
        "timestamp": x.get("timestamp", ""),
    }


def _shape_comment(doc_id: str, x: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": doc_id,
        "uid": x.get("uid"),
        "url": x.get("url"),
        "text": x.get("text"),
        "timestamp": x.get("timestamp", ""),
        "source": x.get("source") or "",
        "title": x.get("title") or "",
    }


# ---------- Endpoints ----------
@router.get("/{uid}")
def get_profile(uid: str) -> Dict[str, Any]:
    """
    Profile de base (stocké dans 'profiles') + compteurs (likes, bookmarks, comments)
    comptés dans la collection 'interactions'.
    """
    db = firebase.get_db()

    # profil (document léger)
    ref = db.collection("profiles").document(uid)
    snap = ref.get()
    if snap.exists:
        data = snap.to_dict() or {}
    else:
        data = {"display_name": "", "bio": "", "interests": []}
        ref.set(data)

    # compteurs simples (scan sans index composite)
    likes = db.collection("interactions").where("uid", "==", uid).where("type", "==", "like").stream()
    bookmarks = db.collection("interactions").where("uid", "==", uid).where("type", "==", "bookmark").stream()
    comments = db.collection("interactions").where("uid", "==", uid).where("type", "==", "comment").stream()

    data["counters"] = {
        "likes": sum(1 for _ in likes),
        "bookmarks": sum(1 for _ in bookmarks),
        "comments": sum(1 for _ in comments),
    }
    return data


@router.put("/{uid}")
def update_profile(uid: str, req: ProfileUpdateReq):
    """
    Mise à jour basique du profil (merge).
    """
    db = firebase.get_db()
    ref = db.collection("profiles").document(uid)
    patch: Dict[str, Any] = {}
    if req.display_name is not None:
        patch["display_name"] = req.display_name
    if req.bio is not None:
        patch["bio"] = req.bio
    if req.interests is not None:
        patch["interests"] = req.interests
    if patch:
        ref.set(patch, merge=True)
    return {"ok": True}


@router.get("/{uid}/saved")
def list_saved(uid: str, limit: int = Query(50, ge=1, le=200)):
    """
    Articles enregistrés (bookmark) depuis 'interactions'.
    Tri en mémoire sur 'timestamp' (DESC) pour éviter un index composite.
    """
    db = firebase.get_db()
    q = db.collection("interactions").where("uid", "==", uid).where("type", "==", "bookmark")
    items: List[Dict[str, Any]] = []
    for d in q.stream():
        x = d.to_dict() or {}
        items.append(_shape_interaction(d.id, x))
    items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return {"items": items[:limit]}


@router.get("/{uid}/likes")
def list_likes(uid: str, limit: int = Query(50, ge=1, le=200)):
    """
    Likes depuis 'interactions'.
    Tri en mémoire sur 'timestamp' (DESC) pour éviter un index composite.
    """
    db = firebase.get_db()
    q = db.collection("interactions").where("uid", "==", uid).where("type", "==", "like")
    items: List[Dict[str, Any]] = []
    for d in q.stream():
        x = d.to_dict() or {}
        items.append(_shape_interaction(d.id, x))
    items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return {"items": items[:limit]}


@router.get("/{uid}/comments")
def list_comments(uid: str, limit: int = Query(50, ge=1, le=200)):
    """
    Commentaires depuis 'interactions' (type='comment').
    Tri en mémoire sur 'timestamp' (DESC) pour éviter un index composite.
    """
    db = firebase.get_db()
    q = db.collection("interactions").where("uid", "==", uid).where("type", "==", "comment")
    items: List[Dict[str, Any]] = []
    for d in q.stream():
        x = d.to_dict() or {}
        items.append(_shape_comment(d.id, x))
    items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return {"items": items[:limit]}
