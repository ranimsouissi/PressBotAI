# app/core/metrics.py
import time
from starlette.middleware.base import BaseHTTPMiddleware

class TimingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        t0 = time.perf_counter()
        response = await call_next(request)
        dt = (time.perf_counter() - t0) * 1000  # ms
        path = request.url.path
        method = request.method
        # Log console (simple)
        print(f"[METRICS] {method} {path} {dt:.1f} ms")
        return response
