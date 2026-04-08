# ============================================================
# STEP 1: OpenWeatherMap API Client
# ============================================================
# WHY: This module handles ALL communication with the external
# OpenWeatherMap API. Keeping API calls in one file means:
#   1. Easy to mock in tests
#   2. Easy to swap to a different weather API later
#   3. Error handling in ONE place, not scattered everywhere
#
# We use httpx (async HTTP client) so API calls don't block
# other requests while waiting for a response.
# ============================================================

import os
import httpx
from fastapi import HTTPException
from dotenv import load_dotenv

load_dotenv()


async def fetch_weather(city: str) -> dict:
    """Fetch current weather for a city from OpenWeatherMap.

    WHY async with httpx: While we wait ~300ms for the API response,
    FastAPI can handle OTHER requests. Synchronous HTTP calls would
    freeze the entire server during the wait.

    Returns a clean dict with only the fields we need (not the raw
    API response which has 30+ nested fields).
    """
    api_key = os.getenv("OPENWEATHER_API_KEY")

    if not api_key:
        # WHY 500: This is a server config error, not the client's fault.
        raise HTTPException(status_code=500, detail="API key not configured")

    # WHY units=metric: Returns temperature in Celsius (default is Kelvin).
    params = {
        "q": city,
        "appid": api_key,
        "units": "metric",
    }

    async with httpx.AsyncClient() as client:
        response = await client.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params=params,
        )

    # WHY specific error codes: Give the user a helpful message
    # instead of a generic "something went wrong".
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail=f"City '{city}' not found")
    if response.status_code == 401:
        raise HTTPException(status_code=401, detail="Invalid API key")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="Weather API error")

    data = response.json()

    # WHY: Extract only what we need into a flat dict. The raw API
    # response is deeply nested (data["main"]["temp"], etc.) — this
    # makes it clean and easy to store in MongoDB.
    return {
        "city": data["name"],
        "country": data["sys"]["country"],
        "temperature": data["main"]["temp"],
        "feels_like": data["main"]["feels_like"],
        "humidity": data["main"]["humidity"],
        "wind_speed": data["wind"]["speed"],
        "description": data["weather"][0]["description"],
    }
