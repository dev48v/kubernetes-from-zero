# ============================================================
# STEP 1: Pydantic Schemas (Data Models)
# ============================================================
# WHY: Pydantic models define the SHAPE of our data. FastAPI uses
# them to:
#   1. Validate incoming request bodies (reject bad data)
#   2. Serialize outgoing responses (consistent JSON format)
#   3. Generate API documentation automatically
#
# Think of schemas as contracts: "a weather response MUST have
# these fields with these types."
# ============================================================

from datetime import datetime
from pydantic import BaseModel, Field


class WeatherRequest(BaseModel):
    """What the client sends when logging weather.

    WHY just city: The API looks up everything else (temp, humidity, etc.)
    from OpenWeatherMap. The client only needs to tell us WHICH city.
    """
    city: str = Field(..., example="London", min_length=1)


class WeatherResponse(BaseModel):
    """What the API returns after logging weather.

    WHY id as str: MongoDB uses ObjectId (a special type). We convert
    it to a string so it works in JSON responses without custom encoders.
    """
    id: str
    city: str
    country: str
    temperature: float
    feels_like: float
    humidity: int
    wind_speed: float
    description: str
    cached: bool = False  # WHY: Tells the client if this came from Redis cache
    logged_at: datetime


class StatsEntry(BaseModel):
    """Aggregated statistics for a city.

    WHY: Shows min/max/avg temperature across all logged entries.
    MongoDB's aggregation pipeline calculates these server-side
    (much faster than doing it in Python).
    """
    city: str
    count: int
    min_temp: float
    max_temp: float
    avg_temp: float
