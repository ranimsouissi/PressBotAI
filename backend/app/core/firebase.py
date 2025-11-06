# backend/app/core/firebase.py

import os
import re
import time
import json
import hashlib
from datetime import datetime, timedelta
from dotenv import load_dotenv
import requests

# Firebase / Google imports
import firebase_admin
from firebase_admin import credentials, firestore
from google.oauth2 import id_token
from google.auth.transport import requests as grequests
from google.api_core.exceptions import ResourceExhausted, RetryError, GoogleAPICallError

# --- Load environment variables with proper path
# Get the directory where this firebase.py file is located
current_file_dir = os.path.dirname(os.path.abspath(__file__))
# Go up to app directory, then look for .env
app_dir = os.path.dirname(current_file_dir)
dotenv_path = os.path.join(app_dir, ".env")

# Also try backend root
backend_dir = os.path.dirname(app_dir)
if not os.path.exists(dotenv_path):
    dotenv_path = os.path.join(backend_dir, ".env")

load_dotenv(dotenv_path)
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
REDIRECT_URI = "http://localhost:8000/auth/callback"

print(f"🔧 Loading .env from: {dotenv_path}")
print(f"GOOGLE_CLIENT_ID loaded: {GOOGLE_CLIENT_ID}")

# --- Ensure Firebase credentials are set with absolute path
# Get backend root directory (C:\Users\user\PressAgent_app\backend)
backend_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cred_path = os.path.join(backend_root, "firebase", "serviceAccountKey.json")

print(f"🔑 Looking for Firebase credentials at: {cred_path}")

if not os.path.exists(cred_path):
    # Try alternative location
    cred_path = os.path.join(backend_root, "serviceAccountKey.json")
    print(f"⚠️  Not found, trying: {cred_path}")

if not os.path.exists(cred_path):
    raise FileNotFoundError(
        f"Firebase credentials not found. Expected at:\n"
        f"  {os.path.join(backend_root, 'firebase', 'serviceAccountKey.json')}\n"
        f"Please ensure the file exists."
    )

print(f"✅ Found Firebase credentials")

if not firebase_admin._apps:
    cred = credentials.Certificate(cred_path)
    firebase_admin.initialize_app(cred)
    print("✅ Firebase initialized successfully")

# --- Firestore client
_db = firestore.client()
def get_db():
    return _db

# --- Local cache for articles
CACHE_FILE = os.path.join(backend_root, "firebase", "cache_articles.json")
_local_article_cache = {}
_last_quota_hit = None
_quota_cooldown = timedelta(hours=1)

# --- Load local cache on startup
if os.path.exists(CACHE_FILE):
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            _local_article_cache = json.load(f)
            print(f"📦 Loaded {len(_local_article_cache.get('rss_news', []))} articles from local cache.")
    except Exception as e:
        print(f"⚠️ Failed to load cache: {e}")
else:
    print(f"ℹ️  Cache file not found at: {CACHE_FILE}")

# --- Google OAuth functions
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

# --- Firestore article functions with local cache
def get_latest_articles_from_firestore(collection_name: str, limit: int = 200):
    """Fetch articles with local cache fallback, using Firestore cache explicitly if quota exceeded."""
    global _local_article_cache, _last_quota_hit
    db = get_db()

    # If recent quota hit, read from local cache
    if _last_quota_hit and datetime.utcnow() - _last_quota_hit < _quota_cooldown:
        print("⚠️ Using local cache due to recent Firestore quota hit.")
        return _local_article_cache.get(collection_name, [])

    try:
        # Try normal server fetch first
        docs = (
            db.collection(collection_name)
            .order_by("published_at", direction=firestore.Query.DESCENDING)
            .limit(limit)
            .stream()
        )
        articles = [doc.to_dict() for doc in docs]

        # Update local cache file
        _local_article_cache[collection_name] = articles
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(_local_article_cache, f, default=str, ensure_ascii=False)

        print(f"📦 Loaded {len(articles)} articles from Firestore server.")
        return articles

    except (ResourceExhausted, RetryError, GoogleAPICallError) as e:
        print(f"⚠️ Firestore server quota exceeded: {e}. Trying cache fetch...")

        # Mark quota hit
        _last_quota_hit = datetime.utcnow()

        try:
            # Fetch explicitly from Firestore cache
            docs = (
                db.collection(collection_name)
                .order_by("published_at", direction=firestore.Query.DESCENDING)
                .limit(limit)
                .get()
            )
            articles = [doc.to_dict() for doc in docs]

            # Update local cache
            _local_article_cache[collection_name] = articles
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(_local_article_cache, f, default=str, ensure_ascii=False)

            print(f"📦 Loaded {len(articles)} articles from Firestore LOCAL CACHE ✅")
            return articles

        except GoogleAPICallError as e2:
            print(f"❌ Failed to fetch from Firestore cache: {e2}")
            # Fallback to saved JSON cache
            return _local_article_cache.get(collection_name, [])

