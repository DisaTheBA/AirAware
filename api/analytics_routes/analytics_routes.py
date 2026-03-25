"""
Analytics API routes — raw data endpoints for the UI.

All chart/graph generation is stripped. Endpoints return JSON data
that the frontend can use to render its own visualisations.
"""

from fastapi import APIRouter, HTTPException, Path, Query

from analytics_services.analytics_services import (
    get_coverage,
    get_daily_metrics,
    get_exceedance_data,
    get_forecast_data,
    get_long_term_trends,
    get_pollutant_cards,
    get_temporal_patterns,
    get_trend_summary,
    get_user_summary,
    get_v0_airaware_forecast,
)
from models.analytics_schemas import (
    CoverageResponse,
    DailyMetricsResponse,
    ExceedanceResponse,
    ForecastResponse,
    LongTermTrendsResponse,
    PollutantCardsResponse,
    TemporalPatternsResponse,
    TrendSummaryResponse,
    UserSummaryResponse,
    V0AirAwareForecastResponse,
)
from models.schemas import ErrorResponse

router = APIRouter(prefix="/analytics", tags=["Analytics"])

COUNTRY_PATH = Path(
    ...,
    description="ISO 3166-1 alpha-2 country code",
    examples=["GB"],
    min_length=2,
    max_length=2,
)
LOCALITY_PATH = Path(
    ...,
    description="Locality name (lowercase, underscores for spaces)",
    examples=["london"],
)
PARAMETER_PATH = Path(
    ...,
    description="Pollutant parameter: pm25, pm10, no2, o3, so2, co",
    examples=["no2"],
)


# ── Daily metrics (rolling averages, deltas, flags) ──────────────────

@router.get(
    "/{country}/{locality}/{parameter}/metrics",
    response_model=DailyMetricsResponse,
    summary="Daily metrics with rolling averages & exceedance flags",
    responses={404: {"model": ErrorResponse}},
)
def daily_metrics(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
    parameter: str = PARAMETER_PATH,
    days: int = Query(default=14, ge=1, le=90, description="Number of recent days"),
) -> DailyMetricsResponse:
    """Return rolling averages (7/14/30-day), day-over-day and week-over-week
    changes, and guideline exceedance flags for the last N days.

    **Example:** `GET /analytics/GB/london/pm25/metrics?days=14`
    """
    data = get_daily_metrics(country, locality, parameter, days)
    if not data:
        raise HTTPException(404, f"No data for {country}/{locality}/{parameter}")
    return DailyMetricsResponse(
        country=country, locality=locality, parameter=parameter,
        days=days, rows=len(data), data=data,
    )


# ── Trend summary (one row per pollutant) ────────────────────────────

@router.get(
    "/{country}/{locality}/trends",
    response_model=TrendSummaryResponse,
    summary="Technical trend summary — all pollutants",
    responses={404: {"model": ErrorResponse}},
)
def trend_summary(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
) -> TrendSummaryResponse:
    """One row per pollutant with latest value, rolling averages, and
    day/week change deltas.

    **Example:** `GET /analytics/GB/london/trends`
    """
    data = get_trend_summary(country, locality)
    if not data:
        raise HTTPException(404, f"No data for {country}/{locality}")
    return TrendSummaryResponse(
        country=country, locality=locality,
        pollutants=len(data), data=data,
    )


# ── User-friendly summary (status, trend, health, baseline) ─────────

@router.get(
    "/{country}/{locality}/user-summary",
    response_model=UserSummaryResponse,
    summary="Plain-language air quality summary per pollutant",
    responses={404: {"model": ErrorResponse}},
)
def user_summary(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
) -> UserSummaryResponse:
    """Status label (Good/Moderate/Poor), trend direction, health message,
    baseline comparison (z-score), stability, and a one-sentence summary
    per pollutant — ready for UI cards or AI chatbot context.

    **Example:** `GET /analytics/GB/london/user-summary`
    """
    data = get_user_summary(country, locality)
    if not data:
        raise HTTPException(404, f"No data for {country}/{locality}")
    return UserSummaryResponse(
        country=country, locality=locality,
        pollutants=len(data), data=data,
    )


# ── Pollutant cards (UI-ready) ───────────────────────────────────────

@router.get(
    "/{country}/{locality}/cards",
    response_model=PollutantCardsResponse,
    summary="UI-ready pollutant cards with status, trend & health tips",
    responses={404: {"model": ErrorResponse}},
)
def pollutant_cards(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
) -> PollutantCardsResponse:
    """One card per pollutant containing value, unit, status, trend,
    health tip, baseline, stability, and exceedance streak — designed to
    be rendered directly in a UI dashboard.

    **Example:** `GET /analytics/GB/london/cards`
    """
    data = get_pollutant_cards(country, locality)
    if not data:
        raise HTTPException(404, f"No data for {country}/{locality}")
    return PollutantCardsResponse(
        country=country, locality=locality,
        pollutants=len(data), cards=data,
    )


# ── Forecast ─────────────────────────────────────────────────────────

