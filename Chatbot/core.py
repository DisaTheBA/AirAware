#!/usr/bin/env python3
"""
Shared state, helpers, and utilities for AirAware Chatbot.
Used by chat_graph and agents. No graph-specific logic here.
"""

from __future__ import annotations

import base64
import json
import os
import random
import re
import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, TypedDict

try:
    from dotenv import load_dotenv
    _script_dir = Path(__file__).resolve().parent
    _root_env = _script_dir.parent / ".env"
    if _root_env.exists():
        load_dotenv(_root_env, override=True)
    else:
        load_dotenv(Path.cwd() / ".env", override=True)
except ImportError:
    pass

DATA_DIR = Path(__file__).resolve().parent / "dummy_json"
CONDITIONS_USER_ID = "user_test_02"
DISPLAY_USER_ID = "user_01"

# Auth session (set after login)
_AUTH_TOKEN: str | None = None
_REFRESH_TOKEN: str | None = None
_CURRENT_USER: dict | None = None


def _set_auth_session(access_token: str, refresh_token: str | None, user: dict) -> None:
    """Set auth session after login. user = {user_id, email, name, ...}"""
    global _AUTH_TOKEN, _REFRESH_TOKEN, _CURRENT_USER
    _AUTH_TOKEN = access_token
    _REFRESH_TOKEN = refresh_token
    _CURRENT_USER = user


def _clear_auth_session() -> None:
    """Clear auth session (logout)."""
    global _AUTH_TOKEN, _REFRESH_TOKEN, _CURRENT_USER
    _AUTH_TOKEN = None
    _REFRESH_TOKEN = None
    _CURRENT_USER = None


def _get_current_user() -> dict | None:
    """Return current logged-in user or None."""
    return _CURRENT_USER


def get_current_auth() -> dict | None:
    """Return current auth tokens for syncing to frontend. Call after invoke to pick up refreshed tokens."""
    if not _AUTH_TOKEN:
        return None
    return {
        "access_token": _AUTH_TOKEN,
        "refresh_token": _REFRESH_TOKEN,
        "user": _CURRENT_USER,
    }


