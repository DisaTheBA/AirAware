from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Daily metrics (rolling averages, deltas, exceedance flags)
# ---------------------------------------------------------------------------

class DailyMetricRecord(BaseModel):
    datetime_from: str | None = None
    value: float | None = None
    rolling_7d: float | None = None
    rolling_14d: float | None = None
    rolling_30d: float | None = None
    day_over_day_change: float | None = None
    week_over_week_change: float | None = None
    exceeds_guideline: bool | None = None
    guideline_limit: float | None = None


class DailyMetricsResponse(BaseModel):
    country: str
    locality: str
    parameter: str
    days: int
    rows: int
    data: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Trend summary (one row per pollutant)
# ---------------------------------------------------------------------------

class TrendRow(BaseModel):
    parameter: str
    latest_value: float
    rolling_7d: float
    rolling_14d: float | None = None
    rolling_30d: float | None = None
    day_over_day_change: float | None = None
    week_over_week_change: float | None = None


class TrendSummaryResponse(BaseModel):
    country: str
    locality: str
    pollutants: int = Field(..., description="Number of pollutants included")
    data: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# User-friendly summary
# ---------------------------------------------------------------------------

class UserSummaryRow(BaseModel):
    parameter: str
    date: str | None = None
    current_value: float
    status_label: str
    trend_label: str
    health_message: str
    baseline_label: str | None = None
    z_score: float | None = None
    stability_label: str | None = None
    volatility_7d: float | None = None
    short_summary: str


class UserSummaryResponse(BaseModel):
    country: str
    locality: str
    pollutants: int
    data: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Forecast
# ---------------------------------------------------------------------------

class ForecastPoint(BaseModel):
    date: str
    forecast: float
    lower_95ci: float
    upper_95ci: float


class ForecastResponse(BaseModel):
    country: str
    locality: str
    parameter: str
    slope_per_period: float | None = None
    long_term_direction: str | None = None
    data_points: int | None = None
    periods: int
    forecast: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Exceedance streaks
# ---------------------------------------------------------------------------

class ExceedanceRow(BaseModel):
    parameter: str
    guideline_limit: float | None = None
    current_streak: int = 0
    longest_streak: int = 0
    total_exceedance_days: int = 0
    exceedance_pct: float = 0.0


class ExceedanceResponse(BaseModel):
    country: str
    locality: str
    pollutants: int
    data: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Long-term trend analysis
# ---------------------------------------------------------------------------

class LongTermTrendRow(BaseModel):
    parameter: str
    slope_per_period: float | None = None
    direction: str
    data_points: int
    earliest: str | None = None
    latest: str | None = None


class LongTermTrendsResponse(BaseModel):
    country: str
    locality: str
    pollutants: int
    data: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Temporal patterns
# ---------------------------------------------------------------------------

class TemporalPatternsResponse(BaseModel):
    country: str
    locality: str
    parameter: str
    weekday_profile: dict[str, float] | None = None
    worst_weekday: str | None = None
    best_weekday: str | None = None
    seasonal_profile: dict[str, float] | None = None
    worst_month: str | None = None
    best_month: str | None = None
    avg_daily_min: float | None = None
    avg_daily_max: float | None = None
    avg_daily_range: float | None = None


# ---------------------------------------------------------------------------
# Data coverage
# ---------------------------------------------------------------------------

class CoverageRow(BaseModel):
    parameter: str
    total_records: int = 0
    date_from: str | None = None
    date_to: str | None = None
    year_span: int = 0
    years_with_data: int = 0
    gap_years: list[int] = []


class CoverageResponse(BaseModel):
    country: str
    locality: str
    pollutants: int
    data: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Pollutant cards (UI-ready)
# ---------------------------------------------------------------------------

class PollutantCard(BaseModel):
    pollutant: str
    parameter: str
    value: float
    unit: str
    status: str
    trend: str
    health_tip: str
    baseline: str | None = None
    stability: str | None = None
    exceedance_streak: int = 0
    short_summary: str


class PollutantCardsResponse(BaseModel):
    country: str
    locality: str
    pollutants: int
    cards: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# v0 AirAware forecast (UI + chatbot ready)
# ---------------------------------------------------------------------------

class V0ForecastPoint(BaseModel):
    date: str
    forecast: float
    lower_95ci: float
    upper_95ci: float
    status: str


class V0ForecastPollutant(BaseModel):
    parameter: str
    pollutant: str
    unit: str
    today_value: float
    tomorrow_forecast: float
    tomorrow_status: str
    forecast_message: str
    forecast: list[V0ForecastPoint]


class V0AirAwareForecastResponse(BaseModel):
    country: str
    locality: str
    generated_at: str
    days: int
    pollutants: int
    overall_tomorrow_status: str
    chatbot_summary: str
    forecasts: list[V0ForecastPollutant]
