from fastapi import APIRouter, HTTPException, Path, Query

from models.schemas import (
    CurrentWeatherResponse,
    DailyForecastResponse,
    ErrorResponse,
    SupportedCitiesResponse,
)
from services.weather_service import (
    get_current_weather,
    get_daily_forecast,
    get_supported_cities,
)

weather_router = APIRouter(prefix="/weather")

LOCALITY_PATH = Path(
    ...,
    description="City name (lowercase, underscores for spaces). "
    "Use /weather/cities to list supported values.",
    examples=["london"],
)


@weather_router.get(
    "/cities",
    response_model=SupportedCitiesResponse,
    tags=["Weather"],
    summary="List supported cities",
)
def cities() -> SupportedCitiesResponse:
    """Return every city that the weather endpoints support."""
    items = get_supported_cities()
    return SupportedCitiesResponse(count=len(items), cities=items)


@weather_router.get(
    "/{locality}/current",
    response_model=CurrentWeatherResponse,
    tags=["Weather"],
    summary="Get current weather",
    responses={
        400: {"model": ErrorResponse, "description": "Unsupported locality"},
        404: {"model": ErrorResponse, "description": "Weather data not found in blob storage"},
    },
)
def current_weather(locality: str = LOCALITY_PATH) -> CurrentWeatherResponse:
    """Return **current weather** for a supported city.

    Data is read from pre-ingested parquet blobs in Azure Blob Storage.

    **Example:** `GET /weather/london/current`
    """
    try:
        data = get_current_weather(locality)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    city_info = next(c for c in get_supported_cities() if c["locality"] == locality.lower())
    return CurrentWeatherResponse(
        locality=locality.lower(),
        country=city_info["country"],
        current=data,
    )


@weather_router.get(
    "/{locality}/forecast",
    response_model=DailyForecastResponse,
    tags=["Weather"],
    summary="Get daily forecast (1-7 days)",
    responses={
        400: {"model": ErrorResponse, "description": "Unsupported locality"},
        404: {"model": ErrorResponse, "description": "Forecast data not found in blob storage"},
    },
)
def daily_forecast(
    locality: str = LOCALITY_PATH,
    days: int = Query(
        default=7,
        ge=1,
        le=7,
        description="Number of forecast days (1-7)",
        examples=[7],
    ),
) -> DailyForecastResponse:
    """Return a **1-to-7-day daily weather forecast** for a supported city.

    Each day includes average/min/max temperature, wind, precipitation,
    and a human-readable condition string. Data is read from pre-ingested
    parquet blobs in Azure Blob Storage.

    **Example:** `GET /weather/london/forecast?days=3`
    """
    try:
        forecast = get_daily_forecast(locality, days)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    city_info = next(c for c in get_supported_cities() if c["locality"] == locality.lower())
    return DailyForecastResponse(
        locality=locality.lower(),
        country=city_info["country"],
        days=len(forecast),
        forecast=forecast,
    )
