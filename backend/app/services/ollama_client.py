# app/services/ollama_client.py
import os, time, requests
from typing import List

OLLAMA_URL  = os.getenv("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
CHAT_MODEL  = os.getenv("OLLAMA_CHAT_MODEL",  "gemma3:1b")

# Réseau / perf
REQ_TIMEOUT_S = 30
RETRIES = 3
BACKOFF_S = 1.5

# Génération (latence ↓)
NUM_CTX = 3072
NUM_PREDICT = 320
TEMPERATURE = 0.1

_session = requests.Session()

def _post_json(path: str, payload: dict) -> dict:
    url = f"{OLLAMA_URL}{path}"
    last = None
    for attempt in range(1, RETRIES + 1):
        try:
            r = _session.post(url, json=payload, timeout=REQ_TIMEOUT_S)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            last = e
            if attempt < RETRIES:
                time.sleep(BACKOFF_S * attempt)
            else:
                raise

def embed_text(text: str) -> List[float]:
    if not text:
        return []
    data = _post_json("/api/embeddings", {"model": EMBED_MODEL, "prompt": text})
    return data["embedding"]

def chat_completion(system: str, user: str) -> str:
    payload = {
        "model": CHAT_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user",   "content": user},
        ],
        "stream": False,
        "options": {
            "temperature": TEMPERATURE,
            "num_ctx": NUM_CTX,
            "num_predict": NUM_PREDICT,
            "seed": 42,
        },
        "keep_alive": "5m",
    }
    data = _post_json("/api/chat", payload)
    return data["message"]["content"]
