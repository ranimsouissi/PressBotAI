# app/routes/reco_routes.py
from fastapi import APIRouter, Query
from typing import List, Dict, Tuple
from datetime import datetime, timezone
import math, re, os
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from app.core import firebase

db = firebase.get_db()


router = APIRouter(prefix="/reco", tags=["reco"])

# Load the saved ML components (make sure paths are correct)
MODEL_PATH = "app/ML_models/svm_classifier.pkl"
VECTORIZER_PATH = "app/ML_models/tfidf_vectorizer.pkl"
ENCODER_PATH = "app/ML_models/label_encoder.pkl"

try:
    svm_model = joblib.load(MODEL_PATH)
    vectorizer = joblib.load(VECTORIZER_PATH)
    label_encoder = joblib.load(ENCODER_PATH)
    print(label_encoder.classes_)  # Add this after loading the encoder
    print("✅ ML model loaded successfully for recommendations")
except Exception as e:
    print("⚠️ Could not load ML model:", e)
    svm_model, vectorizer, label_encoder = None, None, None


# ------------------------
# Config (via variables d’environnement)
# ------------------------
K_DEFAULT    = int(os.getenv("RECO_K_DEFAULT", "12"))
W_LIKE       = float(os.getenv("RECO_W_LIKE", "3.0"))
W_BOOKMARK   = float(os.getenv("RECO_W_BOOKMARK", "4.0"))
W_VIEW       = float(os.getenv("RECO_W_VIEW", "1.0"))
# demi-vie (heures) -> par défaut 72h (~3 jours)
HALF_LIFE_H  = float(os.getenv("RECO_HALF_LIFE_H", "72"))
MMR_LAMBDA   = float(os.getenv("RECO_MMR_LAMBDA", "0.7"))
MAX_PER_SOURCE = int(os.getenv("RECO_MAX_PER_SOURCE", "3"))
W_COMMENT   = float(os.getenv("RECO_W_COMMENT", "4.0"))

# URL canonisation (même logique que chroma_store)
_utm_re = re.compile(r"[&?](utm_[^=&]+|fbclid|gclid|mc_cid|mc_eid)=[^&]*", re.I)
_ws_re  = re.compile(r"\s+")

def classify_article(text: str) -> str:
    """Predicts category using trained SVM text classifier."""
    if not (svm_model and vectorizer and label_encoder):
        return "Unknown"

    if not text:
        return "Unknown"

    transformed = vectorizer.transform([text])
    pred = svm_model.predict(transformed)
    category = label_encoder.inverse_transform(pred)[0]
    return category


def canon_url(url: str) -> str:
    if not url:
        return ""
    u = url.strip()
    u = _utm_re.sub("", u)
    return u.rstrip("?&")

def norm_text(s: str) -> str:
    if not s:
        return ""
    return _ws_re.sub(" ", s.strip())

def _time_decay_seconds(delta_seconds: float) -> float:
    """exp(-ln(2)*Δ / half_life) avec half_life en secondes."""
    half_life_s = max(3600.0, HALF_LIFE_H * 3600.0)
    return math.exp(-math.log(2) * (delta_seconds / half_life_s))

