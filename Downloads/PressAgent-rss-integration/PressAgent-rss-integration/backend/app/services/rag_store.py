# app/services/rag_store.py
import os, json
from pathlib import Path
from typing import List, Dict, Tuple

import chromadb

# --- Config via variables d'environnement ---
CHROMA_DIR = os.getenv("CHROMA_DIR", os.getenv("CHROMA_PERSIST_DIR", "chroma_data"))
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "pressbot_rag")

DATA_DIR = Path(os.getenv("RAG_DATA_DIR", "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

# On garde un metadata.json pour avoir des indices stables (compat restant du code)
META_PATH = DATA_DIR / "metadata.json"  # liste de dicts (title, url, source, date, chunk)

# --- Helpers locaux pour le fichier de métadonnées ---
def _load_meta() -> List[Dict]:
    if META_PATH.exists():
        return json.loads(META_PATH.read_text(encoding="utf-8"))
    return []

def _save_meta(meta: List[Dict]) -> None:
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

# --- Client / collection Chroma persistants ---
_client = chromadb.PersistentClient(path=CHROMA_DIR)
_coll = _client.get_or_create_collection(
    name=CHROMA_COLLECTION,
    metadata={"hnsw:space": "cosine"},  # index approx, distance cosine
)

def add_embeddings(vectors: List[List[float]], metadatas: List[Dict]):
    """
    Ajoute des embeddings + métadonnées dans Chroma et dans metadata.json
    Les IDs insérés dans Chroma sont des entiers (str) indexés comme metadata.json
    => compat avec search()/get_meta() existants.
    """
    assert len(vectors) == len(metadatas), "vectors et metadatas doivent avoir la même longueur"

    meta_list = _load_meta()
    start_idx = len(meta_list)

    ids = [str(start_idx + i) for i in range(len(metadatas))]
    # on met aussi le chunk dans documents pour debug/éventuel futur rerank
    documents = [m.get("chunk", "") or "" for m in metadatas]

    # Upsert Chroma
    _coll.upsert(ids=ids, embeddings=vectors, metadatas=metadatas, documents=documents)

    # Append dans notre fichier de métadonnées (source of truth pour indices)
    meta_list.extend(metadatas)
    _save_meta(meta_list)

def search(query_vec: List[float], top_k: int = 5) -> List[Tuple[int, float]]:
    """
    Interroge Chroma avec l'embedding de la requête.
    Retourne une liste [(index_int, score_similarité)], score ~ 1 - distance_cosine.
    """
    if top_k <= 0:
        return []

    res = _coll.query(query_embeddings=[query_vec], n_results=top_k)

    # Chroma renvoie des listes imbriquées
    ids = (res.get("ids") or [[]])[0]
    distances = (res.get("distances") or [[]])[0]  # distance cosine (0 = identique)

    out: List[Tuple[int, float]] = []
    for _id, dist in zip(ids, distances):
        try:
            idx = int(_id)
        except (ValueError, TypeError):
            # Si jamais un id non entier se glisse (ne devrait pas arriver ici)
            continue
        # Convertir distance cosine -> score similarité ~ (1 - d)
        try:
            score = 1.0 - float(dist)
        except Exception:
            score = 0.0
        out.append((idx, score))

    # Tri décroissant par score, par sécurité
    out.sort(key=lambda x: x[1], reverse=True)
    return out

def get_meta(indices: List[int]) -> List[Dict]:
    """
    Récupère les métadonnées correspondantes à la liste d'indices (compat historique).
    """
    meta_list = _load_meta()
    out: List[Dict] = []
    n = len(meta_list)
    for i in indices:
        if 0 <= i < n:
            out.append(meta_list[i])
    return out
