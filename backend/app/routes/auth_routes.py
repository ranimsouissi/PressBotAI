# app/routes/auth_routes.py
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, JSONResponse
import requests, os
from dotenv import load_dotenv
from app.core.firebase import save_user_profile, get_user_info_from_token

load_dotenv()

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI", "http://localhost:8000/auth/callback")

router = APIRouter(prefix="/auth", tags=["auth"])

# In-memory sessions for demo (replace with proper JWT/session in production)
sessions = {}

@router.get("/login")
def login():
    oauth_url = (
        f"https://accounts.google.com/o/oauth2/v2/auth?"
        f"client_id={GOOGLE_CLIENT_ID}"
        f"&redirect_uri={REDIRECT_URI}"
        f"&response_type=code"
        f"&scope=openid%20email%20profile"
    )
    return RedirectResponse(oauth_url)

@router.get("/callback")
def callback(request: Request):
    code = request.query_params.get("code")
    if not code:
        return JSONResponse({"error": "No code provided"}, status_code=400)

    # Exchange code for tokens
    token_res = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "redirect_uri": REDIRECT_URI,
            "grant_type": "authorization_code"
        }
    ).json()

    id_token_str = token_res.get("id_token")
    if not id_token_str:
        return JSONResponse({"error": "Failed to get ID token", "details": token_res}, status_code=400)

    # Get user info from Google
    user_info = get_user_info_from_token(id_token_str)

    # Save user to Firestore
    save_user_profile(user_info)

    # Save session (demo)
    sessions[user_info["uid"]] = user_info

    # Redirect frontend with UID
    return RedirectResponse(f"http://localhost:3000/?uid={user_info['uid']}")

@router.get("/me")
def me(uid: str = None):
    if not uid or uid not in sessions:
        return JSONResponse({"error": "Not logged in"}, status_code=401)
    return sessions[uid]

@router.post("/logout")
def logout(uid: str):
    sessions.pop(uid, None)
    return {"ok": True}
