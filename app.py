"""Toy FastAPI service for the Module 11 Core Skills Drill.

Two endpoints (POST /echo, GET /sum) on an in-memory app. Your job:

  1. Declare three Prometheus metrics at module scope (requests_total,
     request_latency_seconds, inflight_requests).
  2. Implement three ASGI middlewares (RequestId, StructuredLogging, Metrics)
     and add them to the app in the correct order.
  3. Mount /metrics via prometheus_client.make_asgi_app().

The published Drill page is the canonical task list. The autograder verifies
the metrics surface, header behavior, and a JSON log line is emitted.
"""

import time
import uuid
import json
import logging
import contextvars
from fastapi import FastAPI, Request
from pydantic import BaseModel
from prometheus_client import Counter, Gauge, Histogram, make_asgi_app

logger = logging.getLogger("app")
logger.setLevel(logging.INFO)

# Declare requests_total Counter (labels: path, status) at module scope.
requests_total = Counter(
    "requests_total",
    "Total HTTP requests",
    ["path", "status"]
)

# Declare request_latency_seconds Histogram at module scope.
request_latency_seconds = Histogram(
    "request_latency_seconds",
    "Request latency in seconds",
    ["path"],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10]
)

# Declare inflight_requests Gauge (no labels) at module scope.
inflight_requests = Gauge(
    "inflight_requests",
    "In-flight requests"
)

# Declare a module-level ContextVar named request_id_var (default "").
request_id_var = contextvars.ContextVar("request_id_var", default="")


# Implement RequestIdMiddleware.
class RequestIdMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        req_id = uuid.uuid4().hex
        request_id_var.set(req_id)

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", req_id.encode("utf-8")))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_wrapper)


# Implement StructuredLoggingMiddleware.
class StructuredLoggingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        start_time = time.time()

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                latency_ms = (time.time() - start_time) * 1000
                log_line = {
                    "ts": time.time(),
                    "level": "INFO",
                    "request_id": request_id_var.get(),
                    "path": request.url.path,
                    "status": message["status"],
                    "latency_ms": latency_ms
                }
                logger.info(json.dumps(log_line))
            await send(message)

        await self.app(scope, receive, send_wrapper)


# Implement RequestIdMiddleware.
class RequestIdMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Optional: Can also skip metrics to be safe
        if scope.get("path", "").startswith("/metrics"):
            await self.app(scope, receive, send)
            return

        req_id = uuid.uuid4().hex
        request_id_var.set(req_id)

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", req_id.encode("utf-8")))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_wrapper)


# Implement StructuredLoggingMiddleware.
class StructuredLoggingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path", "").startswith("/metrics"):
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        start_time = time.time()

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                latency_ms = (time.time() - start_time) * 1000
                log_line = {
                    "ts": time.time(),
                    "level": "INFO",
                    "request_id": request_id_var.get(),
                    "path": request.url.path,
                    "status": message["status"],
                    "latency_ms": latency_ms
                }
                logger.info(json.dumps(log_line))
            await send(message)

        await self.app(scope, receive, send_wrapper)


# Implement MetricsMiddleware.
class MetricsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path", "").startswith("/metrics"):
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        inflight_requests.inc()
        start_time = time.time()

        try:
            async def send_wrapper(message):
                if message["type"] == "http.response.start":
                    elapsed = time.time() - start_time
                    status_code = str(message["status"])
                    path = request.url.path
                    
                    requests_total.labels(path=path, status=status_code).inc()
                    request_latency_seconds.labels(path=path).observe(elapsed)
                await send(message)

            await self.app(scope, receive, send_wrapper)
        finally:
            inflight_requests.dec()


class EchoRequest(BaseModel):
    message: str


app = FastAPI(title="M11 Drill — Toy FastAPI Service")


# Wire the three middlewares onto `app` in the correct order.
app.add_middleware(MetricsMiddleware)
app.add_middleware(StructuredLoggingMiddleware)
app.add_middleware(RequestIdMiddleware)


# Mount /metrics on `app` using make_asgi_app().
app.mount("/metrics", make_asgi_app())


# ---------------------------------------------------------------------------
# Endpoints (do not modify — these are what the autograder hits with traffic).
# ---------------------------------------------------------------------------


@app.post("/echo")
def echo(req: EchoRequest):
    return {"echo": req.message}


@app.get("/sum")
def sum_endpoint(a: int = 0, b: int = 0):
    return {"sum": a + b}