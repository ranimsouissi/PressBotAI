# backend/app/services/scheduler.py
"""
Background scheduler for automated Chroma synchronization.
Runs sync every 30 minutes using APScheduler.
"""

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from datetime import datetime
import atexit
from app.core import firebase

from app.services.sync_service import get_sync_service

db = firebase.get_db()

class SyncScheduler:
    """Manages background sync scheduling"""
    
    def __init__(self):
        self.scheduler = BackgroundScheduler()
        self.sync_service = get_sync_service()
        
    def sync_job(self):
        """Job that runs every 30 minutes"""
        print(f"\n{'='*60}")
        print(f"⏰ Scheduled sync triggered at {datetime.utcnow().isoformat()}")
        
        try:
            stats = self.sync_service.sync()
            print(f"✅ Sync completed: {stats['new_articles']} new articles, {stats['new_chunks']} chunks")
        except Exception as e:
            print(f"❌ Scheduled sync failed: {e}")
            import traceback
            traceback.print_exc()
        
        print(f"{'='*60}\n")
    
    def start(self):
        """Start the scheduler"""
        # Run sync immediately on startup
        print("🚀 Running initial sync on startup...")
        try:
            self.sync_job()
        except Exception as e:
            print(f"⚠️ Initial sync failed: {e}")
        
        # Schedule recurring sync every 30 minutes
        self.scheduler.add_job(
            func=self.sync_job,
            trigger=IntervalTrigger(minutes=30),
            id='chroma_sync',
            name='Sync Chroma with Firestore',
            replace_existing=True
        )
        
        self.scheduler.start()
        print("✅ Sync scheduler started (runs every 30 minutes)")
        
        # Ensure scheduler shuts down on exit
        atexit.register(lambda: self.scheduler.shutdown())
    
    def stop(self):
        """Stop the scheduler"""
        if self.scheduler.running:
            self.scheduler.shutdown()
            print("🛑 Sync scheduler stopped")


# Singleton instance
_scheduler = None

def get_scheduler() -> SyncScheduler:
    """Get or create singleton scheduler"""
    global _scheduler
    if _scheduler is None:
        _scheduler = SyncScheduler()
    return _scheduler


def start_sync_scheduler():
    """Start the background sync scheduler (call from main.py)"""
    scheduler = get_scheduler()
    scheduler.start()