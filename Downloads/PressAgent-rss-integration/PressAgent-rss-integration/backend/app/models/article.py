from pydantic import BaseModel
from typing import Optional

class Article(BaseModel):
    source: str
    title: str
    link: str
    published: Optional[str] = None
    summary: Optional[str] = None
