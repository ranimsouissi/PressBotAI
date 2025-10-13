from fastapi import APIRouter
from fastapi.responses import RedirectResponse
from app.core import firebase
import os

router = APIRouter(prefix="/auth", tags=["auth"])

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
FRONTEND_URL = "http://localhost:3000"  # React app URL
REDIRECT_URI = "http://localhost:8000/auth/callback"

@router.get("/login")
def login():
    oauth_url = (
        "https://accounts.google.com/o/oauth2/v2/auth"
        f"?client_id={GOOGLE_CLIENT_ID}"
        f"&response_type=code"
        f"&scope=openid%20email%20profile"
        f"&redirect_uri={REDIRECT_URI}"
    )
    return RedirectResponse(oauth_url)

@router.get("/callback")
def callback(code: str):
    tokens = firebase.exchange_google_code_for_tokens(code)
    user_info = firebase.get_user_info_from_token(tokens["id_token"])

    # Redirect to frontend with user info in query params
    return RedirectResponse(
        f"{FRONTEND_URL}?uid={user_info['uid']}&name={user_info['name']}&email={user_info['email']}"
    )
