# backend/app/models/interaction.py
from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class UserInteraction(BaseModel):
    uid: str                       # User ID
    article_id: str                # Link or document ID of the article
    type: str                      # "click", "like", "share", "watch", etc.
    timestamp: Optional[datetime] = datetime.utcnow()
    duration: Optional[float] = None  # for videos (seconds watched)
    feedback: Optional[str] = None    # optional comment
