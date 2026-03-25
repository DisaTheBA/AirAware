from fastapi import APIRouter, HTTPException, Path, Query

from models.schemas import (
    AirQualityResponse,
    BlobListResponse,
    DailyResponse,
    ErrorResponse,
    LatestDailyResponse,
    LatestResponse,
    LocalitiesResponse,
    SummaryResponse,
    YearRangeResponse,
)

from services.services import (
    discover_localities,
    enrich_with_who,
    get_daily,
    get_latest,
    get_latest_daily,
    get_monthly,
    get_summary,
    get_yearly,
    get_year_range,
    list_blobs,
)

router = APIRouter(prefix="/air-quality")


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
YEAR_PATH = Path(..., description="Four-digit year", examples=[2024], ge=2000)
MONTH_PATH = Path(..., description="Month number (1-12)", examples=[6], ge=1, le=12)


@router.get(
    "/localities",
    response_model=LocalitiesResponse,
    tags=["Air Quality"],
    summary="Discover available localities and parameters",
)
def localities() -> LocalitiesResponse:
    """Scan blob storage and return every available country/locality combination
    along with the pollutant parameters that have data.

    Use this to validate user requests or populate dropdown menus.

    **Example:** `GET /air-quality/localities`
    """
    items = discover_localities()
    return LocalitiesResponse(count=len(items), localities=items)


@router.get(
    "/{country}/{locality}/summary",
    response_model=SummaryResponse,
    tags=["Air Quality"],
    summary="Multi-pollutant summary with WHO comparison",
    responses={
        404: {
            "model": ErrorResponse,
            "description": "No data found for any pollutant at this location",
        }
    },
)
def summary(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
) -> SummaryResponse:
    """Return the **latest reading for every pollutant** at a location in a
    single call, each compared against WHO guidelines.

    This is the recommended endpoint for chatbot "is it safe?" queries
    and dashboard overview panels.

    **Example:** `GET /air-quality/GB/london/summary`
    """
    pollutants = get_summary(country, locality)
    exceeding = sum(
        1 for p in pollutants
        if p.get("exceeds_who") is True
    )
    return SummaryResponse(
        country=country,
        locality=locality,
        pollutants=pollutants,
        pollutants_exceeding_who=exceeding,
    )


@router.get(
    "/blobs",
    response_model=BlobListResponse,
    tags=["Blobs"],
    summary="List stored blobs",
)

def blobs(
    prefix: str = Query(
        default="air_quality/",
        description="Azure blob prefix to filter by. Use Hive-style partitions to narrow results, "
        "e.g. `air_quality/country=GB/locality=london/`",
        examples=["air_quality/country=GB/"],
    ),
) -> BlobListResponse:
    """List all parquet blobs under a given prefix in Azure Blob Storage.

    Useful for discovering what data is available before querying specific
    endpoints. The prefix follows the Hive partition layout:

        air_quality/country={code}/locality={name}/parameter={pollutant}/year={YYYY}/
    """
    items = list_blobs(prefix)
    return BlobListResponse(prefix=prefix, count=len(items), blobs=items)


@router.get(
    "/{country}/{locality}/{parameter}/latest",
    response_model=LatestResponse,
    tags=["Air Quality"],
    summary="Get latest monthly readings",
    responses={
        404: {
            "model": ErrorResponse,
            "description": "No data found for the given location/parameter combination",
        }
    },
)

def latest(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
    parameter: str = PARAMETER_PATH,
    months: int = Query(
        default=3,
        ge=1,
        le=24,
        description="Number of most recent months to return",
        examples=[3],
    ),
) -> LatestResponse:
    """Return the **N most recent months** of air quality data for a
    pollutant at a location, spanning year boundaries automatically.

    This is the best endpoint for chatbot/dashboard "current status" queries.

    **Example:** `GET /air-quality/GB/london/no2/latest?months=6`
    returns the last 6 months of NO2 readings for London.
    """
    try:
        df = get_latest(country, locality, parameter, months)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    records = enrich_with_who(df.to_dict(orient="records"), parameter)
    return LatestResponse(
        parameter=parameter,
        months_requested=months,
        rows=len(df),
        data=records,
    )


