# app/services/chroma_store.py
import os, re, hashlib
from typing import List, Dict, Tuple
import chromadb
from chromadb.config import Settings

CHROMA_DIR = os.getenv("CHROMA_DIR", "chroma_data")
_COLLECTION_NAME = os.getenv("CHROMA_COLLECTION", "pressbot_rag")

_client = chromadb.PersistentClient(
    path=CHROMA_DIR,
    settings=Settings(allow_reset=False)
)

_collection = _client.get_or_create_collection(
    name=_COLLECTION_NAME,
    metadata={"hnsw:space": "cosine"}  # cosine distance
)

def _count() -> int:
    try:
        return _collection.count()
    except Exception:
        return len(_collection.get(ids=[]).get("ids", []))

# --------------------------
# Normalisation & IDs stables
# --------------------------
_utm_re = re.compile(r"[&?](utm_[^=&]+|fbclid|gclid|mc_cid|mc_eid)=[^&]*", re.I)

def _canon_url(url: str) -> str:
    if not url:
        return ""
    u = url.strip()
    # retire les trackers et nettoie les &/?
    u = _utm_re.sub("", u)
    # enlève un ? ou & final s’il reste vide
    u = u.rstrip("?&")
    return u

_ws_re = re.compile(r"\s+")

def _norm_chunk(s: str) -> str:
    if not s:
        return ""
    # trim + compacter les espaces
    s = s.strip()
    s = _ws_re.sub(" ", s)
    return s

def _doc_id(url: str, chunk: str) -> str:
    """ID déterministe = sha1(canon_url + '|' + sha1(norm_chunk))."""
    cu = _canon_url(url or "")
    nc = _norm_chunk(chunk or "")
    h_chunk = hashlib.sha1(nc.encode("utf-8")).hexdigest()
    raw = f"{cu}|{h_chunk}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()

# --------------------------
# API compatible rag_routes
# --------------------------
def add_embeddings(vectors: List[List[float]], metadatas: List[Dict]):
    """
    Ajoute (ou met à jour) les embeddings dans Chroma.
    Déduplication par ID déterministe (url + chunk normalisé).
    """
    assert len(vectors) == len(metadatas), "vectors et metadatas doivent avoir la même taille"
    n0 = _count()

    ids: List[str] = []
    documents: List[str] = []
    meta_with_idx: List[Dict] = []
    for i, (vec, m) in enumerate(zip(vectors, metadatas)):
        url = (m.get("url") or "").strip()
        chunk = (m.get("chunk") or "")
        doc = _norm_chunk(chunk)
        did = _doc_id(url, chunk)

        ids.append(did)
        documents.append(doc)

        # idx est conservé pour compatibilité, mais n’est plus utilisé comme ID
        mm = dict(m)
        mm["idx"] = n0 + i
        mm["url"] = _canon_url(url)  # on stocke l’URL canonisée
        mm["chunk"] = doc            # on stocke le chunk normalisé
        meta_with_idx.append(mm)

    # upsert => pas de doublon si même id (ré-ingestion = 0 nouveaux)
    _collection.upsert(
        ids=ids,
        embeddings=vectors,
        metadatas=meta_with_idx,
        documents=documents
    )

def search(query_vec: List[float], top_k: int = 5) -> List[Tuple[int, float]]:
    """
    Retourne [(idx, similarité)], trié décroissant.
    Similarité ~ 1 - distance (cosine).
    """
    res = _collection.query(query_embeddings=[query_vec], n_results=top_k)
    dists = res.get("distances", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    out: List[Tuple[int, float]] = []
    for mm, dist in zip(metas, dists):
        idx = int(mm.get("idx", 0))
        sim = 1.0 - float(dist)
        out.append((idx, sim))
    out.sort(key=lambda x: -x[1])
    return out

def get_meta(indices: List[int]) -> List[Dict]:
    """
    Récupère les metadatas par idx (compatibilité avec rag_routes).
    Note: idx n’est plus l’identifiant primaire, mais on l’a conservé en metadata.
    """
    if not indices:
        return []
    res = _collection.get(
        where={"idx": {"$in": indices}},
        include=["metadatas", "documents"]
    )
    metas = res.get("metadatas", [])
    docs  = res.get("documents", [])
    out: List[Dict] = []
    for m, doc in zip(metas, docs):
        md = dict(m or {})
        md.setdefault("chunk", doc or "")
        out.append(md)
    out.sort(key=lambda m: int(m.get("idx", 0)))
    return out
