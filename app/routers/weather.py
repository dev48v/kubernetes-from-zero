# ============================================================
# STEP 1: Weather API Endpoints (Router)
# ============================================================
# WHY a router: FastAPI routers let us group related endpoints
# in one file. All weather-related routes live here, keeping
# main.py clean. The router is registered with a /weather prefix.
# ============================================================

from datetime import datetime, timezone
from bson import ObjectId
from fastapi import APIRouter, HTTPException

from app.database import get_collection
from app.schemas import WeatherRequest, WeatherResponse, StatsEntry
from app.weather_client import fetch_weather
from app.redis_client import get_cached_weather, cache_weather

# WHY prefix="/weather": All routes in this file start with /weather.
# So `@router.post("")` becomes POST /weather in the full URL.
router = APIRouter(prefix="/weather", tags=["Weather"])


def doc_to_response(doc: dict, cached: bool = False) -> WeatherResponse:
    """Convert a MongoDB document to a WeatherResponse schema.

    WHY: MongoDB stores _id as ObjectId (a binary type). We convert
    it to a string so it works in JSON. This helper avoids repeating
    this conversion in every endpoint.
    """
    return WeatherResponse(
        id=str(doc["_id"]),
        city=doc["city"],
        country=doc["country"],
        temperature=doc["temperature"],
        feels_like=doc["feels_like"],
        humidity=doc["humidity"],
        wind_speed=doc["wind_speed"],
        description=doc["description"],
        cached=cached,
        logged_at=doc["logged_at"],
    )


@router.post("", status_code=201)
async def log_weather(request: WeatherRequest):
    """Log current weather for a city.

    FLOW:
    1. Check Redis cache first (fast, sub-ms)
    2. If cache miss -> call OpenWeatherMap API (~300ms)
    3. Store result in MongoDB (permanent record)
    4. Cache result in Redis (for next 5 minutes)
    5. Return the weather data to the client

    WHY this order: Check cache BEFORE the API call to save time
    and API quota. Store in MongoDB AFTER so we have a permanent log.
    """
    collection = get_collection("weather_logs")

    # --- Step 1: Check Redis cache ---
    cached_data = await get_cached_weather(request.city)
    if cached_data:
        # WHY: Even for cached data, we still log it to MongoDB
        # so the stats endpoint has complete history.
        cached_data["logged_at"] = datetime.now(timezone.utc)
        result = await collection.insert_one(cached_data)
        cached_data["_id"] = result.inserted_id
        return doc_to_response(cached_data, cached=True)

    # --- Step 2: Cache miss -> call external API ---
    weather_data = await fetch_weather(request.city)

    # --- Step 3: Store in MongoDB ---
    weather_data["logged_at"] = datetime.now(timezone.utc)
    result = await collection.insert_one(weather_data)
    weather_data["_id"] = result.inserted_id

    # --- Step 4: Cache in Redis for next time ---
    # WHY: We cache the raw dict (without _id and logged_at) so
    # each future log gets its own unique ID and timestamp.
    cache_dict = {k: v for k, v in weather_data.items() if k not in ("_id", "logged_at")}
    await cache_weather(request.city, cache_dict)

    return doc_to_response(weather_data, cached=False)


@router.get("")
async def list_weather_logs():
    """List all weather log entries, newest first.

    WHY sort by logged_at descending: Most recent entries are most
    relevant. The client sees fresh data without scrolling.
    """
    collection = get_collection("weather_logs")
    cursor = collection.find().sort("logged_at", -1)
    docs = await cursor.to_list(length=100)
    return [doc_to_response(doc) for doc in docs]


@router.get("/stats")
async def weather_stats():
    """Get min/max/avg temperature statistics per city.

    WHY MongoDB aggregation: Instead of fetching ALL documents and
    calculating in Python, we tell MongoDB to do the math. This is
    faster because:
    1. MongoDB processes data where it lives (no network transfer)
    2. MongoDB's C engine is faster than Python loops
    """
    collection = get_collection("weather_logs")

    # WHY this pipeline: $group collects all docs by city name,
    # then calculates min/max/avg/count in one pass.
    pipeline = [
        {
            "$group": {
                "_id": "$city",
                "count": {"$sum": 1},
                "min_temp": {"$min": "$temperature"},
                "max_temp": {"$max": "$temperature"},
                "avg_temp": {"$avg": "$temperature"},
            }
        }
    ]

    results = []
    async for doc in collection.aggregate(pipeline):
        results.append(StatsEntry(
            city=doc["_id"],
            count=doc["count"],
            min_temp=doc["min_temp"],
            max_temp=doc["max_temp"],
            avg_temp=round(doc["avg_temp"], 1),
        ))

    return results


@router.get("/{city}")
async def get_city_weather(city: str):
    """Get all weather logs for a specific city.

    WHY regex with $options "i": Makes the search case-insensitive.
    So "london", "London", and "LONDON" all return the same results.
    """
    collection = get_collection("weather_logs")
    cursor = collection.find(
        {"city": {"$regex": f"^{city}$", "$options": "i"}}
    ).sort("logged_at", -1)

    docs = await cursor.to_list(length=100)
    if not docs:
        raise HTTPException(status_code=404, detail=f"No logs found for '{city}'")

    return [doc_to_response(doc) for doc in docs]


@router.delete("/{log_id}", status_code=204)
async def delete_weather_log(log_id: str):
    """Delete a specific weather log entry by ID.

    WHY validate ObjectId: MongoDB IDs have a specific format (24 hex chars).
    If someone passes "abc" we return 400 instead of a confusing server error.
    """
    if not ObjectId.is_valid(log_id):
        raise HTTPException(status_code=400, detail="Invalid log ID format")

    collection = get_collection("weather_logs")
    result = await collection.delete_one({"_id": ObjectId(log_id)})

    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Log entry not found")
