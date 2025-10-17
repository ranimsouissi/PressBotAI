# app/services/rag_pipeline.py
import os
from typing import List, Dict
from datetime import datetime, timedelta
from firebase_admin import firestore
from langchain.vectorstores import Chroma
from langchain.embeddings import OllamaEmbeddings
from langchain.chat_models import Ollama
from app.routes.rag_routes import detect_lang
from app.services.chroma_store import CHROMA_DIR, CHROMA_COLLECTION

db = firestore.client()


# ---------------------------
# Time Detection
# ---------------------------
def detect_time_context(question: str) -> str:
    """
    Detect if user is asking about recent news.
    Returns one of: "today", "yesterday", "recent", or "".
    """
    q = question.lower()
    if any(w in q for w in ["today", "now", "tonight"]):
        return "today"
    elif "yesterday" in q:
        return "yesterday"
    elif any(w in q for w in ["recent", "latest", "this week"]):
        return "recent"
    return ""


def fetch_recent_news(time_frame: str = "today", limit: int = 5) -> List[Dict]:
    """
    Fetch recent RSS news from Firestore based on timeframe.
    Assumes 'published_at' is a Firestore timestamp.
    """
    now = datetime.utcnow()
    if time_frame == "today":
        since = now - timedelta(hours=24)
    elif time_frame == "yesterday":
        since = now - timedelta(days=1)
    else:  # recent = last 7 days
        since = now - timedelta(days=7)

    news_ref = db.collection("rss_news")
    docs = news_ref.where("published_at", ">=", since).order_by("published_at", direction=firestore.Query.DESCENDING).limit(limit).stream()

    articles = []
    for doc in docs:
        data = doc.to_dict()
        articles.append({
            "title": data.get("title"),
            "summary": data.get("summary"),
            "source": data.get("source"),
            "url": data.get("url"),
            "published_at": data.get("published_at").isoformat() if data.get("published_at") else None
        })
    return articles


# ---------------------------
# RAG Pipeline
# ---------------------------
class RAGPipeline:
    def __init__(self, top_k: int = 5):
        self.top_k = top_k

        # 1️⃣ Embeddings
        self.embeddings = OllamaEmbeddings(model="nomic-embed-text")

        # 2️⃣ Load Chroma vectorstore
        self.vectorstore = Chroma(
            collection_name=CHROMA_COLLECTION,
            embedding_function=self.embeddings,
            persist_directory=CHROMA_DIR,
        )

        # 3️⃣ Retriever
        self.retriever = self.vectorstore.as_retriever(search_kwargs={"k": self.top_k})

        # 4️⃣ LLM
        self.llm = Ollama(model="qwen2.5:3b-instruct")

        # Time hint mapping for readable prompts
        self.time_hint_map = {
            "today": "today",
            "yesterday": "yesterday",
            "recent": "recent news"
        }

    def _build_prompt(self, question: str, context: str, lang: str, time_hint: str = "") -> str:
        hint_text = f"The following articles come from {self.time_hint_map.get(time_hint, '')}.\n" if time_hint else ""
        if lang == "fr":
            if time_hint:
                hint_text = f"Les articles ci-dessous proviennent de {self.time_hint_map.get(time_hint, '')}.\n"
            return f"""
Tu es PressBot, assistant d’actualité fiable.
{hint_text}
Répond uniquement à partir du CONTEXTE fourni.
Si le contexte est insuffisant, dis-le clairement.
Style: 3-5 puces max, phrases courtes, pas d’opinion.

CONTEXTE:
{context}

Question: {question}

Réponds en français et ajoute une section 'Sources' avec références [1], [2], ...
"""
        else:
            return f"""
You are PressBot, a reliable news assistant.
{hint_text}
Answer ONLY from the provided CONTEXT.
If context is insufficient, say so clearly.
Style: short, bullet points, 3-5 max, factual only.

CONTEXT:
{context}

Question: {question}

Answer in English and add a 'Sources' section with references [1], [2], ...
"""

    def query(self, question: str) -> Dict:
        question = question.strip()
        if not question:
            return {"answer": "Veuillez poser une question.", "sources": []}

        lang = detect_lang(question)
        time_frame = detect_time_context(question)
        is_recent = bool(time_frame)

        # Step 1: Fetch recent RSS if needed
        extra_context = ""
        recent_sources = []
        if is_recent:
            articles = fetch_recent_news(time_frame)
            if articles:
                seen_urls = set()
                for i, a in enumerate(articles, start=1):
                    if a["url"] in seen_urls:
                        continue
                    extra_context += f"[{i}] {a['title']} — {a['summary']}\n"
                    recent_sources.append({
                        "title": a["title"],
                        "url": a["url"],
                        "source": a["source"],
                        "date": a["published_at"]
                    })
                    seen_urls.add(a["url"])
            else:
                extra_context = "No fresh RSS news available."

        # Step 2: Retrieve from Chroma vectorstore
        docs = self.retriever.get_relevant_documents(question)

        # Step 3: Build full context
        context_lines = []
        sources = []
        seen_urls = {s["url"] for s in recent_sources}
        for i, doc in enumerate(docs, start=1):
            text = getattr(doc, "page_content", str(doc))
            meta = getattr(doc, "metadata", {})
            context_lines.append(f"[{i}] {text}")
            url = meta.get("url")
            if url and url not in seen_urls:
                sources.append({
                    "title": meta.get("title", ""),
                    "url": url,
                    "source": meta.get("source", ""),
                    "date": meta.get("date", "")
                })
                seen_urls.add(url)

        full_context = "\n".join(filter(None, [extra_context] + context_lines))

        if not full_context.strip():
            return {"answer": "Aucun contexte trouvé." if lang == "fr" else "No context found.", "sources": []}

        # Step 4: Build prompt with time hint
        prompt = self._build_prompt(question, full_context.strip(), lang, time_hint=time_frame)

        # Step 5: Generate answer
        try:
            answer = self.llm.predict(prompt).strip()
        except Exception as e:
            answer = "Error generating answer."
            print(f"LLM error: {e}")

        MAX_CHARS = 1800
        if len(answer) > MAX_CHARS:
            answer = answer[:MAX_CHARS].rsplit("\n", 1)[0].rstrip()

        all_sources = (recent_sources + sources)[:self.top_k]
        return {"answer": answer, "sources": all_sources}
