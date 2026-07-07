import asyncio
import os
import time
import uuid
from typing import Dict, Set, Tuple
 
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
 
# ---------------------------------------------------------------------------
# Assigned values
# ---------------------------------------------------------------------------
ASSIGNED_ORIGIN = "https://app-akcqcx.example.com"
RATE_LIMIT = 13
WINDOW_SECONDS = 10
EMAIL = "24f1000967@ds.study.iitm.ac.in"
 
# Extra origins (e.g. the exam/grader page) can be added without a code change
# by setting EXTRA_ALLOWED_ORIGINS as a comma-separated env var on your host.
_extra = os.environ.get("EXTRA_ALLOWED_ORIGINS", "")
ALLOWED_ORIGINS: Set[str] = {ASSIGNED_ORIGIN} | {
    o.strip() for o in _extra.split(",") if o.strip()
}
 
app = FastAPI()
 
# ---------------------------------------------------------------------------
# Rate limiting state: client_id -> (window_start_epoch, count)
# ---------------------------------------------------------------------------
rate_buckets: Dict[str, Tuple[float, int]] = {}
_rl_lock = asyncio.Lock()
 
 
@app.middleware("http")
async def middleware_stack(request: Request, call_next):
    origin = request.headers.get("origin")
    print(f"[DEBUG] Incoming request: method={request.method} path={request.url.path} origin={origin!r}", flush=True)
    is_allowed_origin = origin in ALLOWED_ORIGINS
 
    # ---- Request-context: resolve request_id up front ----
    incoming_id = request.headers.get("x-request-id")
    request_id = incoming_id if incoming_id else str(uuid.uuid4())
    request.state.request_id = request_id
 
    # ---- Preflight handling ----
    if request.method == "OPTIONS" and "access-control-request-method" in {
        k.lower() for k in request.headers.keys()
    }:
        headers = {"X-Request-ID": request_id}
        if is_allowed_origin:
            headers["Access-Control-Allow-Origin"] = origin
            headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
            headers["Access-Control-Allow-Headers"] = "*"
            headers["Vary"] = "Origin"
        return JSONResponse(content={}, status_code=200, headers=headers)
 
    # ---- Rate limiting (skip for preflight, already returned above) ----
    client_id = request.headers.get("x-client-id", "anonymous")
    now = time.time()
    async with _rl_lock:
        window_start, count = rate_buckets.get(client_id, (now, 0))
        if now - window_start >= WINDOW_SECONDS:
            window_start, count = now, 0
 
        if count >= RATE_LIMIT:
            retry_after = max(1, int(WINDOW_SECONDS - (now - window_start)) + 1)
            headers = {
                "Retry-After": str(retry_after),
                "X-Request-ID": request_id,
            }
            if is_allowed_origin:
                headers["Access-Control-Allow-Origin"] = origin
                headers["Access-Control-Expose-Headers"] = "Retry-After, X-Request-ID"
                headers["Vary"] = "Origin"
            return JSONResponse(
                status_code=429,
                content={"detail": "rate limit exceeded"},
                headers=headers,
            )
 
        count += 1
        rate_buckets[client_id] = (window_start, count)
 
    # ---- Proceed to handler ----
    response = await call_next(request)
 
    response.headers["X-Request-ID"] = request_id
    if is_allowed_origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Expose-Headers"] = "X-Request-ID, Retry-After"
        response.headers["Vary"] = "Origin"
 
    return response
 
 
@app.get("/ping")
async def ping(request: Request):
    return {"email": EMAIL, "request_id": request.state.request_id}
 
 
@app.get("/")
async def root():
    return {"status": "ok"}
@app.get("/")
async def root():
    return {"status": "ok"}
