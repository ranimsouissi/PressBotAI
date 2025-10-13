# backend/app/core/firebase.py
import firebase_admin
from firebase_admin import credentials, firestore
import re
from datetime import datetime
# Initialize Firebase Admin SDK
cred = credentials.Certificate("firebase/serviceAccountKey.json")
firebase_admin.initialize_app(cred)
db = firestore.client()
import requests
import os
from google.oauth2 import id_token
from google.auth.transport import requests as grequests

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
REDIRECT_URI = "http://localhost:8000/auth/callback"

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
    return r.json()

def get_user_info_from_token(id_token_str: str):
    idinfo = id_token.verify_oauth2_token(id_token_str, grequests.Request(), GOOGLE_CLIENT_ID)
    return {
        "uid": idinfo["sub"],
        "email": idinfo.get("email"),
        "name": idinfo.get("name"),
        "picture": idinfo.get("picture")
    }

def save_articles_to_firebase(collection_name, articles):
    print(f"🗂️  Saving {len(articles)} articles to Firestore collection: {collection_name}")
    for article in articles:
        raw_id = article.get("link") or article.get("title", "untitled")
        doc_id = re.sub(r'[^a-zA-Z0-9_-]', "_", raw_id)[:200]
        db.collection(collection_name).document(doc_id).set(article)
    print(f"✅ Saved {len(articles)} documents to '{collection_name}'")
# 🧩 New Functions for User Management
def save_user_profile(user_data):
    uid = user_data["uid"]
    user_data["last_active"] = datetime.utcnow()
    db.collection("users").document(uid).set(user_data, merge=True)
    print(f"👤 User profile saved for UID: {uid}")
    return True

def get_user_profile(uid):
    doc = db.collection("users").document(uid).get()
    if doc.exists:
        return doc.to_dict()
    return None
# 🧩 New Functions for User Interaction
def save_user_interaction(interaction):
    uid = interaction["uid"]
    article_id = interaction["article_id"]
    doc_id = re.sub(r'[^a-zA-Z0-9_-]', "_", article_id)[:200]
    path = f"users/{uid}/interactions/{doc_id}"
    db.document(path).set(interaction)
    print(f"📊 Interaction saved for user {uid} → {interaction['type']} ({article_id})")
    return True

def get_user_interactions(uid):
    docs = db.collection(f"users/{uid}/interactions").stream()
    return [doc.to_dict() for doc in docs]
