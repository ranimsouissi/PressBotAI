# backend/app/core/firebase.py
import os
import re
from datetime import datetime

import requests
from dotenv import load_dotenv
import firebase_admin
from firebase_admin import credentials, firestore
from google.oauth2 import id_token
from google.auth.transport import requests as grequests

# --- Load environment variables
load_dotenv()
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
REDIRECT_URI = "http://localhost:8000/auth/callback"

print("GOOGLE_CLIENT_ID loaded:", GOOGLE_CLIENT_ID)

# --- Initialize Firebase Admin SDK
cred = credentials.Certificate("firebase/serviceAccountKey.json")
firebase_admin.initialize_app(cred)
db = firestore.client()

# --- Google OAuth functions
def exchange_google_code_for_tokens(code: str):
    """
    Exchange the OAuth code for access and ID tokens
    """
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
    """
    Decode the ID token and return basic user info
    """
    idinfo = id_token.verify_oauth2_token(id_token_str, grequests.Request(), GOOGLE_CLIENT_ID)
    return {
        "uid": idinfo["sub"],
        "email": idinfo.get("email"),
        "name": idinfo.get("name"),
        "picture": idinfo.get("picture")
    }

# --- Firestore utility functions
def save_articles_to_firebase(collection_name, articles):
    print(f"🗂️  Saving {len(articles)} articles to Firestore collection: {collection_name}")
    for article in articles:
        raw_id = article.get("link") or article.get("title", "untitled")
        doc_id = re.sub(r'[^a-zA-Z0-9_-]', "_", raw_id)[:200]
        db.collection(collection_name).document(doc_id).set(article)
    print(f"✅ Saved {len(articles)} documents to '{collection_name}'")

# --- User Management
def save_user_profile(user_data):
    """
    Save or update user profile in Firestore.
    Ensures interests are properly saved as an array.
    """
    uid = user_data["uid"]
    
    # Convert datetime strings to Firestore timestamps if needed
    if isinstance(user_data.get("last_active"), str):
        try:
            user_data["last_active"] = datetime.fromisoformat(user_data["last_active"].replace('Z', '+00:00'))
        except:
            user_data["last_active"] = datetime.utcnow()
    else:
        user_data["last_active"] = datetime.utcnow()
    
    # Ensure created_at exists
    if "created_at" not in user_data or user_data["created_at"] is None:
        user_data["created_at"] = datetime.utcnow()
    elif isinstance(user_data.get("created_at"), str):
        try:
            user_data["created_at"] = datetime.fromisoformat(user_data["created_at"].replace('Z', '+00:00'))
        except:
            user_data["created_at"] = datetime.utcnow()
    
    # Ensure interests is a list (not None)
    if "interests" not in user_data or user_data["interests"] is None:
        user_data["interests"] = []
    
    # Save to Firestore
    db.collection("users").document(uid).set(user_data, merge=True)
    print(f"👤 User profile saved for UID: {uid} with interests: {user_data.get('interests', [])}")
    return True

def get_user_profile(uid):
    doc = db.collection("users").document(uid).get()
    return doc.to_dict() if doc.exists else None

# --- User Interaction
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