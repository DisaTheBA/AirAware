from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(..., example="ok")

    model_config = {"json_schema_extra": {"examples": [{"status": "ok"}]}}


class BlobInfo(BaseModel):
    name: str = Field(
        ...,
        description="Full blob path in Azure storage",
        example="air_quality/country=GB/locality=london/parameter=no2/year=2024/data.parquet",
    )
    size: int = Field(
        ...,
        description="Blob size in bytes",
        example=4096,
    )


class BlobListResponse(BaseModel):
    prefix: str = Field(
        ...,
        description="The prefix used to filter blobs",
        example="air_quality/country=GB/",
    )
    count: int = Field(..., description="Total number of blobs matched", example=12)
    blobs: list[BlobInfo] = Field(..., description="List of matching blobs")


class ErrorResponse(BaseModel):
    detail: str = Field(
        ...,
        description="Human-readable error message",
        example="Blob not found: air_quality/country=XX/locality=unknown/parameter=no2/year=2024/data.parquet",
    )


class AirQualityRecord(BaseModel):
    """A single monthly air quality measurement record."""

    value: float | None = Field(None, description="Representative value for the period", example=28.5)
    datetime_from: str | None = Field(None, description="Period start (UTC ISO 8601)", example="2024-06-01T00:00:00+00:00")
    datetime_to: str | None = Field(None, description="Period end (UTC ISO 8601)", example="2024-07-01T00:00:00+00:00")
    year: int | None = Field(None, description="Year of the measurement", example=2024)
    month: int | None = Field(None, description="Month of the measurement (1-12)", example=6)
    min: float | None = Field(None, description="Minimum value in the period", example=5.2)
    q02: float | None = Field(None, description="2nd percentile", example=7.1)
    q25: float | None = Field(None, description="25th percentile", example=18.3)
    median: float | None = Field(None, description="Median value", example=27.0)
    q75: float | None = Field(None, description="75th percentile", example=36.8)
    q98: float | None = Field(None, description="98th percentile", example=52.4)
    max: float | None = Field(None, description="Maximum value in the period", example=61.0)
    avg: float | None = Field(None, description="Average value", example=28.5)
    sd: float | None = Field(None, description="Standard deviation", example=12.3)
    expected_count: int | None = Field(None, description="Expected number of observations", example=720)
    observed_count: int | None = Field(None, description="Actual number of observations", example=695)
    percent_complete: float | None = Field(None, description="Percentage of expected observations present", example=96.5)
    percent_coverage: float | None = Field(None, description="Percentage of period covered", example=95.0)
    country_code: str | None = Field(None, description="ISO country code", example="GB")
    locality: str | None = Field(None, description="Locality name (lowercase, underscored)", example="london")
    location_id: int | None = Field(None, description="OpenAQ location ID", example=141)
    sensor_id: int | None = Field(None, description="OpenAQ sensor ID", example=237)
    parameter: str | None = Field(None, description="Pollutant parameter name", example="no2")


class AirQualityResponse(BaseModel):
    rows: int = Field(..., description="Number of records returned", example=12)
    data: list[dict[str, Any]] = Field(..., description="List of air quality measurement records")


class LatestResponse(AirQualityResponse):
    parameter: str = Field(..., description="The pollutant queried", example="no2")
    months_requested: int = Field(..., description="Number of recent months requested", example=3)


class YearRangeResponse(AirQualityResponse):
    parameter: str = Field(..., description="The pollutant queried", example="no2")
    start_year: int = Field(..., description="Start year of the range (inclusive)", example=2020)
    end_year: int = Field(..., description="End year of the range (inclusive)", example=2024)


class DailyResponse(AirQualityResponse):
    parameter: str = Field(..., description="The pollutant queried", example="no2")
    year: int = Field(..., description="Year of the daily data", example=2026)
    month: int = Field(..., description="Month of the daily data (1-12)", example=3)


class LatestDailyResponse(AirQualityResponse):
    parameter: str = Field(..., description="The pollutant queried", example="no2")
    days_requested: int = Field(..., description="Number of recent days requested", example=14)


