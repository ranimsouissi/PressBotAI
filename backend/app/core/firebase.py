# backend/app/core/firebase.py

import os
import re
import time
import hashlib
from datetime import datetime, timedelta
from dotenv import load_dotenv
import requests

# Firebase / Google imports (lazy init later)
import firebase_admin
from firebase_admin import credentials, firestore
from google.oauth2 import id_token
from google.auth.transport import requests as grequests
from google.api_core.exceptions import ResourceExhausted, RetryError, GoogleAPICallError

# --- Load environment variables
load_dotenv()
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
REDIRECT_URI = "http://localhost:8000/auth/callback"

print("GOOGLE_CLIENT_ID loaded:", GOOGLE_CLIENT_ID)

# --- Lazy Firestore client ---
_db = None
def get_db():
    global _db
    if _db is None:
        cred = credentials.Certificate("firebase/serviceAccountKey.json")
        if not firebase_admin._apps:
            firebase_admin.initialize_app(cred)
        _db = firestore.client()
    return _db

# --- Google OAuth functions ---
def exchange_google_code_for_tokens(code: str):
    url = "https://oauth2.googleapis.com/token"
    data = {
        "code": code,
        "client_id": GOOGLE_CLIENT_ID,
        "client_secret": GOOGLE_CLIENT_SECRET,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code"
    }
    r = requests.post(url, data=data)
    res = r.json()
    if "error" in res:
        print("❌ Google token exchange error:", res)
    return res

def get_user_info_from_token(id_token_str: str):
    idinfo = id_token.verify_oauth2_token(id_token_str, grequests.Request(), GOOGLE_CLIENT_ID)
    return {
        "uid": idinfo["sub"],
        "email": idinfo.get("email"),
        "name": idinfo.get("name"),
        "picture": idinfo.get("picture")
    }

# --- Firestore article functions ---
_last_quota_hit = None
_quota_cooldown = timedelta(hours=1)  # skip writes for 1 hour after quota exceeded

def get_latest_articles_from_firestore(collection_name: str, limit: int = 100):
    db = get_db()
    docs = (
        db.collection(collection_name)
        .order_by("published_at", direction=firestore.Query.DESCENDING)
        .limit(limit)
        .stream()
    )
    articles = [doc.to_dict() for doc in docs]
    print(f"📦 Loaded {len(articles)} cached articles from Firestore (fallback).")
    return articles

def save_articles_to_firebase(collection_name: str, articles: list, days_to_keep: int = 7):
    """Save articles efficiently with duplicate check, batching, quota protection, and automatic pruning."""
    global _last_quota_hit
    db = get_db()
    saved_count, skipped_count = 0, 0

    if not articles:
        print("ℹ️ No articles to save.")
        return 0

    # 1️⃣ Check recent quota hit
    if _last_quota_hit and datetime.utcnow() - _last_quota_hit < _quota_cooldown:
        print("⚠️ Firestore quota recently exceeded — skipping writes and returning latest cached articles.")
        return get_latest_articles_from_firestore(collection_name)

    # 2️⃣ Ensure each article has a valid published_at timestamp
    for article in articles:
        if "published_at" not in article or not article["published_at"]:
            article["published_at"] = datetime.utcnow()
        elif isinstance(article["published_at"], str):
            try:
                article["published_at"] = datetime.fromisoformat(article["published_at"].replace('Z', '+00:00'))
            except:
                article["published_at"] = datetime.utcnow()

    # 3️⃣ Generate doc IDs for duplicate checking
    def make_doc_id(url: str):
        return hashlib.sha256(url.encode()).hexdigest()[:40] if url else str(time.time())

    # 4️⃣ Check for duplicates (limited to first 30 URLs to avoid Firestore "in" query limits)
    urls = [a.get("url") for a in articles if a.get("url")]
    existing_docs = db.collection(collection_name).where("url", "in", urls[:30]).stream() if urls else []
    existing_urls = {d.to_dict().get("url") for d in existing_docs}
    new_articles = [a for a in articles if a.get("url") not in existing_urls]

    if not new_articles:
        print("ℹ️ No new articles to save (all duplicates).")
        return 0

    # 5️⃣ Batch write new articles
    try:
        for i in range(0, len(new_articles), 500):
            batch = db.batch()
            chunk = new_articles[i:i+500]
            for article in chunk:
                doc_id = make_doc_id(article.get("url"))
                doc_ref = db.collection(collection_name).document(doc_id)
                batch.set(doc_ref, article)
            batch.commit()
            saved_count += len(chunk)
            time.sleep(0.2)  # avoid bursts

    except (ResourceExhausted, RetryError, GoogleAPICallError) as e:
        print(f"⚠️ Firestore quota exceeded after {saved_count} writes: {e}")
        _last_quota_hit = datetime.utcnow()
        return get_latest_articles_from_firestore(collection_name)

    except Exception as e:
        print(f"⚠️ Unexpected Firestore error: {e}")

    skipped_count = len(articles) - len(new_articles)
    print(f"✅ Saved {saved_count} new articles, skipped {skipped_count} duplicates.")

    # 6️⃣ Prune old articles beyond the retention period
    prune_old_articles(collection_name, days=days_to_keep)

    return saved_count


