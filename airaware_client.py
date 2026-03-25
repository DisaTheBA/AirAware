"""
AirAware Python Client
~~~~~~~~~~~~~~~~~~~~~~
Thin wrapper around both AirAware APIs for use by any team.

Usage:
    from airaware_client import AirAwareClient

    client = AirAwareClient()
    summary = client.air_quality_summary("GB", "london")
    weather = client.current_weather("london")
    conditions = client.get_conditions("user-1")
    context = client.get_context("user-1", "london", "GB")
"""

from __future__ import annotations

import requests


class AirAwareError(Exception):
    """Raised when an API call returns a non-200 status."""

    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"HTTP {status_code}: {detail}")


class AirAwareClient:
    def __init__(
        self,
        aq_base: str = "http://localhost:8000",
        cosmos_base: str = "http://localhost:8001",
        timeout: int = 30,
    ):
        self.aq_base = aq_base.rstrip("/")
        self.cosmos_base = cosmos_base.rstrip("/")
        self.timeout = timeout

    def _get(self, url: str, params: dict | None = None) -> dict:
        resp = requests.get(url, params=params, timeout=self.timeout)
        if resp.status_code != 200:
            detail = resp.json().get("detail", resp.text)
            raise AirAwareError(resp.status_code, detail)
        return resp.json()

    def _post(self, url: str, json: dict | None = None) -> dict:
        resp = requests.post(url, json=json, timeout=self.timeout)
        if resp.status_code != 200:
            detail = resp.json().get("detail", resp.text)
            raise AirAwareError(resp.status_code, detail)
        return resp.json()

    # ── Air Quality ──────────────────────────────────────────────────

    def air_quality_summary(self, country: str, locality: str) -> dict:
        """All pollutants at a location with WHO comparison."""
        return self._get(f"{self.aq_base}/air-quality/{country}/{locality}/summary")

    def air_quality_latest(
        self, country: str, locality: str, parameter: str, months: int = 3
    ) -> dict:
        return self._get(
            f"{self.aq_base}/air-quality/{country}/{locality}/{parameter}/latest",
            {"months": months},
        )

    def air_quality_daily(
        self, country: str, locality: str, parameter: str, days: int = 14
    ) -> dict:
        return self._get(
            f"{self.aq_base}/air-quality/{country}/{locality}/{parameter}/daily/latest",
            {"days": days},
        )

    def air_quality_yearly(
        self, country: str, locality: str, parameter: str, year: int
    ) -> dict:
        return self._get(
            f"{self.aq_base}/air-quality/{country}/{locality}/{parameter}/{year}"
        )

    def air_quality_monthly(
        self, country: str, locality: str, parameter: str, year: int, month: int
    ) -> dict:
        return self._get(
            f"{self.aq_base}/air-quality/{country}/{locality}/{parameter}/{year}/month/{month}"
        )

    def air_quality_range(
        self, country: str, locality: str, parameter: str,
        start_year: int, end_year: int,
    ) -> dict:
        return self._get(
            f"{self.aq_base}/air-quality/{country}/{locality}/{parameter}/range",
            {"start_year": start_year, "end_year": end_year},
        )

    def localities(self) -> dict:
        """Discover available country/locality/parameter combos."""
        return self._get(f"{self.aq_base}/air-quality/localities")

    def v0_airaware_forecast(
        self,
        country: str,
        locality: str,
        days: int = 7,
        history_days: int = 120,
    ) -> dict:
        """UI/chatbot-ready pollutant forecast package (v0)."""
        return self._get(
            f"{self.aq_base}/analytics/{country}/{locality}/v0_airaware_forecast",
            {"days": days, "history_days": history_days},
        )

    # ── Weather ──────────────────────────────────────────────────────

    def current_weather(self, locality: str) -> dict:
        return self._get(f"{self.aq_base}/weather/{locality}/current")

    def weather_forecast(self, locality: str, days: int = 7) -> dict:
        return self._get(
            f"{self.aq_base}/weather/{locality}/forecast", {"days": days}
        )

    def supported_cities(self) -> dict:
        return self._get(f"{self.aq_base}/weather/cities")

    # ── Users & Health ───────────────────────────────────────────────

    def get_user(self, user_id: str) -> dict:
        return self._get(f"{self.cosmos_base}/users/{user_id}")

    def get_conditions(self, user_id: str) -> dict:
        return self._get(f"{self.cosmos_base}/users/{user_id}/conditions")

    def add_condition(
        self, user_id: str, type: str,
        severity: str = "mild", description: str | None = None, notes: str = "",
    ) -> dict:
        body: dict = {"type": type, "severity": severity, "notes": notes}
        if description:
            body["description"] = description
        return self._post(f"{self.cosmos_base}/users/{user_id}/conditions", body)

    def add_allergy(
        self, user_id: str, plant_identification: str,
        symptoms_reported: list[str] | None = None,
        severity: str = "mild", notes: str = "",
    ) -> dict:
        return self._post(
            f"{self.cosmos_base}/users/{user_id}/conditions/allergies",
            {
                "plant_identification": plant_identification,
                "symptoms_reported": symptoms_reported or [],
                "severity": severity,
                "notes": notes,
            },
        )

    # ── Sessions ─────────────────────────────────────────────────────

    def list_sessions(self, user_id: str, limit: int = 20, offset: int = 0) -> dict:
        return self._get(
            f"{self.cosmos_base}/users/{user_id}/sessions",
            {"limit": limit, "offset": offset},
        )

    def get_session(self, user_id: str, session_id: str) -> dict:
        return self._get(f"{self.cosmos_base}/users/{user_id}/sessions/{session_id}")

    def create_session(self, user_id: str, title: str = "New chat") -> dict:
        return self._post(
            f"{self.cosmos_base}/users/{user_id}/sessions", {"title": title}
        )

    def append_message(
        self, user_id: str, session_id: str, role: str, content: str
    ) -> dict:
        """Append a single message to a session (no need to send full history)."""
        return self._post(
            f"{self.cosmos_base}/users/{user_id}/sessions/{session_id}/messages",
            {"role": role, "content": content},
        )

    # ── Context (all-in-one) ─────────────────────────────────────────

    def get_context(self, user_id: str, locality: str, country: str = "GB") -> dict:
        """One call: user health + air quality + weather."""
        return self._get(
            f"{self.cosmos_base}/users/{user_id}/context",
            {"locality": locality, "country": country},
        )
