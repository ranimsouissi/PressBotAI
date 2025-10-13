# app/routes/rag_routes.py
from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Optional, Dict
from app.services.ollama_client import embed_text, chat_completion
from app.services.chroma_store import add_embeddings, search, get_meta
from app.services import rss_service
from app.core import firebase

router = APIRouter(prefix="/rag", tags=["rag"])

# ---------------------------
# Utils
# ---------------------------
def chunk_text(txt: str, size: int = 900, overlap: int = 150) -> List[str]:
    """
    Découpe un texte en chunks qui se recouvrent légèrement.
    Taille plus courte -> embeddings plus précis et contexte LLM plus rapide.
    """
    if not txt:
        return []
    out, step = [], max(1, size - overlap)
    for i in range(0, len(txt), step):
        out.append(txt[i: i + size])
        if i + size >= len(txt):
            break
    return out


def detect_lang(question: str) -> str:
    """
    Détection très simple FR/EN pour guider le prompt.
    - Si présence d'accents français ou de mots FR courants -> 'fr'
    - Sinon -> 'en'
    """
    q = (question or "").lower()
    fr_hints = ("é", "è", "ê", "à", "ù", "ç", "œ", "â", "î", "ô", "û")
    if any(c in q for c in fr_hints):
        return "fr"
    # petits mots FR courants
    fr_words = ("les", "des", "aujourd", "quoi", "quelles", "actus", "internationales", "pourquoi", "comment")
    if any(w in q for w in fr_words):
        return "fr"
    return "en"


# ---------------------------
# Schemas
# ---------------------------
class IngestReq(BaseModel):
    source: str = "firestore"                # "firestore" | "rss"
    collection: Optional[str] = None         # nom de collection si firestore
    limit: int = 200                         # nombre d'articles max


class IngestResp(BaseModel):
    indexed_chunks: int


class QueryReq(BaseModel):
    question: str
    top_k: int = 5


class QueryResp(BaseModel):
    answer: str
    sources: List[dict]


# ---------------------------
# Endpoints
# ---------------------------
@router.post("/ingest", response_model=IngestResp)
def rag_ingest(req: IngestReq):
    """
    Ingestion d'articles en embeddings + sauvegarde du metadata.
    - source="firestore": lit la collection Firestore (par défaut 'rss_news')
    - source="rss": refetch direct via rss_service (sans passer par Firestore)
    """
    docs: List[Dict] = []

    if req.source.lower() == "firestore":
        coll = (req.collection or "rss_news").strip()
        db = firebase.db
        streams = db.collection(coll).limit(req.limit).stream()
        for d in streams:
            item = d.to_dict() or {}
            docs.append({
                "title": item.get("title") or "",
                "url":   item.get("link") or item.get("url") or "",
                "source": item.get("source") or "rss",
                "date": item.get("published") or item.get("pub_date") or "",
                "text":  item.get("content") or item.get("summary") or item.get("description") or ""
            })
    else:
        # Fallback: récupérer depuis le fetch RSS direct (sans sauvegarde)
        articles, _ = rss_service.fetch_rss(preprocess=False)
        for a in articles[:req.limit]:
            docs.append({
                "title": a.get("title", "") or "",
                "url":   a.get("link", "") or "",
                "source": a.get("source", "") or "rss",
                "date":  a.get("published", "") or "",
                "text":  a.get("content", "") or a.get("summary", "") or a.get("description", "") or ""
            })

    # Embeddings + enregistrement
    vectors: List[List[float]] = []
    metas: List[Dict] = []
    for doc in docs:
        text = (doc.get("text") or "").strip()
        if not text:
            continue
        for ch in chunk_text(text, size=900, overlap=150):
            vec = embed_text(ch)
            vectors.append(vec)
            metas.append({
                "title": doc.get("title", ""),
                "url": doc.get("url", ""),
                "source": doc.get("source", ""),
                "date": doc.get("date", ""),
                "chunk": ch
            })

    if vectors:
        add_embeddings(vectors, metas)

    return IngestResp(indexed_chunks=len(metas))


@router.post("/query", response_model=QueryResp)
def rag_query(req: QueryReq):
    """
    Recherche sémantique + génération contrôlée.
    Répond en FR ou EN selon la langue détectée dans la question.
    """
    q = req.question.strip()
    if not q:
        return QueryResp(answer="Veuillez poser une question." , sources=[])

    lang = detect_lang(q)

    # 1) Embed de la question + recherche
    qvec = embed_text(q)
    hits = search(qvec, top_k=max(1, req.top_k))
    idx = [i for (i, _) in hits]
    metas = get_meta(idx)

    # 2) Contexte numéroté propre
    lines: List[str] = []
    for j, m in enumerate(metas, start=1):
        title = (m.get("title") or "").strip()
        src   = (m.get("source") or "").strip()
        date  = (m.get("date") or "").strip()
        url   = (m.get("url") or "").strip()
        chunk = (m.get("chunk") or "").strip()
        lines.append(f"[{j}] {title} — {src} · {date}\n{chunk}\n(URL: {url})")
    context = "\n\n".join(lines) if lines else ("Aucun contexte." if lang == "fr" else "No context.")

    # 3) Prompts anti-hallucination (bilingues)
    if lang == "fr":
        system = (
            "Tu es PressBot, assistant d’actualité. "
            "NE PRODUIS QUE des informations présentes textuellement dans le CONTEXTE fourni. "
            "Si le contexte est insuffisant, dis-le clairement. "
            "Style: réponse courte, structurée en puces, SANS opinion. "
            "Toujours finir par une section 'Sources' avec des références [1], [2] correspondant aux extraits fournis. "
            "Réponds dans la même langue que la question."
        )
        user = (
            f"Question: {q}\n\n"
            "CONTEXTE (extraits numérotés):\n"
            f"{context}\n\n"
            "Règles:\n"
            "- N'invente rien, ne déduis pas au-delà du texte.\n"
            "- Écris en français.\n"
            "- 3–5 puces maximum.\n"
            "- Termine par:\n"
            "  Sources : [1] Titre — Média · Date ; [2] ...\n"
        )
    else:
        system = (
            "You are PressBot, a news assistant. "
            "ONLY output information that is explicitly present in the provided CONTEXT. "
            "If the context is insufficient, say so clearly. "
            "Style: short, bullet-pointed, NO opinions. "
            "Always end with a 'Sources' section with references [1], [2] matching the provided excerpts. "
            "Answer in the same language as the question."
        )
        user = (
            f"Question: {q}\n\n"
            "CONTEXT (numbered excerpts):\n"
            f"{context}\n\n"
            "Rules:\n"
            "- Do not invent or extrapolate beyond the text.\n"
            "- Write in English.\n"
            "- 3–5 bullet points maximum.\n"
            "- End with:\n"
            "  Sources: [1] Title — Outlet · Date; [2] ...\n"
        )

    # 4) Appel LLM + post-traitement
    answer = chat_completion(system, user).strip()
    MAX_CHARS = 1800
    if len(answer) > MAX_CHARS:
        answer = answer[:MAX_CHARS].rsplit("\n", 1)[0].rstrip()

    # 5) Préparer sources uniques (titre + url) à renvoyer au frontend
    used_sources: List[Dict] = []
    seen = set()
    for m in metas:
        key = ((m.get("title") or ""), (m.get("url") or ""))
        if key not in seen:
            seen.add(key)
            used_sources.append({
                "title": m.get("title") or "",
                "url":   m.get("url") or "",
                "source": m.get("source") or "",
                "date":  m.get("date") or ""
            })

    return QueryResp(answer=answer, sources=used_sources[:max(1, req.top_k)])
