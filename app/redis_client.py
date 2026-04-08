# ============================================================
# STEP 1: Redis Caching Layer
# ============================================================
# WHY Redis: Calling the OpenWeatherMap API for every request is
# slow (~300ms per call) and wastes our free API quota.
#
# Redis is an in-memory key-value store — it's FAST (sub-ms reads).
# We cache weather data for 5 minutes so repeated lookups for the
# same city are instant.
#
# In Kubernetes, Redis runs in its own Pod. We connect using the
# Service name "redis-service" as the hostname (K8s DNS resolves
# this within the namespace).
# ============================================================

import os
import json
import redis.asyncio as redis
from dotenv import load_dotenv

load_dotenv()

# WHY module-level: One Redis connection pool shared across the app.
_redis: redis.Redis = None

# WHY 300 seconds: Weather doesn't change every second. 5 minutes
# is a good balance between freshness and API quota savings.
CACHE_TTL = 300  # 5 minutes in seconds


async def connect_redis():
    """Open a connection to Redis.

    WHY async: We use redis.asyncio so Redis calls don't block
    the FastAPI event loop. The REDIS_URL points to the Redis
    Service in Kubernetes (injected via ConfigMap).
    """
    global _redis

    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    _redis = redis.from_url(redis_url, decode_responses=True)

    # WHY ping: Verify the connection works on startup rather than
    # discovering it's broken when the first request comes in.
    await _redis.ping()


async def close_redis():
    """Close the Redis connection on shutdown."""
    global _redis
    if _redis:
        await _redis.close()


async def get_cached_weather(city: str) -> dict | None:
    """Try to get cached weather data for a city.

    WHY: Before calling the external API, check if we already
    have recent data. Returns None if not cached (cache miss).

    The key format is "weather:{city}" in lowercase so
    "London" and "london" hit the same cache entry.
    """
    if not _redis:
        return None

    key = f"weather:{city.lower()}"
    data = await _redis.get(key)

    if data:
        # WHY json.loads: Redis stores strings, not Python dicts.
        # We serialized with json.dumps when caching, now deserialize.
        return json.loads(data)

    return None


async def cache_weather(city: str, data: dict):
    """Cache weather data for a city with a TTL (time-to-live).

    WHY TTL: The data auto-expires after 5 minutes. This means
    we never serve stale data and don't need manual cache cleanup.
    Redis handles expiration automatically.
    """
    if not _redis:
        return

    key = f"weather:{city.lower()}"
    # WHY json.dumps: Convert Python dict to JSON string for Redis storage.
    await _redis.set(key, json.dumps(data), ex=CACHE_TTL)
