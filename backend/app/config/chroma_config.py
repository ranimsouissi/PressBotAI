"""
Shared Chroma configuration
"""
import os

# Chroma settings
CHROMA_PERSIST_DIR = os.getenv("CHROMA_DIR", "chroma_data")
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "pressbot_rag")

# Embedding model
EMBEDDING_MODEL = "nomic-embed-text"

# LLM model
LLM_MODEL = "qwen2.5:3b-instruct"

# Sync settings
SYNC_INTERVAL_MINUTES = 30
SYNC_STATE_FILE = "last_sync.txt"