# ── Summary & Discovery schemas ─────────────────────────────────────

class PollutantSummary(BaseModel):
    """Latest reading for a single pollutant with WHO comparison."""
    parameter: str = Field(..., description="Pollutant code", example="pm25")
    value: float | None = Field(None, description="Latest representative value", example=12.3)
    avg: float | None = Field(None, description="Period average", example=12.3)
    min: float | None = Field(None, description="Period minimum", example=3.1)
    max: float | None = Field(None, description="Period maximum", example=28.7)
    datetime_from: str | None = Field(None, description="Period start (UTC ISO 8601)")
    who_guideline: float | None = Field(None, description="WHO guideline limit", example=5.0)
    who_unit: str | None = Field(None, description="Unit of measurement", example="µg/m³")
    exceeds_who: bool | None = Field(None, description="Whether value exceeds WHO guideline")
    who_ratio: float | None = Field(None, description="value / WHO guideline", example=2.46)
    available: bool = Field(True, description="Whether data was found for this pollutant")


class SummaryResponse(BaseModel):
    country: str = Field(..., description="ISO country code", example="GB")
    locality: str = Field(..., description="Locality name", example="london")
    pollutants: list[PollutantSummary] = Field(..., description="Latest reading per pollutant")
    pollutants_exceeding_who: int = Field(..., description="Count of pollutants exceeding WHO guidelines", example=2)


class LocalityInfo(BaseModel):
    country: str = Field(..., description="ISO country code", example="GB")
    locality: str = Field(..., description="Locality name", example="london")
    parameters: list[str] = Field(..., description="Available pollutant parameters", example=["no2", "pm25"])


class LocalitiesResponse(BaseModel):
    count: int = Field(..., description="Number of localities found", example=2)
    localities: list[LocalityInfo]


# ── Weather schemas ──────────────────────────────────────────────────

class WeatherCurrent(BaseModel):
    date: str = Field(..., description="Date (YYYY-MM-DD)", example="2026-03-09")
    temp_c: float | None = Field(None, description="Temperature in Celsius", example=12.5)
    humidity_pct: float | None = Field(None, description="Relative humidity (%)", example=78)
    wind_kph: float | None = Field(None, description="Wind speed (km/h)", example=14.2)
    rain_mm: float | None = Field(None, description="Precipitation (mm)", example=2.1)
    condition: str = Field(..., description="Human-readable weather condition", example="Light rain")


class CurrentWeatherResponse(BaseModel):
    locality: str = Field(..., description="Locality name", example="london")
    country: str = Field(..., description="ISO country code", example="GB")
    current: WeatherCurrent


class WeatherForecastDay(BaseModel):
    date: str = Field(..., description="Forecast date (YYYY-MM-DD)", example="2026-03-10")
    temp_c: float | None = Field(None, description="Average temperature (°C)", example=12.5)
    temp_max_c: float | None = Field(None, description="Max temperature (°C)", example=15.0)
    temp_min_c: float | None = Field(None, description="Min temperature (°C)", example=10.0)
    wind_kph: float | None = Field(None, description="Max wind speed (km/h)", example=14.2)
    rain_mm: float | None = Field(None, description="Total precipitation (mm)", example=2.1)
    condition: str = Field(..., description="Human-readable weather condition", example="Light rain")


class DailyForecastResponse(BaseModel):
    locality: str = Field(..., description="Locality name", example="london")
    country: str = Field(..., description="ISO country code", example="GB")
    days: int = Field(..., description="Number of forecast days returned", example=7)
    forecast: list[WeatherForecastDay]


class SupportedCityInfo(BaseModel):
    locality: str = Field(..., description="Locality key", example="london")
    country: str = Field(..., description="ISO country code", example="GB")
    lat: float = Field(..., description="Latitude", example=51.51)
    lon: float = Field(..., description="Longitude", example=-0.13)


class SupportedCitiesResponse(BaseModel):
    count: int = Field(..., description="Number of supported cities", example=6)
    cities: list[SupportedCityInfo]