def save_articles_to_firebase(collection_name: str, articles: list, days_to_keep: int = 7):
    """Save articles efficiently with duplicates, caching, and pruning."""
    global _last_quota_hit, _local_article_cache
    db = get_db()
    saved_count = 0

    if not articles:
        print("ℹ️ No articles to save.")
        return 0

    # Check recent quota hit
    if _last_quota_hit and datetime.utcnow() - _last_quota_hit < _quota_cooldown:
        print("⚠️ Skipping writes due to recent Firestore quota hit.")
        return _local_article_cache.get(collection_name, [])

    # Ensure valid timestamps
    for article in articles:
        if "published_at" not in article or not article["published_at"]:
            article["published_at"] = datetime.utcnow()
        elif isinstance(article["published_at"], str):
            try:
                article["published_at"] = datetime.fromisoformat(article["published_at"].replace('Z', '+00:00'))
            except:
                article["published_at"] = datetime.utcnow()

    # Generate doc IDs
    def make_doc_id(url: str):
        return hashlib.sha256(url.encode()).hexdigest()[:40] if url else str(time.time())

    # Check duplicates (limited to first 50 URLs)
    urls = [a.get("url") for a in articles if a.get("url")]
    existing_docs = db.collection(collection_name).where("url", "in", urls[:50]).stream() if urls else []
    existing_urls = {d.to_dict().get("url") for d in existing_docs}
    new_articles = [a for a in articles if a.get("url") not in existing_urls]

    if not new_articles:
        print("ℹ️ No new articles to save (all duplicates).")
        return 0

    # Batch write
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
            time.sleep(0.2)

        # Update local cache
        _local_article_cache[collection_name] = get_latest_articles_from_firestore(collection_name)
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(_local_article_cache, f, default=str, ensure_ascii=False)

    except (ResourceExhausted, RetryError, GoogleAPICallError) as e:
        print(f"⚠️ Firestore quota exceeded after {saved_count} writes: {e}")
        _last_quota_hit = datetime.utcnow()
        return _local_article_cache.get(collection_name, [])

    print(f"✅ Saved {saved_count} new articles.")
    # Prune old articles
    prune_old_articles(collection_name, days=days_to_keep)

    return saved_count

# --- User profile and interactions
def save_user_profile(user_data):
    db = get_db()
    uid = user_data["uid"]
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
    print(f"👤 User profile saved for UID: {uid}")
    return True

def get_user_profile(uid):
    db = get_db()
    doc = db.collection("users").document(uid).get()
    return doc.to_dict() if doc.exists else None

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
    db = get_db()
    cutoff = datetime.utcnow() - timedelta(days=days)
    old_docs = db.collection(collection_name).where("published_at", "<", cutoff).stream()
    batch = db.batch()
    deleted_count = 0
    for doc in old_docs:
        batch.delete(doc.reference)
        deleted_count += 1
        if deleted_count % 500 == 0:
            batch.commit()
            batch = db.batch()
    if deleted_count % 500 != 0:
        batch.commit()
    print(f"🗑️ Pruned {deleted_count} old articles older than {days} days.")