def time_decay(ts_iso: str) -> float:
    """Poids décroissant avec le temps en se basant sur HALF_LIFE_H."""
    try:
        t = datetime.fromisoformat(ts_iso.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return 1.0
    now = datetime.now(timezone.utc)
    delta_s = max(0.0, (now - t).total_seconds())
    return _time_decay_seconds(delta_s)

def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0

def get_user_interactions(uid: str) -> List[Dict]:
    """Récupère les interactions Firestore."""
    db = firebase.get_db()

    docs = db.collection("interactions").where("uid", "==", uid).stream()
    return [(d.to_dict() or {}) for d in docs]

def get_feed_candidates(limit: int = 200) -> List[Dict]:
    """Prend les articles récents de RSS + NewsAPI (Arabic)."""
    db = firebase.get_db()

    
    # Fetch from RSS collection (English)
    rss_docs = db.collection("rss_news").limit(limit).stream()
    rss_items = [(d.to_dict() or {}) for d in rss_docs]
    
    # Fetch from NewsAPI collection (Arabic)
    newsapi_docs = db.collection("newsapi_news").limit(limit).stream()
    newsapi_items = [(d.to_dict() or {}) for d in newsapi_docs]
    
    # Combine both
    all_items = rss_items + newsapi_items
    
    print(f"📰 Fetched: {len(rss_items)} RSS + {len(newsapi_items)} NewsAPI = {len(all_items)} total")
    
    return all_items
def build_user_profile(interactions: List[Dict]) -> Dict[str, float]:
    src_score: Dict[str, float] = {}
    word_score: Dict[str, float] = {}
    for it in interactions:
        typ  = (it.get("type") or "").lower()
        ts   = it.get("timestamp") or ""
        meta = it.get("metadata") or {}
        src  = (meta.get("source") or "").strip()

        # mapping poids
        if   typ == "like":     w = W_LIKE
        elif typ == "bookmark": w = W_BOOKMARK
        elif typ == "comment":  w = W_COMMENT   # <-- NEW
        else:                   w = W_VIEW

        w *= time_decay(ts)

        if src:
            src_score[src] = src_score.get(src, 0.0) + w

        # (optionnel) extraire quelques mots du commentaire pour word_bias
        if typ == "comment":
            text = (meta.get("text") or "")
            for t in (text.lower()).split():
                t = re.sub(r"\W+", "", t)
                if len(t) >= 4:
                    word_score[t] = word_score.get(t, 0.0) + w

    return { "source_bias": src_score, "word_bias": word_score }


def item_representation(item: Dict) -> set:
    """Bag-of-words sur titre+source pour la diversité."""
    title = norm_text(item.get("title") or "")
    src   = norm_text(item.get("source") or "")
    toks = set()
    for t in (title + " " + src).lower().split():
        if len(t) >= 3:
            toks.add(t)
    return toks

def base_score(item: Dict, profile: Dict) -> float:
    """Score brut = fraîcheur * (1 + biais source)."""
    src = (item.get("source") or "").strip()
    s_bias = profile["source_bias"].get(src, 0.0)

    pub = item.get("published_iso") or item.get("published") or ""
    freshness = time_decay(pub if isinstance(pub, str) else "")

    return freshness * (1.0 + s_bias)

def mmr_diversify(cands: List[Tuple[Dict, float]], k: int) -> List[Dict]:
    """Diversification MMR (simple) avec limite par source."""
    selected: List[Dict] = []
    selected_reps: List[set] = []
    per_source: Dict[str, int] = {}

    if not cands:
        return selected

    reps = [item_representation(c[0]) for c in cands]

    while len(selected) < k and cands:
        best_i, best_val = -1, -1e9
        for i, ((it, rel), rep) in enumerate(zip([c for c in cands], reps)):
            src = (it.get("source") or "").strip()
            if per_source.get(src, 0) >= MAX_PER_SOURCE:
                continue

            if not selected:
                mmr = rel
            else:
                max_sim = max([jaccard(rep, r) for r in selected_reps]) if selected_reps else 0.0
                mmr = MMR_LAMBDA * rel - (1 - MMR_LAMBDA) * max_sim

            if mmr > best_val:
                best_val = mmr
                best_i = i

        if best_i == -1:
            break

        it, rel = cands.pop(best_i)
        rep     = reps.pop(best_i)
        selected.append(it)
        selected_reps.append(rep)
        src = (it.get("source") or "").strip()
        per_source[src] = per_source.get(src, 0) + 1

    return selected

@router.get("/for_you")
def for_you(uid: str, k: int = Query(K_DEFAULT, ge=1, le=50)):
    inter = get_user_interactions(uid)
    profile = build_user_profile(inter)
    
    # Get user interests
    user_doc = firebase.get_db().collection("users").document(uid).get()
    user_data = user_doc.to_dict() if user_doc.exists else None
    user_interests = [i.lower() for i in (user_data.get("interests", []) if user_data else [])]
    
    raw_items = get_feed_candidates(limit=400)
    
    seen = set()
    items: List[Dict] = []
    for it in raw_items:
        link = canon_url(it.get("link") or it.get("url") or "")
        if not link or link in seen:
            continue
        seen.add(link)
        
        # Classify article
        title = it.get("title") or ""
        summary = it.get("summary") or it.get("description") or ""
        text = f"{title} {summary}"
        category = classify_article(text).lower()
        
        items.append({
            "title": title,
            "summary": summary,
            "link": link,
            "source": it.get("source") or "",
            "published": it.get("published") or "",
            "published_iso": it.get("published_iso") or "",
            "category": category,  # Add category
        })
    
    # Score with interest boost
    scored: List[Tuple[Dict, float]] = []
    for it in items:
        score = base_score(it, profile)
        
        # BOOST if category matches user interests
        if user_interests and it.get("category") in user_interests:
            score *= 2.5  # 2.5x boost for matching interests
        
        scored.append((it, score))
    
    scored.sort(key=lambda x: -x[1])
    diversified = mmr_diversify(scored, k=k)
    
    return {
        "uid": uid,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(diversified),
        "items": [
            {
                "score": round(base_score(it, profile), 5),
                "title": it["title"],
                "summary": it["summary"],
                "link": it["link"],
                "source": it["source"],
                "published": it["published"],
                "category": it.get("category", "Unknown"),  # Include in response
            } for it in diversified
        ]
    }
@router.get("/by_interest")
def recommend_by_interest(uid: str, k: int = Query(10, ge=1, le=50)):
    """
    Recommandations basées sur les intérêts de l'utilisateur + classification ML.
    Utilise les catégories prédites par le modèle TF-IDF + SVM.
    """
    db = firebase.get_db()

    user_doc = db.collection("users").document(uid).get()
    user_data = user_doc.to_dict() if user_doc.exists else None

    if not user_data:
        return {"error": "User not found"}

    interests = user_data.get("interests", [])
    if not interests:
        return {"error": "No interests found for this user"}

    # Get candidate articles
    raw_items = get_feed_candidates(limit=300)

    results = []
    for it in raw_items:
        title = it.get("title") or ""
        summary = it.get("summary") or it.get("description") or ""
        text = f"{title} {summary}"

        category = classify_article(text).lower()

        if category in [i.lower() for i in interests]:
            results.append({
                "title": title,
                "summary": summary,
                "category": category,
                "link": it.get("link") or it.get("url") or "",
                "source": it.get("source") or "",
                "published": it.get("published") or "",
            })

    return {
        "uid": uid,
        "count": len(results[:k]),
        "items": results[:k]
    }
   

