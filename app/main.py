from fastapi import FastAPI
from app.routers import news

app = FastAPI()

# inclure ton endpoint
app.include_router(news.router, prefix="/api", tags=["news"])

@app.get("/")
def root():
    return {"message": "🚀 NewsBot API is running!"}
