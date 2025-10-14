from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Dict
import time

from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings
from langchain.vectorstores import Chroma

from langdetect import detect, DetectorFactory
DetectorFactory.seed = 0

from app.services.llm_engine import LLMEngine
from app.core import firebase

router = APIRouter(prefix="/rag", tags=["rag"])

# ---------------------------
# Config
# ---------------------------
CHROMA_PERSIST_DIR = "chroma_data"
CHROMA_COLLECTION = "pressbot_rag"

# ---------------------------
# Utils
# ---------------------------
def chunk_text(txt: str, size: int = 900, overlap: int = 150) -> List[str]:
    print(f"🔹 Chunking text of length {len(txt)}")
    if not txt:
        return []
    out, step = [], max(1, size - overlap)
    for i in range(0, len(txt), step):
        out.append(txt[i:i + size])
        if i + size >= len(txt):
            break
    print(f"🔹 Created {len(out)} chunks")
    return out

def detect_lang_safe(text: str) -> str:
    try:
        lang = detect(text)
        print(f"🔹 Detected language: {lang}")
        if lang.startswith("fr"):
            return "fr"
        else:
            return "en"
    except Exception:
        print("⚠️ Language detection failed, defaulting to English")
        return "en"

# ---------------------------
# Schemas
# ---------------------------
class IngestReq(BaseModel):
    source: str = "rss_news"
    limit: int = 200

class IngestResp(BaseModel):
    indexed_chunks: int

class QueryReq(BaseModel):
    question: str
    top_k: int = 5

class QueryResp(BaseModel):
    answer: str
    sources: List[Dict]

# ---------------------------
# Document Loading
# ---------------------------
def load_documents_from_firestore(source="rss_news", limit=200):
    print(f"🔹 Loading documents from Firebase collection '{source}' (limit={limit})")
    docs = []
    db = firebase.db
    streams = db.collection(source).limit(limit).stream()
    for d in streams:
        item = d.to_dict() or {}
        text = item.get("content") or item.get("summary") or ""
        if not text.strip():
            continue
        docs.append({
            "page_content": text,
            "metadata": {
                "title": item.get("title", ""),
                "url": item.get("link") or item.get("url") or "",
                "source": source,
                "date": item.get("published") or ""
            }
        })
    print(f"🔹 Loaded {len(docs)} documents")
    return docs

def split_documents(docs, chunk_size=900, overlap=150):
    print(f"🔹 Splitting {len(docs)} documents into chunks")
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=overlap)
    chunks = splitter.split_documents(docs)
    print(f"🔹 Total chunks created: {len(chunks)}")
    return chunks

# ---------------------------
# Chroma Vectorstore
# ---------------------------
def create_chroma_vectorstore(source="rss_news", limit=200):
    docs = split_documents(load_documents_from_firestore(source, limit))
    embeddings = OllamaEmbeddings(model="nomic-embed-text")

    print(f"🔹 Creating Chroma vectorstore with {len(docs)} chunks")
    vectorstore = Chroma.from_documents(
        documents=docs,
        embedding=embeddings,
        persist_directory=CHROMA_PERSIST_DIR,
        collection_name=CHROMA_COLLECTION
    )
    vectorstore.persist()
    print(f"✅ Chroma vectorstore persisted at {CHROMA_PERSIST_DIR}")
    return vectorstore

def load_chroma_retriever(k=5):
    print(f"🔹 Loading Chroma retriever (top_k={k})")
    embeddings = OllamaEmbeddings(model="nomic-embed-text")
    vectorstore = Chroma(
        persist_directory=CHROMA_PERSIST_DIR,
        embedding_function=embeddings,
        collection_name=CHROMA_COLLECTION
    )
    return vectorstore.as_retriever(search_kwargs={"k": k})

# ---------------------------
# FastAPI Endpoints
# ---------------------------
@router.post("/ingest", response_model=IngestResp)
def rag_ingest(req: IngestReq):
    print(f"🚀 Ingest request: source={req.source}, limit={req.limit}")
    try:
        vectorstore = create_chroma_vectorstore(source=req.source, limit=req.limit)
        num_chunks = len(vectorstore._collection.get()["metadatas"])
        print(f"✅ Ingest completed: {num_chunks} chunks indexed")
        return IngestResp(indexed_chunks=num_chunks)
    except Exception as e:
        print(f"❌ Ingest failed: {e}")
        return IngestResp(indexed_chunks=0)

@router.post("/query", response_model=QueryResp)
def rag_query(req: QueryReq):
    print(f"🚀 Query request: {req.question}")
    if not req.question.strip():
        return QueryResp(answer="Veuillez poser une question.", sources=[])

    lang = detect_lang_safe(req.question)
    retriever = load_chroma_retriever(k=req.top_k)

    try:
        start_time = time.time()
        docs = retriever.get_relevant_documents(req.question)
        print(f"🔹 Retrieved {len(docs)} relevant documents")

        # Show which documents are used
        print("📄 Sources being used for this query:")
        for i, doc in enumerate(docs, start=1):
            meta = getattr(doc, "metadata", {})
            title = meta.get("title", "Unknown")
            url = meta.get("url", "")
            source = meta.get("source", "")
            print(f"  [{i}] {title} — {source} · {url}")

        # Build context
        context_parts, total_length = [], 0
        max_context_length = 1500
        for doc in docs:
            content = doc.page_content
            if total_length + len(content) <= max_context_length:
                context_parts.append(content)
                total_length += len(content)
            else:
                remaining = max_context_length - total_length
                if remaining > 50:
                    context_parts.append(content[:remaining])
                break

        context = "\n\n".join(context_parts)
        print(f"🔹 Context length: {len(context)} characters")

        # Language-specific prompt
        if lang == "fr":
            prompt = f"""Tu es PressBot, assistant d’actualité.
NE PRODUIS QUE des informations présentes textuellement dans le CONTEXTE fourni.
Si le contexte est insuffisant, dis-le clairement.
Réponds en français, style concis en puces:

CONTEXTE:
{context}

Question: {req.question}

Réponse:"""
        else:
            prompt = f"""You are PressBot, a news assistant.
ONLY use information explicitly in the CONTEXT.
Answer in English, concise bullet points:

CONTEXT:
{context}

Question: {req.question}

Answer:"""

        llm = LLMEngine(provider="ollama", model="qwen2.5:3b-instruct")
        try:
            answer = llm.invoke(prompt)
            print("✅ LLM generated answer")
        except Exception:
            print("⚠️ LLM call failed, returning partial context")
            answer = f"Retrieved context (partial): {context[:500]}..."

        # Collect sources for response
        sources = []
        for doc in docs:
            meta = getattr(doc, "metadata", {})
            title = meta.get("title", "") or "Unknown"
            url = meta.get("url", "") or ""
            sources.append({"title": title, "url": url, "source": meta.get("source", "")})

        end_time = time.time()
        print(f"⏱ Query processed in {end_time - start_time:.2f}s")

        return QueryResp(answer=answer, sources=sources[:req.top_k])

    except Exception as e:
        print(f"❌ RAG query failed: {e}")
        return QueryResp(answer="Unable to retrieve information.", sources=[])