@router.get(
    "/{country}/{locality}/{parameter}/forecast",
    response_model=ForecastResponse,
    summary="6-month forecast with confidence intervals",
    responses={404: {"model": ErrorResponse}},
)
def forecast(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
    parameter: str = PARAMETER_PATH,
    periods: int = Query(default=6, ge=1, le=12, description="Months to forecast"),
) -> ForecastResponse:
    """Linear trend + monthly seasonal decomposition forecast for a
    single pollutant, with 95% confidence intervals.

    **Example:** `GET /analytics/GB/london/pm25/forecast?periods=6`
    """
    data = get_forecast_data(country, locality, parameter, periods)
    
    if not data or data.get("periods", 0) == 0:
        raise HTTPException(404, f"Insufficient data to forecast {country}/{locality}/{parameter}")
    return ForecastResponse(country=country, locality=locality, **data)


@router.get(
    "/{country}/{locality}/v0_airaware_forecast",
    response_model=V0AirAwareForecastResponse,
    summary="UI/chatbot-ready 7-day forecast (v0)",
    responses={404: {"model": ErrorResponse}},
)
def v0_airaware_forecast(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
    days: int = Query(default=7, ge=1, le=14, description="Forecast horizon in days"),
    history_days: int = Query(
        default=120,
        ge=30,
        le=365,
        description="Recent history window used for model fitting",
    ),
) -> V0AirAwareForecastResponse:
    """Daily forecast for PM2.5/PM10/NO2/O3 with:
    - per-day values + confidence intervals
    - tomorrow status/message for UI cards
    - a single chatbot summary string

    Uses bounded daily history reads to avoid full data scans.
    """
    data = get_v0_airaware_forecast(country, locality, days, history_days)
    if data.get("pollutants", 0) == 0:
        raise HTTPException(404, f"Insufficient daily data to forecast {country}/{locality}")
    return V0AirAwareForecastResponse(country=country, locality=locality, **data)


# ── Exceedance streaks ───────────────────────────────────────────────

@router.get(
    "/{country}/{locality}/exceedances",
    response_model=ExceedanceResponse,
    summary="Guideline exceedance streaks per pollutant",
    responses={404: {"model": ErrorResponse}},
)
def exceedances(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
) -> ExceedanceResponse:
    """Current streak, longest streak, total exceedance days, and
    exceedance percentage for each pollutant.

    **Example:** `GET /analytics/GB/london/exceedances`
    """
    data = get_exceedance_data(country, locality)
    if not data:
        raise HTTPException(404, f"No data for {country}/{locality}")
    return ExceedanceResponse(
        country=country, locality=locality,
        pollutants=len(data), data=data,
    )


# ── Long-term trend analysis ────────────────────────────────────────

@router.get(
    "/{country}/{locality}/long-term-trends",
    response_model=LongTermTrendsResponse,
    summary="Linear slope analysis over full history",
    responses={404: {"model": ErrorResponse}},
)
def long_term_trends(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
) -> LongTermTrendsResponse:
    """Linear regression slope across all historical monthly data for each
    pollutant, with direction label (Improving / Stable / Worsening).

    **Example:** `GET /analytics/GB/london/long-term-trends`
    """
    data = get_long_term_trends(country, locality)
    if not data:
        raise HTTPException(404, f"No data for {country}/{locality}")
    return LongTermTrendsResponse(
        country=country, locality=locality,
        pollutants=len(data), data=data,
    )


# ── Temporal patterns ────────────────────────────────────────────────

@router.get(
    "/{country}/{locality}/{parameter}/temporal-patterns",
    response_model=TemporalPatternsResponse,
    summary="Weekday, seasonal & intra-day range patterns",
    responses={404: {"model": ErrorResponse}},
)
def temporal_patterns(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
    parameter: str = PARAMETER_PATH,
) -> TemporalPatternsResponse:
    """Weekday average profile, monthly seasonal profile, and typical
    intra-day range for a single pollutant.

    **Example:** `GET /analytics/GB/london/pm25/temporal-patterns`
    """
    data = get_temporal_patterns(country, locality, parameter)
    if not data or (
        data.get("weekday_profile") is None
        and data.get("seasonal_profile") is None
    ):
        raise HTTPException(404, f"No pattern data for {country}/{locality}/{parameter}")
    return TemporalPatternsResponse(country=country, locality=locality, **data)


# ── Data coverage ────────────────────────────────────────────────────

@router.get(
    "/{country}/{locality}/coverage",
    response_model=CoverageResponse,
    summary="Data availability report per pollutant",
    responses={404: {"model": ErrorResponse}},
)
def coverage(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
) -> CoverageResponse:
    """Total records, date range, year span, and gap years for each
    pollutant's historical monthly data.

    **Example:** `GET /analytics/GB/london/coverage`
    """
    data = get_coverage(country, locality)
    if not data:
        raise HTTPException(404, f"No data for {country}/{locality}")
    return CoverageResponse(
        country=country, locality=locality,
        pollutants=len(data), data=data,
    )
