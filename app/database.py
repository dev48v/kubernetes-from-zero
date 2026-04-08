# ============================================================
# STEP 1: MongoDB Connection
# ============================================================
# WHY: This module manages our MongoDB connection. We use the
# "motor" library because it's async — it won't block FastAPI
# while waiting for database responses.
#
# In Kubernetes, MongoDB runs in its own Pod. We connect to it
# using the Service name "mongodb-service" as the hostname
# (Kubernetes DNS resolves this automatically within the namespace).
# ============================================================

import os
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

# WHY: load_dotenv() reads .env file for LOCAL development.
# In Kubernetes, environment variables come from ConfigMap/Secret
# so this is a no-op (harmless, but useful for running without K8s).
load_dotenv()

# WHY module-level variables: We reuse ONE connection pool across
# the entire app. Creating a new connection per request would be
# slow and wasteful. These are set once on startup.
_client: AsyncIOMotorClient = None
_db = None


async def connect_db():
    """Open a connection pool to MongoDB.

    WHY async: motor is fully async, so we await the connection.
    The MONGODB_URL comes from environment variables — in Kubernetes
    this is injected from a ConfigMap via envFrom.
    """
    global _client, _db

    mongo_url = os.getenv("MONGODB_URL", "mongodb://localhost:27017/weather_logger")
    _client = AsyncIOMotorClient(mongo_url)
    _db = _client.get_default_database()


async def close_db():
    """Close the MongoDB connection pool on shutdown.

    WHY: Clean shutdown prevents connection leaks. Kubernetes sends
    SIGTERM to the container, which triggers FastAPI's shutdown
    hook, which calls this function.
    """
    global _client
    if _client:
        _client.close()


def get_collection(name: str):
    """Get a MongoDB collection by name.

    WHY a helper: Instead of accessing _db directly everywhere,
    this function provides a clean interface. If we ever need to
    add logging or switch databases, we change it in ONE place.
    """
    return _db[name]
