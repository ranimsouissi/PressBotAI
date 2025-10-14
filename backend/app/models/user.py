# backend/app/models/user.py
from pydantic import BaseModel, EmailStr
from typing import List, Optional
from datetime import datetime

class UserProfile(BaseModel):
    uid: str                     # Firebase Auth user ID
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    age: Optional[int] = None
    language: Optional[str] = "en"  # e.g. "en", "fr", "ar"
    interests: Optional[List[str]] = []  # user-selected tags
    last_active: Optional[datetime] = datetime.utcnow()