def _auth_login(email: str, password: str) -> dict | None:
    """POST /auth/login. Returns {access_token, refresh_token, user} or None on failure."""
    base = os.environ.get("AIRAWARE_API_URL", "http://127.0.0.1:8000").rstrip("/")
    try:
        import requests
        r = requests.post(
            f"{base}/auth/login",
            json={"email": email.strip(), "password": password},
            headers={"Content-Type": "application/json"},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        return data
    except Exception as e:
        _log("auth", "Login failed: %s", e)
        return None


def _auth_register(email: str, password: str, name: str) -> dict | None:
    """POST /auth/register. Returns {access_token, refresh_token, user} or None on failure."""
    base = os.environ.get("AIRAWARE_API_URL", "http://127.0.0.1:8000").rstrip("/")
    try:
        import requests
        r = requests.post(
            f"{base}/auth/register",
            json={"email": email.strip(), "password": password, "name": (name or "").strip() or email.split("@")[0]},
            headers={"Content-Type": "application/json"},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        return data
    except Exception as e:
        _log("auth", "Register failed: %s", e)
        return None


def _auth_refresh(refresh_token: str) -> dict | None:
    """POST /auth/refresh. Returns {access_token, refresh_token, user} or None on failure."""
    base = os.environ.get("AIRAWARE_API_URL", "http://127.0.0.1:8000").rstrip("/")
    try:
        import requests
        r = requests.post(
            f"{base}/auth/refresh",
            json={"refresh_token": refresh_token},
            headers={"Content-Type": "application/json"},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        return data
    except Exception as e:
        _log("auth", "Refresh failed: %s", e)
        return None


def _log(tag: str, msg: str, *args: object) -> None:
    if os.getenv("AIRAWARE_VERBOSE", "1").lower() in ("1", "true", "yes"):
        line = f"[AirAware] [{tag}] {msg}" + (" " + " ".join(str(a) for a in args) if args else "")
        print(line, file=sys.stderr)


DUMMY_USER = {"user_id": "user_dummy", "name": "Demo User", "created_at": "2025-03-06T10:00:00Z", "updated_at": "2025-03-06T12:30:00Z"}
DUMMY_ALLERGIES = [
    {"plant_identification": "ragweed", "symptoms_reported": ["sneezing", "itchy eyes"], "severity": "moderate", "notes": "Dummy record."},
    {"plant_identification": "tulip", "symptoms_reported": ["sneezing", "temperature"], "severity": "mild", "notes": "Dummy record."},
]
DUMMY_PLANT_KNOWLEDGE = {
    "ragweed": {"plant_identification": "ragweed", "allergy_relevance": "Common allergen.", "peak_season": "Late summer to fall."},
    "tulip": {"plant_identification": "tulip", "allergy_relevance": "Pollen can trigger reactions.", "peak_season": "Spring (March–May)."},
    "rose": {"plant_identification": "rose", "allergy_relevance": "Generally low allergen.", "peak_season": "Spring to summer."},
}
DUMMY_PLANT_IDENTIFICATION = {"plant_identification": "sample plant (dummy)", "confidence": "medium", "allergy_relevance": "Dummy plant info.", "peak_season": "Varies."}
ALLERGIES_JSON = DATA_DIR / "allergies.json"
HEALTH_CONDITIONS_JSON = DATA_DIR / "health_conditions.json"
_SEVERITY_ORDER = {"none": 0, "mild": 1, "moderate": 2, "severe": 3}
MIME_BY_EXT = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}
LIKELY_WRONG_IMAGE_EXT = {".json", ".txt", ".xml", ".csv"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _retry_after_seconds(exc: Exception) -> float | None:
    """Read Retry-After from HTTP headers when available."""
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None)
    if not headers:
        return None
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return None


def _should_retry_llm_error(exc: Exception) -> bool:
    """Retry on transient errors only (429/408/5xx, timeout, connection)."""
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    if any(k in name for k in ("ratelimit", "timeout", "connection", "serviceunavailable", "internalserver")):
        return True
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    if status in (408, 409, 429, 500, 502, 503, 504):
        return True
    if status == 400:
        # Do not retry deterministic bad prompts, e.g. content_filter violations.
        return False
    if any(k in msg for k in ("rate limit", "too many requests", "timeout", "timed out", "temporar", "connection reset", "connection aborted")):
        return True
    return False


class _RetryingLLM:
    """Thin wrapper adding exponential backoff retries to invoke()."""

    def __init__(
        self,
        llm: Any,
        max_attempts: int,
        base_delay_s: float,
        max_delay_s: float,
        jitter_ratio: float,
    ) -> None:
        self._llm = llm
        self._max_attempts = max(1, max_attempts)
        self._base_delay_s = max(0.05, base_delay_s)
        self._max_delay_s = max(self._base_delay_s, max_delay_s)
        self._jitter_ratio = max(0.0, min(1.0, jitter_ratio))

    def invoke(self, *args: Any, **kwargs: Any) -> Any:
        attempt = 1
        while True:
            try:
                return self._llm.invoke(*args, **kwargs)
            except Exception as e:
                retryable = _should_retry_llm_error(e)
                if (not retryable) or attempt >= self._max_attempts:
                    raise
                retry_after = _retry_after_seconds(e)
                if retry_after is not None:
                    sleep_s = retry_after
                else:
                    exp = self._base_delay_s * (2 ** (attempt - 1))
                    jitter = exp * self._jitter_ratio
                    sleep_s = min(self._max_delay_s, exp + random.uniform(-jitter, jitter))
                    sleep_s = max(0.05, sleep_s)
                _log("llm_retry", "attempt %d/%d failed (%s). sleeping %.2fs", attempt, self._max_attempts, type(e).__name__, sleep_s)
                time.sleep(sleep_s)
                attempt += 1

    def bind_tools(self, *args: Any, **kwargs: Any) -> Any:
        bound = self._llm.bind_tools(*args, **kwargs)
        return _RetryingLLM(
            bound,
            max_attempts=self._max_attempts,
            base_delay_s=self._base_delay_s,
            max_delay_s=self._max_delay_s,
            jitter_ratio=self._jitter_ratio,
        )

    def __getattr__(self, name: str) -> Any:
        return getattr(self._llm, name)


class ParentState(TypedDict, total=False):
    user_id: str
    thread_id: str
    latest_user_message: str
    image_present: bool
    image_refs: list[str]
    image_path: str | None
    image_bytes: bytes | None
    image_mime: str
    selected_agents: list[str]
    agent_inputs: dict
    awaiting_interrupt: bool
    interrupt_owner: str | None
    interrupt_reason: str | None
    resume_raw_text: str | None
    pending_plant_context: dict | None
    recent_messages: list[dict]
    running_summary: str | None
    user_profile_summary: dict | None
    conditions_summary: dict | None
    plant_result: dict | None
    pollutant_result: dict | None
    live_airquality_result: dict | None
    forecast_result: dict | None
    final_result: dict | None
    debug_log: list[str]
    chat_mode: str
    blocked: bool
    blocked_message: str
    guardrail_warning: str
    # Callbacks for UI status updates and streaming
    on_phase_change: Any  # callback(phase_text: str) for status updates
    streaming_callback: Any  # callback(content_chunk: str) for streaming


class PlantAllergyState(TypedDict, total=False):
    user_id: str | None
    request_type: str | None
    normalized_user_question: str | None
    has_image: bool
    image_refs: list[str]
    named_plant: str | None
    identified_plant_name: str | None
    identification_confidence: float | None
    plant_candidates: list[str]
    plant_is_allergenic: bool | None
    allergenic_period: str | None
    plant_notes: str | None
    known_user_allergy: bool | None
    stored_allergy_record: dict | None
    all_user_allergies: list[dict] | None
    pending_confirmation_type: str | None
    candidate_allergy_to_save: str | None
    resume_raw_text: str | None
    history_decision: str | None
    symptom_check_decision: str | None
    symptom_reply_decision: str | None
    reported_symptoms: list[str]
    allergy_saved: bool
    saved_record: dict | None
    status: str | None
    follow_up_needed: bool
    plant_result: dict | None


def _api_get(url: str) -> dict | None:
    base = os.environ.get("AIRAWARE_API_URL", "http://127.0.0.1:8000").rstrip("/")
    try:
        import requests
        headers = {}
        if _AUTH_TOKEN:
            headers["Authorization"] = f"Bearer {_AUTH_TOKEN}"
        r = requests.get(f"{base}{url}", headers=headers or None, timeout=10)
        if r.status_code == 401:
            if _REFRESH_TOKEN:
                _log("api", "401 on GET %s, attempting token refresh", url)
                data = _auth_refresh(_REFRESH_TOKEN)
                if data:
                    _set_auth_session(
                        data["access_token"],
                        data.get("refresh_token") or _REFRESH_TOKEN,
                        data.get("user") or _CURRENT_USER or {},
                    )
                    headers["Authorization"] = f"Bearer {_AUTH_TOKEN}"
                    r = requests.get(f"{base}{url}", headers=headers, timeout=10)
                    _log("api", "retry after refresh: status=%s", r.status_code)
                else:
                    _log("api", "refresh failed, no new token")
            else:
                _log("api", "401 on GET %s, no refresh_token available", url)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        _log("api", "GET %s failed: %s", url, e)
        return None


def _api_post(url: str, json_data: dict | None = None, files: dict | None = None) -> dict | None:
    base = os.environ.get("AIRAWARE_API_URL", "http://127.0.0.1:8000").rstrip("/")
    try:
        import requests
        headers = {}
        if _AUTH_TOKEN:
            headers["Authorization"] = f"Bearer {_AUTH_TOKEN}"
        kwargs = {"timeout": 30}
        if files:
            kwargs["files"] = files
        else:
            kwargs["json"] = json_data or {}
        r = requests.post(f"{base}{url}", headers=headers or None, **kwargs)
        if r.status_code == 401 and _REFRESH_TOKEN:
            data = _auth_refresh(_REFRESH_TOKEN)
            if data:
                _set_auth_session(
                    data["access_token"],
                    data.get("refresh_token") or _REFRESH_TOKEN,
                    data.get("user") or _CURRENT_USER or {},
                )
                headers["Authorization"] = f"Bearer {_AUTH_TOKEN}"
                r = requests.post(f"{base}{url}", headers=headers, **kwargs)
        r.raise_for_status()
        return r.json() if r.content else {}
    except Exception as e:
        _log("api", "POST %s failed: %s", url, e)
        return None


def _api_patch(url: str, json_data: dict | None = None) -> dict | None:
    base = os.environ.get("AIRAWARE_API_URL", "http://127.0.0.1:8000").rstrip("/")
    try:
        import requests
        headers = {"Content-Type": "application/json"}
        if _AUTH_TOKEN:
            headers["Authorization"] = f"Bearer {_AUTH_TOKEN}"
        r = requests.patch(f"{base}{url}", json=json_data or {}, headers=headers, timeout=30)
        if r.status_code == 401 and _REFRESH_TOKEN:
            data = _auth_refresh(_REFRESH_TOKEN)
            if data:
                _set_auth_session(
                    data["access_token"],
                    data.get("refresh_token") or _REFRESH_TOKEN,
                    data.get("user") or _CURRENT_USER or {},
                )
                headers["Authorization"] = f"Bearer {_AUTH_TOKEN}"
                r = requests.patch(f"{base}{url}", json=json_data or {}, headers=headers, timeout=30)
        r.raise_for_status()
        return r.json() if r.content else {}
    except Exception as e:
        _log("api", "PATCH %s failed: %s", url, e)
        return None


def _get_user_data(user_id: str | None = None) -> dict:
    uid = (user_id or (_CURRENT_USER and _CURRENT_USER.get("user_id")) or DISPLAY_USER_ID).strip()
    data = _api_get(f"/users/{uid}")
    if data:
        return {"user_id": data.get("user_id", uid), "name": data.get("name"), "email": data.get("email", ""), "created_at": data.get("created_at", ""), "updated_at": data.get("updated_at", "")}
    path = DATA_DIR / "user.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return dict(DUMMY_USER)


def _list_sessions(user_id: str, limit: int = 20, offset: int = 0) -> list[dict]:
    """GET /users/{user_id}/sessions. Returns list of {session_id, title, created_at, updated_at, message_count}."""
    data = _api_get(f"/users/{user_id}/sessions?limit={limit}&offset={offset}")
    return (data or {}).get("sessions", [])


def _get_session(user_id: str, session_id: str) -> dict | None:
    """GET /users/{user_id}/sessions/{session_id}. Returns session with messages."""
    return _api_get(f"/users/{user_id}/sessions/{session_id}")


def _create_session(user_id: str, title: str = "New chat") -> dict | None:
    """POST /users/{user_id}/sessions. Returns {session_id, title, messages, ...}."""
    return _api_post(f"/users/{user_id}/sessions", json_data={"title": title})


def _append_session_message(user_id: str, session_id: str, role: str, content: str) -> bool:
    """POST /users/{user_id}/sessions/{session_id}/messages. Append one message."""
    result = _api_post(
        f"/users/{user_id}/sessions/{session_id}/messages",
        json_data={"role": role, "content": content},
    )
    return result is not None


def _update_session_title(user_id: str, session_id: str, title: str) -> bool:
    """PATCH /users/{user_id}/sessions/{session_id}. Update title."""
    result = _api_patch(
        f"/users/{user_id}/sessions/{session_id}",
        json_data={"title": title},
    )
    return result is not None


def _plant_canonical_batch_llm(plant_names: list[str], llm: Any) -> dict[str, str]:
    from langchain_core.messages import HumanMessage, SystemMessage
    if not plant_names or not llm:
        return {p: (p or "").strip() for p in plant_names}
    unique = list(dict.fromkeys(p for p in plant_names if (p or "").strip()))
    if not unique:
        return {}
    prompt = """For each plant name, return its canonical form. Return JSON only: {"canonical": {"<original>": "<canonical form>", ...}}"""
    names_json = json.dumps(unique, ensure_ascii=False)
    raw = llm.invoke([SystemMessage(content="Return JSON only."), HumanMessage(content=f"Plant names: {names_json}\n\n{prompt}")]).content or ""
    result: dict[str, str] = {}
    try:
        parsed = json.loads(raw)
        canonical = parsed.get("canonical") or parsed
        if isinstance(canonical, dict):
            for k, v in canonical.items():
                if isinstance(v, str) and v.strip():
                    result[k] = v.strip()
    except json.JSONDecodeError:
        pass
    for p in unique:
        if p not in result:
            result[p] = p.strip()
    return result


def _llm_find_allergy_match(plant_name: str, records: list[dict], llm: Any) -> dict | None:
    from langchain_core.messages import HumanMessage, SystemMessage
    if not plant_name or not records or not llm:
        return None
    records_json = json.dumps(records, indent=2, ensure_ascii=False)
    prompt = """Given a plant name and allergy records (JSON), decide which record matches the asked plant.

Matching rules:
- Match common names to the same plant's scientific name and vice versa.
- Treat entries like "Sunflower" and "Sunflower (Helianthus annuus)" as the same plant.
- Treat entries like "Common Ragweed" and "Ragweed (Ambrosia artemisiifolia)" as the same plant when they refer to the same plant.
- Use exact plant identity, not broad category matching.
- If multiple records could fit, choose the best single match.
- If nothing matches, return -1.

Return JSON only:
{"match_index": 0}
or
{"match_index": -1}"""
    raw = llm.invoke([SystemMessage(content="Return JSON only."), HumanMessage(content=f"Plant: \"{plant_name}\"\n\nRecords:\n{records_json}\n\n{prompt}")]).content or ""
    m = re.search(r'"match_index"\s*:\s*(-?\d+)', raw)
    if m:
        idx = int(m.group(1))
        if 0 <= idx < len(records):
            return records[idx]
    return None


def _llm_find_allergy_matches_batch(
    plant_names: list[str],
    records: list[dict],
    llm: Any,
) -> list[dict | None]:
    """
    For each plant in plant_names, find which record (if any) matches. One LLM call.
    Returns list of same length as plant_names: [record_or_None, ...] in same order.
    Records use plant_identification in "Common name (Latin)" format; match user names to those.
    """
    from langchain_core.messages import HumanMessage, SystemMessage

    if not plant_names or not llm:
        return [None] * len(plant_names)
    if not records:
        return [None] * len(plant_names)

    records_json = json.dumps(records, indent=2, ensure_ascii=False)
    plants_list = json.dumps(plant_names, ensure_ascii=False)

    prompt = """Records have "plant_identification" in "Common name (Latin)" format. Match each user plant to the correct record index.

Rules:
- "Ragweed" matches "Common Ragweed (Ambrosia artemisiifolia)". "X" matches "Common X (Latin)" or "X (Latin)" — same plant.
- Match common name to scientific and vice versa. Same species = match. No match = -1. One record per plant.

Return JSON only: {"record_indices": [i0, i1, ...]} — i-th value = record index (0-based) for i-th plant, or -1."""

    raw = llm.invoke([
        SystemMessage(content="Return JSON only."),
        HumanMessage(content=f"Plants (order): {plants_list}\n\nRecords:\n{records_json}\n\n{prompt}"),
    ]).content or ""

    result: list[dict | None] = [None] * len(plant_names)
    try:
        j = re.search(r'\{[\s\S]*\}', raw)
        if j:
            data = json.loads(j.group(0))
            indices = data.get("record_indices", [])
            if isinstance(indices, list):
                for i, ri in enumerate(indices):
                    if i >= len(plant_names):
                        break
                    if isinstance(ri, int) and 0 <= ri < len(records):
                        result[i] = records[ri]
    except (json.JSONDecodeError, KeyError, TypeError):
        pass
    return result


def _merge_allergy_records(records: list[dict], llm: Any = None) -> list[dict]:
    if not records:
        return []
    plants = [r.get("plant_identification", "") for r in records]
    canonical_map = _plant_canonical_batch_llm(plants, llm) if llm else {p: (p or "").strip() for p in plants}
    by_key: dict[str, dict] = {}
    for r in records:
        plant = r.get("plant_identification", "")
        key = canonical_map.get(plant, (plant or "").strip()) or plant
        if not key:
            continue
        if key not in by_key:
            by_key[key] = dict(r)
            by_key[key]["plant_identification"] = key
            continue
        existing = by_key[key]
        syms = set(existing.get("symptoms_reported") or []) | set(r.get("symptoms_reported") or [])
        existing["symptoms_reported"] = sorted(syms) if syms else []
        e_sev = _SEVERITY_ORDER.get((existing.get("severity") or "").lower(), 0)
        r_sev = _SEVERITY_ORDER.get((r.get("severity") or "").lower(), 0)
        if r_sev > e_sev:
            existing["severity"] = r.get("severity", existing.get("severity", "mild"))
    return list(by_key.values())


def _get_allergy_records(user_id: str | None = None, llm: Any = None) -> list[dict]:
    uid = user_id or (_CURRENT_USER and _CURRENT_USER.get("user_id")) or CONDITIONS_USER_ID
    data = _api_get(f"/users/{uid}/conditions")
    if data and isinstance(data.get("allergies"), list):
        records = []
        _skip = ("", "unknown", "unknown plant")
        for a in data["allergies"]:
            if not isinstance(a, dict):
                continue
            pid = (a.get("plant_identification") or "").strip()
            if not pid or pid.lower() in _skip:
                continue
            records.append({"plant_identification": pid, "symptoms_reported": a.get("symptoms_reported") or [], "severity": a.get("severity", "mild"), "notes": a.get("notes", "")})
        return _merge_allergy_records(records, llm)
    return []


def _search_plant_knowledge_via_api(plant_name: str, top: int = 5) -> list[dict]:
    """POST /plant-knowledge/search — RAG search. Returns list of dicts with plant_identification, allergy_relevance, peak_season, symptoms."""
    data = _api_post("/plant-knowledge/search", json_data={"query": (plant_name or "").strip(), "top_k": top})
    if not data or not isinstance(data.get("results"), list):
        return []
    results = []
    for r in data["results"]:
        if isinstance(r, dict) and r.get("plant_identification"):
            results.append({
                "plant_identification": r.get("plant_identification", ""),
                "allergy_relevance": r.get("allergy_relevance") or "",
                "peak_season": r.get("peak_season") or "",
                "symptoms": r.get("symptoms") or "",
            })
    return results


def _search_plant_knowledge_azure(plant_name: str, top: int = 5) -> list[dict]:
    """Query Azure AI Search for plant allergy knowledge (direct SDK fallback). Returns list of dicts with plant_identification, allergy_relevance, peak_season, symptoms."""
    endpoint = os.environ.get("AZURE_SEARCH_ENDPOINT", "").rstrip("/")
    key = os.environ.get("AZURE_SEARCH_KEY") or os.environ.get("AZURE_SEARCH_API_KEY")
    index_name = os.environ.get("AZURE_SEARCH_INDEX", "plant-knowledge-rag")
    if not endpoint or not key:
        _log("plant_knowledge", "Azure Search not configured (AZURE_SEARCH_ENDPOINT, AZURE_SEARCH_KEY)")
        return []
    try:
        from azure.core.credentials import AzureKeyCredential
        from azure.search.documents import SearchClient

        client = SearchClient(endpoint, index_name, AzureKeyCredential(key))
        search_results = client.search(
            search_text=plant_name,
            select=["id", "chunk", "allergy_relevance", "peak_season", "symptoms"],
            top=top,
        )
        results = []
        seen_ids: set[str] = set()
        for doc in search_results:
            doc_id = doc.get("id")
            if doc_id and doc_id in seen_ids:
                continue
            if doc_id:
                seen_ids.add(doc_id)
            info = {
                "plant_identification": doc.get("chunk") or doc.get("id", ""),
                "allergy_relevance": doc.get("allergy_relevance", ""),
                "peak_season": doc.get("peak_season", ""),
            }
            if doc.get("symptoms"):
                info["symptoms"] = doc["symptoms"]
            results.append(info)
        return results
    except Exception as e:
        _log("plant_knowledge", "Azure Search failed: %s", e)
        return []


def _llm_generate_plant_knowledge(plant_name: str, llm: Any) -> dict | None:
    from langchain_core.messages import HumanMessage, SystemMessage
    if not llm or not (plant_name or "").strip():
        return None
    prompt = f'''Generate allergy info for "{plant_name}". Return JSON only with: id, plant_identification, allergy_relevance, peak_season, symptoms.
plant_identification MUST be in format "Common name (Latin genus)" e.g. "Ragweed (Ambrosia)", "Common Ragweed (Ambrosia artemisiifolia)", "Lavender (Lavandula)".'''
    raw = llm.invoke([SystemMessage(content="Return JSON only."), HumanMessage(content=prompt)]).content or ""
    if "```" in raw:
        start, end = raw.find("{"), raw.rfind("}") + 1
        if start >= 0 and end > start:
            raw = raw[start:end]
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("plant_identification"):
            return {"id": (data.get("id") or "").strip() or re.sub(r"[^a-z0-9]+", "-", plant_name.lower().strip()).strip("-"), "plant_identification": str(data.get("plant_identification", "")).strip(), "allergy_relevance": str(data.get("allergy_relevance", "")).strip(), "peak_season": str(data.get("peak_season", "")).strip(), "symptoms": str(data.get("symptoms", "")).strip()}
    except json.JSONDecodeError:
        pass
    return None


def _add_plant_knowledge_via_api(doc: dict) -> bool:
    """POST /plant-knowledge — add or upsert plant in Cosmos DB via API."""
    doc_id = (doc.get("id") or "").strip()
    if not doc_id:
        return False
    payload = {
        "id": doc_id,
        "plant_identification": (doc.get("plant_identification") or "").strip(),
        "allergy_relevance": (doc.get("allergy_relevance") or "").strip(),
        "peak_season": (doc.get("peak_season") or "").strip(),
        "symptoms": (doc.get("symptoms") or "").strip(),
    }
    data = _api_post("/plant-knowledge", json_data=payload)
    if data and data.get("status") == "ok":
        return True
    _log("plant_knowledge", "API add plant failed: %s", data)
    return False


def _add_plant_to_cosmos(doc: dict) -> bool:
    """Add plant to Cosmos DB (direct SDK fallback)."""
    endpoint = os.environ.get("COSMOS_ENDPOINT") or os.environ.get("COSMOS_URI")
    key = os.environ.get("COSMOS_KEY") or os.environ.get("COSMOS_PRIMARY_KEY")
    database_name = os.environ.get("COSMOS_DATABASE", "AirAware")
    container_name = os.environ.get("COSMOS_PLANT_CONTAINER", "plant_knowledge")
    if not endpoint or not key:
        return False
    doc_id = doc.get("id")
    if not doc_id:
        return False
    try:
        from azure.cosmos import CosmosClient
        client = CosmosClient(endpoint, key)
        container = client.get_database_client(database_name).get_container_client(container_name)
        container.upsert_item(doc)
        return True
    except Exception:
        return False


def _llm_is_real_plant(plant_name: str, llm: Any) -> bool:
    """LLM fallback: is this string a real plant species? Exclude memes, jokes, non-plant terms."""
    from langchain_core.messages import HumanMessage, SystemMessage
    if not llm or not (plant_name or "").strip():
        return False
    key = (plant_name or "").strip().lower()
    if key == "unknown plant":
        return False
    prompt = f'''Is "{plant_name}" a real plant species (e.g. grass, oak, ragweed, lavender)? Exclude memes, jokes, or non-plant terms (e.g. "ninja" is not a plant).
Return JSON only: {{"is_plant": true|false}}'''
    raw = (llm.invoke([SystemMessage(content="Return JSON only."), HumanMessage(content=prompt)]).content or "").strip()
    m = re.search(r'"is_plant"\s*:\s*(true|false)', raw, re.I)
    return bool(m and m.group(1).lower() == "true")


def _get_plant_knowledge(plant_name: str, llm: Any = None) -> dict | None:
    key = (plant_name or "").strip()
    if not key:
        return None
    # 1) RAG search via API (POST /plant-knowledge/search)
    results = _search_plant_knowledge_via_api(key, top=5)
    if results:
        _log("plant_knowledge", "RAG hit (API): found %d result(s) for %r", len(results), key)
        return dict(results[0])
    _log("plant_knowledge", "RAG miss: no results for %r", key)
    # 2) LLM fallback: only generate and add if it's a real plant
    if llm:
        if not _llm_is_real_plant(key, llm):
            _log("plant_knowledge", "LLM fallback: %r not recognized as a plant, skipping", key)
            return None
        info = _llm_generate_plant_knowledge(key, llm)
        if info:
            if _add_plant_knowledge_via_api(info):
                _log("plant_knowledge", "LLM generated and saved via API for %r", key)
            else:
                _log("plant_knowledge", "LLM generated but API save failed for %r", key)
            return {"plant_identification": info.get("plant_identification", ""), "allergy_relevance": info.get("allergy_relevance", ""), "peak_season": info.get("peak_season", ""), "symptoms": info.get("symptoms", "")}
    return None


def _resolve_plant_to_official_name(plant_name: str, llm: Any = None) -> str:
    """
    Resolve a common or casual plant name to official 'Common name (Latin)' format.
    Uses plant knowledge (RAG + LLM generate). Returns the given name if not found.
    """
    if not (plant_name or "").strip():
        return plant_name or ""
    info = _get_plant_knowledge(plant_name, llm)
    if info and (info.get("plant_identification") or "").strip():
        return (info["plant_identification"] or plant_name).strip()
    return plant_name.strip()


def _get_dummy_plant_identification() -> dict:
    path = DATA_DIR / "plant_identification_fallback.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return dict(DUMMY_PLANT_IDENTIFICATION)


@lru_cache(maxsize=4)
def _get_vision_llm(max_tokens: int = 1024):
    retry_attempts = _env_int("AIRAWARE_LLM_RETRY_ATTEMPTS", 5)
    retry_base_s = _env_float("AIRAWARE_LLM_RETRY_BASE_SECONDS", 0.6)
    retry_max_s = _env_float("AIRAWARE_LLM_RETRY_MAX_SECONDS", 8.0)
    retry_jitter = _env_float("AIRAWARE_LLM_RETRY_JITTER", 0.2)

    def _wrap_with_retry(obj: Any) -> Any:
        return _RetryingLLM(
            obj,
            max_attempts=retry_attempts,
            base_delay_s=retry_base_s,
            max_delay_s=retry_max_s,
            jitter_ratio=retry_jitter,
        )

    api_key = os.getenv("OPENAI_API_KEY", "")
    if api_key:
        try:
            from langchain_openai import ChatOpenAI
            base_url = os.getenv("OPENAI_BASE_URL", "").rstrip("/")
            model = os.getenv("AIRAWARE_MODEL", "gpt-4o-mini")
            kwargs = {
                "model": model,
                "temperature": 0,
                "max_tokens": max_tokens,
                "max_retries": 0,  # handled by our explicit backoff wrapper
            }
            if base_url:
                kwargs["base_url"] = base_url
            return _wrap_with_retry(ChatOpenAI(api_key=api_key, **kwargs))
        except Exception:
            pass
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", os.getenv("FOUNDRY_EMBEDDINGS_ENDPOINT", "")).rstrip("/")
    key = os.getenv("AZURE_OPENAI_KEY", os.getenv("AZURE_OPENAI_API_KEY", os.getenv("FOUNDRY_EMBEDDINGS_KEY", "")))
    if endpoint and key:
        if "services.ai.azure.com" in endpoint and not endpoint.endswith("/models"):
            endpoint = endpoint + "/models"
        try:
            from langchain_openai import AzureChatOpenAI
            deployment = os.getenv("AZURE_VISION_DEPLOYMENT", os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o"))
            return _wrap_with_retry(
                AzureChatOpenAI(
                    azure_endpoint=endpoint,
                    api_key=key,
                    azure_deployment=deployment,
                    api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
                    temperature=0,
                    max_tokens=max_tokens,
                    max_retries=0,  # handled by our explicit backoff wrapper
                )
            )
        except Exception:
            pass
    return None


def save_picture(image_bytes: bytes, image_path: str | Path, user_id: str | None = None) -> None:
    path = Path(image_path)
    mime = MIME_BY_EXT.get(path.suffix.lower(), "image/jpeg")
    filename = path.name or f"upload{path.suffix}"
    uid = user_id or (_CURRENT_USER and _CURRENT_USER.get("user_id")) or DISPLAY_USER_ID
    try:
        import requests
        base = os.environ.get("AIRAWARE_API_URL", "http://127.0.0.1:8000").rstrip("/")
        url = f"/users/{uid}/images"
        headers = {}
        if _AUTH_TOKEN:
            headers["Authorization"] = f"Bearer {_AUTH_TOKEN}"
        requests.post(f"{base}{url}", files={"file": (filename, image_bytes, mime)}, headers=headers or None, timeout=30).raise_for_status()
    except Exception as e:
        _log("api", "Image upload failed: %s", e)


def _mime_from_path(image_path: str | Path) -> str:
    return MIME_BY_EXT.get(Path(image_path).suffix.lower(), "image/jpeg")


def _save_allergy_record(data: dict, user_id: str | None = None) -> str:
    uid = user_id or (_CURRENT_USER and _CURRENT_USER.get("user_id")) or CONDITIONS_USER_ID
    payload = {"plant_identification": data.get("plant_identification", ""), "symptoms_reported": data.get("symptoms_reported") or [], "severity": data.get("severity", "mild"), "notes": data.get("notes", "")}
    if data.get("image_id"):
        payload["image_id"] = data["image_id"]
    result = _api_post(f"/users/{uid}/conditions/allergies", json_data=payload)
    if result is not None:
        return "Memory updated"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    llm = _get_vision_llm()
    records = _get_allergy_records(user_id=uid, llm=llm)
    records.append(data)
    merged = _merge_allergy_records(records, llm)
    ALLERGIES_JSON.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    return "Memory updated"


def _save_health_condition(data: dict, user_id: str | None = None) -> str:
    """Record a general health condition (e.g. asthma, COPD) for the user.

    Tries to POST to the backend `/users/{user_id}/conditions` endpoint. If that fails
    it falls back to a local JSON file under DATA_DIR/health_conditions.json.
    """
    uid = user_id or (_CURRENT_USER and _CURRENT_USER.get("user_id")) or CONDITIONS_USER_ID
    record = {
        "type": data.get("type", "").strip() or data.get("condition_name", "").strip(),
        "description": data.get("description", "").strip(),
        "severity": data.get("severity", "mild"),
        "notes": data.get("notes", ""),
    }
    # Primary: try API
    result = _api_post(f"/users/{uid}/conditions", json_data=record)
    if result is not None:
        return "Memory updated"

    # Fallback: local JSON file
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    existing: list[dict] = []
    if HEALTH_CONDITIONS_JSON.exists():
        try:
            existing = json.loads(HEALTH_CONDITIONS_JSON.read_text(encoding="utf-8")) or []
            if not isinstance(existing, list):
                existing = []
        except Exception:
            existing = []
    record_with_uid = {"user_id": uid, **record}
    existing.append(record_with_uid)
    HEALTH_CONDITIONS_JSON.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    return "Memory updated"


def _parse_input(line: str) -> tuple[str | None, str, str | None]:
    line = line.strip()
    if not line:
        return None, "", None
    full_path = Path(line)
    if full_path.suffix.lower() in MIME_BY_EXT and full_path.exists():
        return line, "What plant is this?", None
    for sep in (",", " ", "\t"):
        if sep in line:
            parts = line.split(sep, 1)
            first, rest = parts[0].strip(), parts[1].strip() if len(parts) > 1 else ""
            path = Path(first)
            if path.suffix.lower() in MIME_BY_EXT and path.exists():
                return first, rest or "What plant is this?", None
            if path.suffix.lower() in MIME_BY_EXT and not path.exists():
                return None, line, first
    parts = line.split(maxsplit=1)
    first, rest = parts[0], parts[1].strip() if len(parts) > 1 else ""
    path = Path(first)
    if path.suffix.lower() in MIME_BY_EXT and path.exists():
        return first, rest or "What plant is this?", None
    if path.suffix.lower() in MIME_BY_EXT and not path.exists():
        return None, line, first
    return None, line, None


def _is_direct_answer_to_interrupt(user_reply: str, interrupt_question: str, llm: Any) -> bool:
    reply = (user_reply or "").strip()
    if not reply:
        return True
    if not llm:
        return True
    from langchain_core.messages import HumanMessage, SystemMessage
    prompt = f"""We asked the user: "{interrupt_question}"
User replied: "{user_reply}"

Decide: Is the user directly answering our question (so we should resume and handle their message), or are they only changing subject / confused?
- direct_answer: when the user is answering our question (yes, no, or symptoms) OR when they combine an answer with a request to list their allergies / what are my allergies (e.g. "yes, im sneezing, what are my allergies?", "no, but list me all my allergies"). We will resume and both save their answer and answer the list request.
- new_question: when the user is (1) changing the subject (e.g. "what's the weather?"), (2) only expressing praise/thanks/chitchat, (3) confused or not answering (e.g. "what are you talking about?"), with no answer to our symptom question. Do NOT use new_question when they combined an answer with "list my allergies" or "what are my allergies" — that is direct_answer.

Return JSON only: {{"reply_type": "direct_answer"}} or {{"reply_type": "new_question"}}"""
    try:
        raw = llm.invoke([SystemMessage(content="Return JSON only."), HumanMessage(content=prompt)]).content or ""
        m = re.search(r'"reply_type"\s*:\s*"([^"]+)"', raw, re.I)
        return m.group(1).lower() == "direct_answer" if m else True
    except Exception:
        return True


SYSTEM_PROMPT = """You are a plant classifier and allergy consultant. Identify plants, explain allergy relevance, state peak season. Do not diagnose. Separate facts from interpretation."""
IDENTIFY_PLANT_PROMPT = """Identify the plant in this image. Return JSON only:
{"plant_identification": "common and/or scientific name", "confidence": "high"|"medium"|"low", "allergy_relevance": "brief note", "peak_season": "when it triggers allergies"}
No other text."""
TOOLS_SYSTEM_ADDON = """
You have tools: identify_plant (call FIRST for images), get_allergy_records, classify_allergy_feedback (only when user reports symptoms).
For "am I allergic to this?" with image: call identify_plant, then get_allergy_records. Give direct yes/no based on their records."""
