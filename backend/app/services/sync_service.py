# backend/app/services/sync_service.py
"""
Automated synchronization service to keep Chroma vectorstore fresh.
Runs every 30 minutes to fetch new articles from Firestore and embed them.
"""

from datetime import datetime, timedelta
from typing import List
import time
import re

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings
from langchain_chroma import Chroma
from langchain_core.documents import Document

from app.core import firebase
from app.config.chroma_config import (
    CHROMA_PERSIST_DIR,
    CHROMA_COLLECTION,
    EMBEDDING_MODEL,
    SYNC_STATE_FILE
)


class ChromaSyncService:
    """Service to synchronize Firestore articles with Chroma vectorstore"""
    
    def __init__(self):
        self.db = firebase.db
        self.embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL)
        self.vectorstore = None
        self._load_vectorstore()
        
    def _load_vectorstore(self):
        """Load or create Chroma vectorstore"""
        try:
            self.vectorstore = Chroma(
                persist_directory=CHROMA_PERSIST_DIR,
                embedding_function=self.embeddings,
                collection_name=CHROMA_COLLECTION
            )
            print("✅ Chroma vectorstore loaded")
        except Exception as e:
            print(f"⚠️ Failed to load vectorstore: {e}")
            # Create new vectorstore if it doesn't exist
            self.vectorstore = Chroma(
                persist_directory=CHROMA_PERSIST_DIR,
                embedding_function=self.embeddings,
                collection_name=CHROMA_COLLECTION
            )
            print("✅ New Chroma vectorstore created")
    
    def get_last_sync_time(self) -> datetime:
        """Read last sync timestamp from file"""
        try:
            with open(SYNC_STATE_FILE, 'r') as f:
                timestamp_str = f.read().strip()
                return datetime.fromisoformat(timestamp_str)
        except FileNotFoundError:
            # First sync - go back 7 days
            return datetime.utcnow() - timedelta(days=7)
        except Exception as e:
            print(f"⚠️ Error reading last sync time: {e}")
            return datetime.utcnow() - timedelta(days=7)
    
    def save_last_sync_time(self, timestamp: datetime):
        """Save sync timestamp to file"""
        try:
            with open(SYNC_STATE_FILE, 'w') as f:
                f.write(timestamp.isoformat())
            print(f"✅ Saved last sync time: {timestamp.isoformat()}")
        except Exception as e:
            print(f"⚠️ Error saving sync time: {e}")
    
    def _clean_html(self, text: str) -> str:
        """Remove HTML tags and clean text"""
        if not text:
            return ""
        # Remove HTML tags
        text = re.sub(r'<[^>]+>', '', text)
        # Decode HTML entities
        text = text.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
        text = text.replace('&quot;', '"').replace('&#39;', "'")
        # Clean whitespace
        text = re.sub(r'\s+', ' ', text).strip()
        return text
    
    def fetch_new_articles(self, since: datetime, limit: int = 500) -> List[Document]:
        """Fetch articles from Firestore published after 'since' timestamp"""
        print(f"🔹 Fetching articles since {since.isoformat()}")
        docs = []
        
        try:
            # Query Firestore for new articles
            articles_ref = (self.db.collection("rss_news")
                           .where("published_at", ">=", since.isoformat())
                           .order_by("published_at")
                           .limit(limit)
                           .stream())
            
            for article_doc in articles_ref:
                item = article_doc.to_dict()
                
                # Extract content
                text = item.get("content") or item.get("summary") or ""
                if not text.strip():
                    continue
                
                # Clean HTML tags
                text = self._clean_html(text)
                if not text.strip():
                    continue
                
                # Create LangChain Document
                doc = Document(
                    page_content=text,
                    metadata={
                        "title": item.get("title", "")[:250],
                        "url": item.get("link") or item.get("url") or "",
                        "source": item.get("source", "rss_news"),
                        "date": item.get("published", ""),
                        "firestore_id": article_doc.id
                    }
                )
                docs.append(doc)
            
            print(f"✅ Fetched {len(docs)} new articles from Firestore")
            return docs
            
        except Exception as e:
            print(f"❌ Error fetching articles: {e}")
            return []
    
    def split_documents(self, docs: List[Document]) -> List[Document]:
        """Split documents into chunks for embedding"""
        if not docs:
            return []
        
        print(f"🔹 Splitting {len(docs)} documents into chunks")
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=900,
            chunk_overlap=150,
            length_function=len,
            separators=["\n\n", "\n", ". ", " ", ""]
        )
        chunks = splitter.split_documents(docs)
        print(f"✅ Created {len(chunks)} chunks")
        return chunks
    
    def add_to_vectorstore(self, chunks: List[Document]):
        """Add document chunks to Chroma vectorstore"""
        if not chunks:
            print("⚠️ No chunks to add")
            return
        
        print(f"🔹 Adding {len(chunks)} chunks to Chroma...")
        try:
            # LangChain's add_documents handles embedding automatically
            self.vectorstore.add_documents(chunks)
            print(f"✅ Successfully added {len(chunks)} chunks to Chroma")
        except Exception as e:
            print(f"❌ Error adding to vectorstore: {e}")
            raise
    
    def prune_old_documents(self, days: int = 7):
        """Remove documents older than specified days"""
        print(f"🔹 Pruning documents older than {days} days...")
        try:
            cutoff = datetime.utcnow() - timedelta(days=days)
            
            # Get all documents with metadata
            all_docs = self.vectorstore.get(include=["metadatas"])
            
            ids_to_delete = []
            for doc_id, metadata in zip(all_docs["ids"], all_docs["metadatas"]):
                date_str = metadata.get("date", "")
                if date_str:
                    try:
                        doc_date = datetime.fromisoformat(date_str)
                        if doc_date < cutoff:
                            ids_to_delete.append(doc_id)
                    except Exception:
                        continue
            
            if ids_to_delete:
                self.vectorstore.delete(ids=ids_to_delete)
                print(f"✅ Pruned {len(ids_to_delete)} old documents")
            else:
                print("✅ No old documents to prune")
                
        except Exception as e:
            print(f"⚠️ Error pruning old documents: {e}")
    
    def sync(self) -> dict:
        """
        Main sync method: fetch new articles and embed them.
        Returns sync statistics.
        """
        start_time = time.time()
        print("=" * 60)
        print("🔄 Starting Chroma sync...")
        
        # Get last sync time
        last_sync = self.get_last_sync_time()
        print(f"📅 Last sync: {last_sync.isoformat()}")
        
        # Fetch new articles
        new_articles = self.fetch_new_articles(since=last_sync)
        
        if not new_articles:
            print("✅ No new articles to sync")
            elapsed = time.time() - start_time
            return {
                "status": "success",
                "new_articles": 0,
                "new_chunks": 0,
                "elapsed_seconds": round(elapsed, 2)
            }
        
        # Split into chunks
        chunks = self.split_documents(new_articles)
        
        # Add to vectorstore
        self.add_to_vectorstore(chunks)
        
        # Prune old documents
        self.prune_old_documents(days=7)
        
        # Update last sync time
        current_time = datetime.utcnow()
        self.save_last_sync_time(current_time)
        
        elapsed = time.time() - start_time
        print(f"✅ Sync completed in {elapsed:.2f}s")
        print("=" * 60)
        
        return {
            "status": "success",
            "new_articles": len(new_articles),
            "new_chunks": len(chunks),
            "elapsed_seconds": round(elapsed, 2),
            "last_sync": current_time.isoformat()
        }
    
    def get_vectorstore_stats(self) -> dict:
        """Get statistics about the vectorstore"""
        try:
            count = self.vectorstore._collection.count()
            return {
                "total_documents": count,
                "collection_name": CHROMA_COLLECTION,
                "persist_directory": CHROMA_PERSIST_DIR
            }
        except Exception as e:
            return {"error": str(e)}


# Singleton instance
_sync_service = None

def get_sync_service() -> ChromaSyncService:
    """Get or create singleton sync service instance"""
    global _sync_service
    if _sync_service is None:
        _sync_service = ChromaSyncService()
    return _sync_service