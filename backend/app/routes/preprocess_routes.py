from fastapi import APIRouter, Body
from app.services.preprocessing_service import NewsPreprocessor

router = APIRouter()
preprocessor = NewsPreprocessor()

@router.post("/preprocess")
def preprocess_article(data: dict = Body(...)):
    text = data.get("text", "")
    result = preprocessor.preprocess(text)
    return {"preprocessed_text": result["final_text"], "tokens": result["tokens"]}