@router.get(
    "/{country}/{locality}/{parameter}/daily/latest",
    response_model=LatestDailyResponse,
    tags=["Air Quality"],
    summary="Get latest daily readings",
    responses={
        404: {
            "model": ErrorResponse,
            "description": "No daily data found for the given location/parameter",
        }
    },
)
def latest_daily(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
    parameter: str = PARAMETER_PATH,
    days: int = Query(
        default=14,
        ge=1,
        le=30,
        description="Number of most recent days to return",
        examples=[14],
    ),
) -> LatestDailyResponse:
    """Return the **N most recent days** of daily air quality data for a
    pollutant at a location.

    This provides day-level granularity from the ingested daily parquet files,
    ideal for short-term trend analysis and recent condition checks.

    **Example:** `GET /air-quality/GB/london/no2/daily/latest?days=7`
    returns the last 7 days of NO2 daily readings for London.
    """
    try:
        df = get_latest_daily(country, locality, parameter, days)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    records = enrich_with_who(df.to_dict(orient="records"), parameter)
    return LatestDailyResponse(
        parameter=parameter,
        days_requested=days,
        rows=len(df),
        data=records,
    )


@router.get(
    "/{country}/{locality}/{parameter}/daily/{year}/{month}",
    response_model=DailyResponse,
    tags=["Air Quality"],
    summary="Get daily data for a specific month",
    responses={
        404: {
            "model": ErrorResponse,
            "description": "No daily parquet file found for this year/month",
        }
    },
)

def daily(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
    parameter: str = PARAMETER_PATH,
    year: int = YEAR_PATH,
    month: int = MONTH_PATH,
) -> DailyResponse:
    """Return **all daily records** for a specific month.

    Each record contains day-level summary statistics (min, max, avg, median,
    percentiles) and coverage metrics.

    **Example:** `GET /air-quality/GB/london/no2/daily/2026/3`
    returns all daily NO2 readings for London in March 2026.
    """
    try:
        df = get_daily(country, locality, parameter, year, month)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return DailyResponse(
        parameter=parameter,
        year=year,
        month=month,
        rows=len(df),
        data=df.to_dict(orient="records"),
    )


@router.get(
    "/{country}/{locality}/{parameter}/range",
    response_model=YearRangeResponse,
    tags=["Air Quality"],
    summary="Get data across a year range",
    responses={
        404: {
            "model": ErrorResponse,
            "description": "No data found for any year in the requested range",
        }
    },
)

def year_range(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
    parameter: str = PARAMETER_PATH,
    start_year: int = Query(
        ...,
        description="Start year (inclusive)",
        examples=[2020],
        ge=2000,
    ),
    end_year: int = Query(
        ...,
        description="End year (inclusive)",
        examples=[2024],
        ge=2000,
    ),
) -> YearRangeResponse:
    """Return **all monthly data** for a pollutant across a range of years.

    Ideal for long-term trend analysis and year-over-year comparisons.

    **Example:** `GET /air-quality/GB/london/pm25/range?start_year=2018&end_year=2024`
    """
    try:
        df = get_year_range(country, locality, parameter, start_year, end_year)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return YearRangeResponse(
        parameter=parameter,
        start_year=start_year,
        end_year=end_year,
        rows=len(df),
        data=df.to_dict(orient="records"),
    )


@router.get(
    "/{country}/{locality}/{parameter}/{year}",
    response_model=AirQualityResponse,
    tags=["Air Quality"],
    summary="Get all months for a year",
    responses={
        404: {
            "model": ErrorResponse,
            "description": "No parquet file found for this year",
        }
    },
)

def yearly(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
    parameter: str = PARAMETER_PATH,
    year: int = YEAR_PATH,
) -> AirQualityResponse:
    """Return **all 12 monthly records** for a single year.

    Each record contains summary statistics (min, max, avg, median,
    percentiles) and coverage metrics.

    **Example:** `GET /air-quality/GB/london/no2/2023`
    """
    try:
        df = get_yearly(country, locality, parameter, year)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return AirQualityResponse(
        rows=len(df),
        data=df.to_dict(orient="records"),
    )


@router.get(
    "/{country}/{locality}/{parameter}/{year}/month/{month}",
    response_model=AirQualityResponse,
    tags=["Air Quality"],
    summary="Get a single month",
    responses={
        404: {
            "model": ErrorResponse,
            "description": "No data for this specific month",
        }
    },
)

def monthly(
    country: str = COUNTRY_PATH,
    locality: str = LOCALITY_PATH,
    parameter: str = PARAMETER_PATH,
    year: int = YEAR_PATH,
    month: int = MONTH_PATH,
) -> AirQualityResponse:
    """Return the air quality record for a **single month**.

    The response contains one record with full summary statistics
    and observation coverage for that month.

    **Example:** `GET /air-quality/GB/london/o3/2024/month/7`
    returns July 2024 ozone data for London.
    """
    try:
        df = get_monthly(country, locality, parameter, year, month)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return AirQualityResponse(
        rows=len(df),
        data=df.to_dict(orient="records"),
    )