# --- User profile management ---
def save_user_profile(user_data):
    db = get_db()
    uid = user_data["uid"]

    # Convert datetime strings to Firestore timestamps
    if isinstance(user_data.get("last_active"), str):
        try:
            user_data["last_active"] = datetime.fromisoformat(user_data["last_active"].replace('Z', '+00:00'))
        except:
            user_data["last_active"] = datetime.utcnow()
    else:
        user_data["last_active"] = datetime.utcnow()

    if "created_at" not in user_data or user_data["created_at"] is None:
        user_data["created_at"] = datetime.utcnow()
    elif isinstance(user_data.get("created_at"), str):
        try:
            user_data["created_at"] = datetime.fromisoformat(user_data["created_at"].replace('Z', '+00:00'))
        except:
            user_data["created_at"] = datetime.utcnow()

    if "interests" not in user_data or user_data["interests"] is None:
        user_data["interests"] = []

    db.collection("users").document(uid).set(user_data, merge=True)
    print(f"👤 User profile saved for UID: {uid} with interests: {user_data.get('interests', [])}")
    return True

def get_user_profile(uid):
    db = get_db()
    doc = db.collection("users").document(uid).get()
    return doc.to_dict() if doc.exists else None

# --- User interactions ---
def save_user_interaction(interaction):
    db = get_db()
    uid = interaction["uid"]
    article_id = interaction["article_id"]
    doc_id = re.sub(r'[^a-zA-Z0-9_-]', "_", article_id)[:200]
    path = f"users/{uid}/interactions/{doc_id}"
    db.document(path).set(interaction)
    print(f"📊 Interaction saved for user {uid} → {interaction['type']} ({article_id})")
    return True

def get_user_interactions(uid):
    db = get_db()
    docs = db.collection(f"users/{uid}/interactions").stream()
    return [doc.to_dict() for doc in docs]
def prune_old_articles(collection_name: str, days: int = 7):
    """Delete articles older than `days` from Firestore."""
    db = get_db()
    cutoff = datetime.utcnow() - timedelta(days=days)
    old_docs = db.collection(collection_name).where("published_at", "<", cutoff).stream()
    batch = db.batch()
    deleted_count = 0
    for doc in old_docs:
        batch.delete(doc.reference)
        deleted_count += 1
        # Commit in batches of 500 to avoid Firestore limits
        if deleted_count % 500 == 0:
            batch.commit()
            batch = db.batch()
    if deleted_count % 500 != 0:
        batch.commit()
    print(f"🗑️ Pruned {deleted_count} old articles older than {days} days.")
