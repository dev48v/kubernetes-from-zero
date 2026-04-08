# ============================================================
# STEP 1: FastAPI Application Entry Point
# ============================================================
# WHY: This is the "front door" of our API. FastAPI handles
# incoming HTTP requests, validates data, and returns responses.
# The lifespan hook connects to MongoDB and Redis on startup,
# and cleanly disconnects on shutdown.
#
# This app was built in Day 9 (Docker) — we're now deploying
# it to Kubernetes. The code is IDENTICAL because our app
# reads config from environment variables, and Kubernetes
# injects those via ConfigMap and Secret (instead of
# Docker Compose's environment: block).
# ============================================================

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# WHY: We import our own modules for database, cache, and routes.
# Each module has ONE job — this keeps the code organized.
from app.database import connect_db, close_db
from app.redis_client import connect_redis, close_redis
from app.routers import weather


# WHY asynccontextmanager: FastAPI's "lifespan" pattern lets us
# run code on startup (before `yield`) and shutdown (after `yield`).
# This is where we open and close database/cache connections.
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: connect to MongoDB + Redis. Shutdown: disconnect."""
    # --- STARTUP ---
    await connect_db()
    await connect_redis()
    print("Connected to MongoDB and Redis")

    yield  # App runs here, handling requests

    # --- SHUTDOWN ---
    await close_redis()
    await close_db()
    print("Disconnected from MongoDB and Redis")


# WHY: Create the FastAPI app with metadata for the auto-generated docs.
# Visit /docs in your browser to see the interactive Swagger UI.
app = FastAPI(
    title="Weather Logger API",
    description="A Kubernetes-deployed weather API — log, cache, and query weather data",
    version="1.0.0",
    lifespan=lifespan,
)

# WHY CORS: If a frontend app (running in a browser) tries to call
# this API, the browser blocks it unless we explicitly allow it.
# allow_origins=["*"] means "allow requests from any domain".
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# WHY: Register our weather router. All endpoints defined in
# weather.py will be available under the /weather prefix.
app.include_router(weather.router)


@app.get("/health")
async def health_check():
    """Health check endpoint — used by Kubernetes liveness and
    readiness probes to know if the Pod is alive and ready."""
    return {"status": "ok", "service": "weather-logger"}
