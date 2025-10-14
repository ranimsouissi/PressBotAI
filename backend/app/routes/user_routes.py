# backend/app/routes/user_routes.py
from fastapi import APIRouter, HTTPException
from app.models.user import UserProfile
from app.core import firebase

router = APIRouter()

@router.post("/users/register")
def register_user(user: UserProfile):
    """Register or update user profile"""
    try:
        firebase.save_user_profile(user.dict())
        return {"message": "User registered successfully", "uid": user.uid}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/users/{uid}")
def get_user(uid: str):
    """Get user profile"""
    user = firebase.get_user_profile(uid)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@router.get("/users/{uid}/preferences")
def get_user_preferences(uid: str):
    """Get user preferences and interaction history"""
    user = firebase.get_user_profile(uid)
    interactions = firebase.get_user_interactions(uid)
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return {
        "user": user,
        "interactions": interactions,
        "preferences": user.get("preferences", {})
    }