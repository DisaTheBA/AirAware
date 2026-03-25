"""
Helper and business functions for the AirAware frontend.
Extracted from airaware_ui.py. Imports constants from data.py.
"""

import concurrent.futures
import html
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components

from data import (
    AUTH_CACHE_PATH,
    AIR_QUALITY_API_URL,
    CITY_TO_API,
    COSMOSDB_API_URL,
    OPEN_METEO_URL,
    PARAM_TO_API,
    PARAMETERS,
    POLLUTANT_IMAGES,
    POLLUTANT_INFO,
    PROJECT_ROOT,
    SHORT_INFO,
    SHOW_ERROR_ON_API_FAIL,
    STATUS_THRESHOLDS,
    UNITS,
    WEATHER_COORDS,
    WHO_GUIDELINES,
    NEW_GUIDELINES
)

# Module-level state for LLM warmup and title generation (exported for main UI)
_llm_warmup_done = threading.Event()
_TITLE_EXECUTOR = concurrent.futures.ThreadPoolExecutor(max_workers=2)


# -------------------------------------------------
# JS helper
# -------------------------------------------------
def _enable_instant_sidebar_search():
    """Autosubmit the sidebar search input on keypress (debounced), no Enter required."""
    components.html(
        """
        <script>
        (function () {
          try {
            const KEY = "__airaware_instant_sidebar_search_v2__";
            const root = window.parent;
            if (!root || !root.document) return;

            const bind = () => {
              const doc = root.document;
              const input =
                doc.querySelector('.st-key-chat_sidebar_search input') ||
                doc.querySelector('input[placeholder="Search chats..."]');
              const triggerBtn = doc.querySelector('.st-key-chat_search_live_trigger button');
              if (!input) return;
              if (!triggerBtn) return;
              if (input.dataset.airawareInstantBound === "1") return;
              input.dataset.airawareInstantBound = "1";

              let timer = null;
              let lastCommitted = input.value || "";
              input.addEventListener("input", function () {
                const nextVal = input.value || "";
                clearTimeout(timer);
                timer = setTimeout(function () {
                  if (nextVal === lastCommitted) return;
                  lastCommitted = nextVal;
                  triggerBtn.click();
                }, 120);
              });
            };

            // Keep a single binder on parent to avoid duplicate listeners.
            if (!root[KEY]) {
              root[KEY] = bind;
            }
            root[KEY]();
            setTimeout(root[KEY], 120);
            setTimeout(root[KEY], 500);
            setTimeout(root[KEY], 1200);
            // Safety: if DOM mounts late, keep trying for a short period.
            if (!root[KEY + "_interval"]) {
              let tries = 0;
              root[KEY + "_interval"] = root.setInterval(function () {
                tries += 1;
                root[KEY]();
                if (tries > 40) {
                  root.clearInterval(root[KEY + "_interval"]);
                  root[KEY + "_interval"] = null;
                }
              }, 250);
            }
          } catch (e) {
            // no-op
          }
        })();
        </script>
        """,
        height=0,
        width=0,
    )


# -------------------------------------------------
# LLM Warmup
# -------------------------------------------------
def _run_llm_warmup():
    """Warm LLM + compiled graph in background so first user turn is faster."""
    try:
        _env_path = PROJECT_ROOT / ".env"
        if _env_path.exists():
            try:
                from dotenv import load_dotenv
                load_dotenv(_env_path, override=True)
            except ImportError:
                pass
        from Chatbot.chat_graph import get_compiled_parent_graph
        from Chatbot.core import _get_vision_llm
        from langchain_core.messages import HumanMessage

        # Warm graph compile cache and LLM client cache.
        get_compiled_parent_graph()
        llm = _get_vision_llm()
        if llm:
            llm.invoke([HumanMessage(content="OK")])
    except Exception:
        pass
    finally:
        _llm_warmup_done.set()


def _start_background_warmup() -> None:
    if st.session_state.get("llm_warmup_started"):
        return
    st.session_state.llm_warmup_started = True
    thread = threading.Thread(target=_run_llm_warmup, name="airaware-llm-warmup", daemon=True)
    thread.start()


# -------------------------------------------------
# Auth cache
# -------------------------------------------------
def _load_auth_cache():
    """Load cached tokens from file. Returns dict or None."""
    try:
        if AUTH_CACHE_PATH.exists():
            with open(AUTH_CACHE_PATH, encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return None


def _save_auth_cache(access_token: str, refresh_token: str, user: dict):
    """Persist tokens to file for recovery when session state loses refresh_token."""
    try:
        data = {
            "user_id": (user or {}).get("user_id"),
            "access_token": access_token,
            "refresh_token": refresh_token,
            "user": user,
        }
        with open(AUTH_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass


def _restore_refresh_token_from_cache():
    """If session has user but no refresh_token, try to restore from cache."""
    user = st.session_state.get("user")
    user_id = (user or {}).get("user_id") if user else None
    if not user_id or st.session_state.get("refresh_token"):
        return
    cached = _load_auth_cache()
    if cached and cached.get("user_id") == user_id and cached.get("refresh_token"):
        st.session_state.refresh_token = cached["refresh_token"]
        if cached.get("access_token"):
            st.session_state.access_token = cached["access_token"]


# -------------------------------------------------
# SIMPLE API HELPER
# -------------------------------------------------
def api_get(url):
    """Call a GET API. Returns the JSON response, or None if something went wrong.
    If SHOW_ERROR_ON_API_FAIL is True, shows an error message in the app."""
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        if SHOW_ERROR_ON_API_FAIL:
            st.error(f"API error ({url}): {e}")
        return None


@st.cache_data(ttl=120, show_spinner=False)
def _api_get_public_cached(url: str):
    """Cached GET for public (non-auth) API endpoints used by dashboard widgets."""
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


def _auth_refresh():
    """Try to refresh access token. Returns new access_token or None."""
    ref = st.session_state.get("refresh_token")
    if not ref:
        return None
    try:
        r = requests.post(
            f"{COSMOSDB_API_URL}/auth/refresh",
            json={"refresh_token": ref},
            headers={"Content-Type": "application/json"},
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()
        st.session_state.access_token = data["access_token"]
        st.session_state.refresh_token = data["refresh_token"]
        st.session_state.auth_last_refresh_ts = time.time()
        if data.get("user"):
            st.session_state.user = data["user"]
        _save_auth_cache(
            st.session_state.access_token,
            st.session_state.refresh_token,
            st.session_state.user or {},
        )
        return st.session_state.access_token
    except Exception:
        st.session_state.access_token = None
        st.session_state.refresh_token = None
        st.session_state.user = None
        st.session_state.auth_last_refresh_ts = 0.0
        return None


def _bootstrap_auth_from_cache():
    """On reload, restore auth/session from cache so user stays logged in when possible."""
    if st.session_state.get("auth_bootstrap_done"):
        return
    st.session_state.auth_bootstrap_done = True
    if st.session_state.get("user") and st.session_state.get("access_token"):
        return
    cached = _load_auth_cache()
    if not cached:
        return
    if cached.get("refresh_token"):
        st.session_state.refresh_token = cached.get("refresh_token")
    if cached.get("access_token"):
        st.session_state.access_token = cached.get("access_token")
    if cached.get("user"):
        st.session_state.user = cached.get("user")
    # Avoid blocking reload with an immediate refresh; refresh lazily on demand.
    if not st.session_state.get("access_token") and st.session_state.get("refresh_token"):
        _auth_refresh()
    else:
        st.session_state.auth_last_refresh_ts = time.time()


def api_get_auth(url):
    """GET with Bearer token. On 401 tries refresh once, then returns None and clears auth."""
    token = st.session_state.get("access_token")
    if not token:
        return None
    try:
        r = requests.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=10)
        if r.status_code == 401:
            new_token = _auth_refresh()
            if new_token:
                r = requests.get(url, headers={"Authorization": f"Bearer {new_token}"}, timeout=10)
            if r.status_code == 401:
                st.session_state.user = None
            st.session_state.access_token = None
            st.session_state.refresh_token = None
            if SHOW_ERROR_ON_API_FAIL:
                st.error("Session expired. Please log in again.")
            return None
        r.raise_for_status()
        return r.json()
    except Exception as e:
        if SHOW_ERROR_ON_API_FAIL:
            st.error(f"API error: {e}")
        return None


def api_delete_auth(url):
    """DELETE with Bearer token. Returns True on success, False otherwise."""
    token = st.session_state.get("access_token")
    if not token:
        return False
    try:
        r = requests.delete(url, headers={"Authorization": f"Bearer {token}"}, timeout=10)
        if r.status_code == 401:
            new_token = _auth_refresh()
            if new_token:
                r = requests.delete(url, headers={"Authorization": f"Bearer {new_token}"}, timeout=10)
            if r.status_code == 401:
                st.session_state.user = None
                st.session_state.access_token = None
                st.session_state.refresh_token = None
                if SHOW_ERROR_ON_API_FAIL:
                    st.error("Session expired. Please log in again.")
                return False
        r.raise_for_status()
        return True
    except Exception as e:
        if SHOW_ERROR_ON_API_FAIL:
            st.error(f"API error: {e}")
        return False


def api_post_auth(url, json_body):
    """POST JSON with Bearer token. Returns response dict or None. On 401 tries refresh once."""
    token = st.session_state.get("access_token")
    if not token:
        return None
    try:
        r = requests.post(
            url,
            json=json_body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
            timeout=10,
        )
        if r.status_code == 401:
            new_token = _auth_refresh()
            if new_token:
                r = requests.post(
                    url,
                    json=json_body,
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {new_token}"},
                    timeout=10,
                )
            if r.status_code == 401:
                st.session_state.user = None
                st.session_state.access_token = None
                st.session_state.refresh_token = None
                if SHOW_ERROR_ON_API_FAIL:
                    st.error("Session expired. Please log in again.")
                return None
        r.raise_for_status()
        return r.json() if r.text else {}
    except Exception as e:
        if SHOW_ERROR_ON_API_FAIL:
            st.error(f"API error: {e}")
        return None


def api_post_file_auth(url, file_name, file_bytes, content_type):
    """POST multipart file with Bearer token. Returns response dict or None. On 401 tries refresh once."""
    token = st.session_state.get("access_token")
    if not token:
        return None

    def _do_post(auth_token):
        return requests.post(
            url,
            files={"file": (file_name, file_bytes, content_type)},
            headers={"Authorization": f"Bearer {auth_token}"},
            timeout=20,
        )

    try:
        r = _do_post(token)
        if r.status_code == 401:
            new_token = _auth_refresh()
            if new_token:
                r = _do_post(new_token)
            if r.status_code == 401:
                st.session_state.user = None
                st.session_state.access_token = None
                st.session_state.refresh_token = None
                if SHOW_ERROR_ON_API_FAIL:
                    st.error("Session expired. Please log in again.")
                return None
        r.raise_for_status()
        return r.json() if r.text else {}
    except Exception as e:
        if SHOW_ERROR_ON_API_FAIL:
            st.error(f"API error: {e}")
        return None


def api_post(url, json_body):
    """POST JSON. Returns (data, status_code, error_dict). On success data is the JSON body; on failure data is None and error_dict may have 'detail'."""
    try:
        r = requests.post(
            url,
            json=json_body,
            headers={"Content-Type": "application/json"},
            timeout=10,
        )
        try:
            body = r.json() if r.text else {}
        except Exception:
            body = {}
        if not r.ok:
            return None, r.status_code, body
        return body, r.status_code, None
    except Exception as e:
        if SHOW_ERROR_ON_API_FAIL:
            st.error(f"API error: {e}")
        return None, 0, None


# -------------------------------------------------
# Session management
# -------------------------------------------------
def fetch_sessions(user_id):
    """List sessions for user. Returns list of {session_id, title, updated_at, message_count}."""
    data = api_get_auth(f"{COSMOSDB_API_URL}/users/{user_id}/sessions?limit=50")
    if not data:
        return []
    return data.get("sessions", [])


def fetch_session(user_id, session_id):
    """Load a session with full messages. Returns dict or None."""
    return api_get_auth(f"{COSMOSDB_API_URL}/users/{user_id}/sessions/{session_id}")


def create_session(user_id, title="New chat"):
    """Create a new session. Returns session dict or None."""
    return api_post_auth(
        f"{COSMOSDB_API_URL}/users/{user_id}/sessions",
        {"title": title},
    )


def append_session_message(user_id, session_id, role, content):
    """Append a message to a session. role: 'human'|'assistant'."""
    return api_post_auth(
        f"{COSMOSDB_API_URL}/users/{user_id}/sessions/{session_id}/messages",
        {"role": role, "content": content},
    )


def update_session_title(user_id, session_id, title):
    """Update session title. Returns response dict or None."""
    try:
        headers = {"Content-Type": "application/json"}
        if st.session_state.access_token:
            headers["Authorization"] = f"Bearer {st.session_state.access_token}"
        r = requests.patch(
            f"{COSMOSDB_API_URL}/users/{user_id}/sessions/{session_id}",
            json={"title": title},
            headers=headers,
            timeout=10,
        )
        if r.status_code == 401 and st.session_state.refresh_token:
            new_token = _auth_refresh()
            if new_token:
                r = requests.patch(
                    f"{COSMOSDB_API_URL}/users/{user_id}/sessions/{session_id}",
                    json={"title": title},
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {new_token}"},
                    timeout=10,
                )
        r.raise_for_status()
        return r.json() if r.text else {}
    except Exception:
        return None


def delete_session(user_id, session_id):
    """Delete a session. Returns True on success."""
    return api_delete_auth(f"{COSMOSDB_API_URL}/users/{user_id}/sessions/{session_id}")


def toggle_session_menu(session_id):
    """Open/close the per-session options menu."""
    current = st.session_state.get("open_session_menu_id")
    st.session_state.open_session_menu_id = None if current == session_id else session_id


def close_session_menu():
    st.session_state.open_session_menu_id = None


@st.dialog("Chat options")
def render_session_options_dialog(user_id, session_id, session_title):
    st.caption(session_title or "Selected chat")
    if st.button("Delete chat", key=f"dialog_delete_{session_id}", type="secondary", width='stretch'):
        st.session_state.open_session_menu_id = None
        if delete_session(user_id, session_id):
            st.session_state.session_cache.pop(session_id, None)
            st.session_state.session_title_memory.pop(session_id, None)
            if st.session_state.sessions_list_cache:
                st.session_state.sessions_list_cache = [
                    row for row in st.session_state.sessions_list_cache
                    if row.get("session_id") != session_id
                ]
            if session_id == st.session_state.current_session_id:
                st.session_state.chat_history = []
                st.session_state.plant_image = None
                st.session_state.chatbot_last_state = None
                st.session_state.current_session_id = None
                st.session_state.current_session_title = None
            st.rerun()
    if st.button("Close", key=f"dialog_close_{session_id}", width='stretch', on_click=close_session_menu):
        st.rerun()


def open_upload_dialog():
    st.session_state.upload_dialog_open = True


def close_upload_dialog(reset_widget=True):
    st.session_state.upload_dialog_open = False
    if reset_widget:
        st.session_state.upload_dialog_nonce = int(st.session_state.get("upload_dialog_nonce", 0)) + 1


@st.dialog("Upload plant image")
def render_upload_dialog():
    st.caption("Drag and drop an image here, or browse from your computer.")
    uploader_key = f"plant_uploader_dialog_{int(st.session_state.get('upload_dialog_nonce', 0))}"
    uploaded = st.file_uploader(
        "Plant image",
        type=["png", "jpg", "jpeg"],
        key=uploader_key,
        label_visibility="collapsed",
    )
    if uploaded is not None:
        try:
            uploaded.seek(0)
        except Exception:
            pass
        st.image(uploaded, width=220)

    col_attach, col_close = st.columns(2)
    with col_attach:
        attach_clicked = st.button(
            "Use image",
            key=f"{uploader_key}_attach",
            width='stretch',
            type="primary",
            disabled=uploaded is None,
        )
    with col_close:
        close_clicked = st.button(
            "Close",
            key=f"{uploader_key}_close",
            width='stretch',
        )

    if attach_clicked and uploaded is not None:
        st.session_state.plant_image = uploaded
        close_upload_dialog(reset_widget=True)
        st.rerun()
    if close_clicked:
        close_upload_dialog(reset_widget=True)
        st.rerun()


def render_login_page():
    """Show login/register form. Endpoints match cosmosDB/routers/auth.py (POST /auth/register, /auth/login, /auth/refresh)."""
    st.title("AirAware")
    st.caption("Log in or create an account to continue.")
    st.markdown("<br>", unsafe_allow_html=True)

    mode = st.radio("Mode", ["Login", "Register"], horizontal=True, label_visibility="collapsed")
    is_register = mode == "Register"

    with st.form("auth_form"):
        if is_register:
            name = st.text_input("Name", placeholder="Your name (optional)", autocomplete="off")
        email = st.text_input("Email", placeholder="you@example.com", autocomplete="off")
        password = st.text_input(
            "Password",
            type="password",
            autocomplete="off",
            help="At least 8 characters for new accounts." if is_register else None,
        )
        submitted = st.form_submit_button("Register" if is_register else "Log in")

    if submitted:
        if not email or not password:
            st.warning("Please enter email and password.")
            return
        if is_register and len(password) < 8:
            st.warning("Password must be at least 8 characters.")
            return
        if is_register:
            data, status, err = api_post(
                f"{COSMOSDB_API_URL}/auth/register",
                {"email": email, "password": password, "name": (name or "").strip() or None},
            )
        else:
            data, status, err = api_post(f"{COSMOSDB_API_URL}/auth/login", {"email": email, "password": password})
        if data:
            st.session_state.access_token = data["access_token"]
            st.session_state.refresh_token = data.get("refresh_token") or data.get("refreshToken")
            st.session_state.user = data["user"]
            st.session_state.auth_last_refresh_ts = time.time()
            if st.session_state.refresh_token:
                _save_auth_cache(
                    st.session_state.access_token,
                    st.session_state.refresh_token,
                    st.session_state.user or {},
                )
            st.success("Welcome! Loading AirAware...")
            st.rerun()
        else:
            detail = (err or {}).get("detail", "Check your email and password.")
            st.error(detail)


# -------------------------------------------------
# DATA FUNCTIONS
# -------------------------------------------------
def get_current_data(city):
    """Get current air quality for the selected city. Uses real API for Cape Town, London, Zagreb, Berlin, and Madrid."""
    if city not in CITY_TO_API:
        if SHOW_ERROR_ON_API_FAIL:
            st.error(f"No API data for city: {city}")
        return None

    country, locality = CITY_TO_API[city]
    base = f"{AIR_QUALITY_API_URL}/air-quality/{country}/{locality}"
    result = {}

    for display_name, api_param in PARAM_TO_API.items():
        url = f"{base}/{api_param}/daily/latest?days=1"
        js = _api_get_public_cached(url)
        if js is None:
            if SHOW_ERROR_ON_API_FAIL:
                st.error(f"API error ({url}): request failed")
            return None
        if js is None or not js.get("data"):
            return None
        row = js["data"][0]
        value = row.get("avg") if row.get("avg") is not None else row.get("value")
        if value is None:
            return None
        result[display_name] = round(float(value), 1) if display_name != "CO" else round(float(value), 2)
        if "updated_at" not in result and row.get("datetime_from"):
            result["updated_at"] = row["datetime_from"][:16].replace("T", " ")

    if "updated_at" not in result:
        result["updated_at"] = datetime.now().strftime("%d %b %Y, %H:%M")
    return result


def get_trend_data(city, parameter, days=7):
    """Get last N days of air quality for the selected city and pollutant. Uses real API for Cape Town, London, Zagreb, Berlin, and Madrid."""
    if city not in CITY_TO_API:
        if SHOW_ERROR_ON_API_FAIL:
            st.error(f"No API data for city: {city}")
        return None

    country, locality = CITY_TO_API[city]
    api_param = PARAM_TO_API[parameter]
    url = f"{AIR_QUALITY_API_URL}/air-quality/{country}/{locality}/{api_param}/daily/latest?days={days}"
    js = _api_get_public_cached(url)
    if js is None:
        if SHOW_ERROR_ON_API_FAIL:
            st.error(f"API error ({url}): request failed")
        return None
    if js is None or not js.get("data"):
        return None

    rows = []
    for row in js["data"]:
        dt = row.get("datetime_from")
        val = row.get("avg") if row.get("avg") is not None else row.get("value")
        if dt and val is not None:
            rows.append({"date": pd.to_datetime(dt).date(), "value": float(val)})
    if not rows:
        return None

    df = pd.DataFrame(rows).sort_values("date").set_index("date")
    return df


# -------------------------------------------------
# HEALTH METRICS
# -------------------------------------------------
def get_user_health_profile():
    """Load conditions and allergies from CosmosDB API for the logged-in user. Returns (conditions_df, allergies_df) or (None, None) on error."""
    user_id = (st.session_state.user or {}).get("user_id")
    if not user_id:
        return None, None
    url = f"{COSMOSDB_API_URL}/users/{user_id}/conditions"
    js = api_get_auth(url)
    if js is None:
        return None, None

    conditions = js.get("conditions") or []
    allergies = js.get("allergies") or []

    conditions_df = pd.DataFrame(conditions) if conditions else pd.DataFrame()
    # symptoms_reported from API can be a list; show as text for the table
    if allergies:
        rows = []
        for a in allergies:
            sym = a.get("symptoms_reported")
            if isinstance(sym, list):
                sym = ", ".join(sym) if sym else ""
            rows.append({
                "plant_identification": a.get("plant_identification", ""),
                "symptoms_reported": sym,
                "severity": a.get("severity", ""),
                "notes": a.get("notes", ""),
                "recorded_at": a.get("recorded_at", ""),
            })
        plant_allergies_df = pd.DataFrame(rows)
    else:
        plant_allergies_df = pd.DataFrame()

    return conditions_df, plant_allergies_df


_WMO_WEATHER_CODES = {
    0: ("Clear sky", "☀️"),
    1: ("Mainly clear", "🌤️"),
    2: ("Partly cloudy", "⛅"),
    3: ("Overcast", "☁️"),
    45: ("Foggy", "🌫️"),
    48: ("Icy fog", "🌫️"),
    51: ("Light drizzle", "🌦️"),
    53: ("Drizzle", "🌦️"),
    55: ("Heavy drizzle", "🌧️"),
    61: ("Light rain", "🌦️"),
    63: ("Rain", "🌧️"),
    65: ("Heavy rain", "🌧️"),
    71: ("Light snow", "🌨️"),
    73: ("Snow", "❄️"),
    75: ("Heavy snow", "❄️"),
    80: ("Light showers", "🌦️"),
    81: ("Showers", "🌧️"),
    82: ("Heavy showers", "🌧️"),
    85: ("Snow showers", "🌨️"),
    86: ("Heavy snow showers", "🌨️"),
    95: ("Thunderstorm", "⛈️"),
    96: ("Thunderstorm + hail", "⛈️"),
    99: ("Severe thunderstorm", "⛈️"),
}


def get_current_weather(city):
    """Fetch current weather from Open-Meteo. Returns rich dict or None on error."""
    if city not in WEATHER_COORDS:
        if SHOW_ERROR_ON_API_FAIL:
            st.error(f"Weather not available for: {city}")
        return None
    lat, lon = WEATHER_COORDS[city]
    js = _api_get_public_cached(
        f"{OPEN_METEO_URL}?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation,weather_code"
        "&daily=temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max"
        "&timezone=auto&forecast_days=7"
    )
    if not js:
        if SHOW_ERROR_ON_API_FAIL:
            st.error("Weather API error: request failed")
        return None
    cur = (js or {}).get("current") or {}
    daily = (js or {}).get("daily") or {}
    try:
        code = int(cur.get("weather_code", 0))
        condition, icon = _WMO_WEATHER_CODES.get(code, ("Unknown", "🌡️"))
        temp_raw = cur["temperature_2m"]

        forecast_days = []
        dates = daily.get("time", [])
        maxs = daily.get("temperature_2m_max", [])
        mins = daily.get("temperature_2m_min", [])
        codes = daily.get("weather_code", [])
        rain_probs = daily.get("precipitation_probability_max", [])
        for i in range(min(len(dates), 7)):
            d_code = int(codes[i]) if i < len(codes) else 0
            d_cond, d_icon = _WMO_WEATHER_CODES.get(d_code, ("Unknown", "🌡️"))
            forecast_days.append({
                "date": dates[i],
                "high": maxs[i] if i < len(maxs) else None,
                "low": mins[i] if i < len(mins) else None,
                "condition": d_cond,
                "icon": d_icon,
                "rain_prob": rain_probs[i] if i < len(rain_probs) else None,
            })

        return {
            "temp_raw": temp_raw,
            "Temp": f"{temp_raw}°C",
            "Humidity": f"{cur['relative_humidity_2m']}%",
            "humidity_raw": cur["relative_humidity_2m"],
            "Wind": f"{cur['wind_speed_10m']} km/h",
            "wind_raw": cur["wind_speed_10m"],
            "Rain": f"{cur['precipitation']} mm",
            "rain_raw": cur["precipitation"],
            "condition": condition,
            "icon": icon,
            "code": code,
            "forecast": forecast_days,
        }
    except Exception:
        if SHOW_ERROR_ON_API_FAIL:
            st.error("Weather API error: malformed response")
        return None


def build_air_quality_summary(current_data):
    rows = []
    for parameter in PARAMETERS:
        value = current_data.get(parameter)
        # guideline = WHO_GUIDELINES[parameter]
        guideline = NEW_GUIDELINES[parameter]
        unit = UNITS[parameter]
        exceeds_who = value > guideline
        who_ratio = round(value / guideline, 2) if guideline else None

        rows.append({
            "parameter": parameter.lower().replace(".", ""),
            "value": value,
            "avg": value,
            "min": value,
            "max": value,
            "datetime_from": current_data["updated_at"],
            "who_guideline": guideline,
            "who_unit": unit,
            "exceeds_who": exceeds_who,
            "who_ratio": who_ratio,
            "available": True
        })

    return pd.DataFrame(rows)


def build_alerts(conditions_df, plant_allergies_df, aq_df):
    alerts = []

    exceeded = aq_df[aq_df["exceeds_who"] == True]["parameter"].str.upper().tolist()
    if exceeded:
        alerts.append(f"Pollutants exceeding WHO: {', '.join(exceeded)}")

    if not conditions_df.empty:
        alerts.append("User has health conditions - consider personalised advice")

    if not plant_allergies_df.empty:
        alerts.append("User has known plant allergies")

    if not alerts:
        alerts.append("No active alerts")

    return alerts


def render_user_health_section(current_data, city):
    conditions_df, plant_allergies_df = get_user_health_profile()
    if conditions_df is None:
        st.error("Could not load health profile. Check that the CosmosDB API is running on port 8000.")
        return
    aq_df = build_air_quality_summary(current_data)
    alerts = build_alerts(conditions_df, plant_allergies_df, aq_df)

    # Get user info from session
    user = st.session_state.get("user") or {}
    user_name = user.get("name", "User")
    user_email = user.get("email", "")
    user_id = user.get("user_id", "")

    # Build conditions list
    conditions_list = []
    if not conditions_df.empty:
        for _, row in conditions_df.iterrows():
            cond_name = row.get("type", row.get("name", "Unknown"))
            description = row.get("description", "")
            severity = row.get("severity", "")
            conditions_list.append({"name": cond_name, "description": description, "severity": severity})

    # Build allergies list
    allergies_list = []
    if not plant_allergies_df.empty:
        for _, row in plant_allergies_df.iterrows():
            plant = row.get("plant_identification", "Unknown")
            symptoms = row.get("symptoms_reported", "")
            allergies_list.append({"plant": plant, "symptoms": symptoms})

    # ROW 1: Profile Header (left) | Status & Alerts Header (right)
    col_left, col_right = st.columns([1.2, 1])
    
    with col_left:
        # Profile header with larger avatar
        avatar_letter = user_name[0].upper() if user_name else "U"
        st.markdown(f'''
<div style="display:flex;align-items:center;gap:16px;min-height:90px;">
<div style="width:70px;height:70px;border-radius:50%;background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);color:white;display:flex;align-items:center;justify-content:center;font-size:32px;font-weight:600;flex-shrink:0;">{avatar_letter}</div>
<div>
<div style="font-size:24px;font-weight:600;color:#1f2937;">{user_name}</div>
<div style="font-size:16px;color:#6b7280;">Health Profile</div>
</div>
</div>
''', unsafe_allow_html=True)

    with col_right:
        # Status header - aligned height
        st.markdown('''
<div style="min-height:90px;display:flex;flex-direction:column;justify-content:center;">
<div style="font-size:20px;font-weight:600;color:#1f2937;margin-bottom:8px;">Status & Alerts</div>
<div>
<span style="font-size:13px;color:#6b7280;margin-right:12px;">Current Status</span>
<span style="background:#fef3c7;color:#92400e;padding:4px 14px;border-radius:6px;font-size:13px;font-weight:500;">Active</span>
</div>
</div>
''', unsafe_allow_html=True)

    # Divider row
    st.markdown('<div style="border-bottom:1px solid #e5e7eb;margin:8px 0 16px 0;"></div>', unsafe_allow_html=True)

    # ROW 2: Personal Information (left) | Active Alerts (right)
    col_left2, col_right2 = st.columns([1.2, 1])
    
    with col_left2:
        st.markdown('<div style="font-size:15px;font-weight:600;color:#374151;margin-bottom:16px;">Personal Information</div>', unsafe_allow_html=True)
        
        # Info grid - 2x2
        info_row1_col1, info_row1_col2 = st.columns(2)
        with info_row1_col1:
            st.markdown('<div style="font-size:12px;color:#6b7280;margin-bottom:4px;">Email address</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:14px;font-weight:500;color:#1f2937;margin-bottom:16px;">{user_email or "Not provided"}</div>', unsafe_allow_html=True)
        with info_row1_col2:
            user_id_display = user_id[:12] + "..." if len(user_id) > 12 else user_id
            st.markdown('<div style="font-size:12px;color:#6b7280;margin-bottom:4px;">User ID</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:14px;font-weight:500;color:#1f2937;margin-bottom:16px;">{user_id_display}</div>', unsafe_allow_html=True)
        
        info_row2_col1, info_row2_col2 = st.columns(2)
        with info_row2_col1:
            st.markdown('<div style="font-size:12px;color:#6b7280;margin-bottom:4px;">Health Conditions</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:14px;font-weight:500;color:#1f2937;">{len(conditions_list)} recorded</div>', unsafe_allow_html=True)
        with info_row2_col2:
            st.markdown('<div style="font-size:12px;color:#6b7280;margin-bottom:4px;">Plant Allergies</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:14px;font-weight:500;color:#1f2937;">{len(allergies_list)} recorded</div>', unsafe_allow_html=True)

    with col_right2:
        st.markdown('<div style="font-size:15px;font-weight:600;color:#374151;margin-bottom:16px;">Active Alerts</div>', unsafe_allow_html=True)
        
        for alert in alerts:
            if "No active alerts" in alert:
                st.markdown(f'<div style="background:#ecfdf5;color:#065f46;padding:12px 16px;border-radius:8px;margin-bottom:8px;font-size:14px;">✓ {alert}</div>', unsafe_allow_html=True)
            elif "exceeding" in alert.lower():
                st.markdown(f'<div style="background:#fef3c7;color:#92400e;padding:12px 16px;border-radius:8px;margin-bottom:8px;font-size:14px;">⚠ {alert}</div>', unsafe_allow_html=True)
            else:
                st.markdown(f'<div style="background:#eff6ff;color:#1e40af;padding:12px 16px;border-radius:8px;margin-bottom:8px;font-size:14px;">ℹ {alert}</div>', unsafe_allow_html=True)

    # Divider row
    st.markdown('<div style="border-bottom:1px solid #e5e7eb;margin:20px 0 16px 0;"></div>', unsafe_allow_html=True)

    # ROW 3: Health Conditions (left) | Plant Allergies (right)
    col_left3, col_right3 = st.columns([1.2, 1])
    
    with col_left3:
        st.markdown('<div style="font-size:15px;font-weight:600;color:#374151;margin-bottom:16px;">Health Conditions</div>', unsafe_allow_html=True)
        
        if conditions_list:
            for c in conditions_list:
                sev = c["severity"] or "Mild"
                sev_lower = sev.lower()
                if sev_lower == "severe":
                    badge_style = "background:#fee2e2;color:#991b1b;"
                elif sev_lower == "moderate":
                    badge_style = "background:#fef3c7;color:#92400e;"
                else:
                    badge_style = "background:#ecfdf5;color:#065f46;"
                st.markdown(f'''
                    <div style="display:flex;gap:12px;align-items:center;padding:12px 0;border-bottom:1px solid #f3f4f6;">
                    <span style="font-size:14px;font-weight:500;color:#1f2937;">{c["name"]}</span>
                    <span style="{badge_style}padding:4px 12px;border-radius:12px;font-size:12px;font-weight:500;">{sev}</span>
                    </div>
                    <div style="font-size:13px;color:#6b7280;">{c["description"]}</div>
                    
                    ''', unsafe_allow_html=True)
                    
        else:
            st.markdown('<div style="background:#eff6ff;color:#1e40af;padding:16px;border-radius:8px;text-align:center;font-size:14px;">No health conditions recorded</div>', unsafe_allow_html=True)

    with col_right3:
        st.markdown('<div style="font-size:15px;font-weight:600;color:#374151;margin-bottom:16px;">Plant Allergies</div>', unsafe_allow_html=True)
        
        if allergies_list:
            for a in allergies_list:
                st.markdown(f'''
                    <div style="padding:12px 0;border-bottom:1px solid #f3f4f6;">
                    <div style="font-size:14px;font-weight:500;color:#1f2937;margin-bottom:4px;">🌱 {a["plant"]}</div>
                    <div style="font-size:13px;color:#6b7280;">{a["symptoms"]}</div>
                    </div>''', unsafe_allow_html=True)
        else:
            st.markdown('<div style="background:#eff6ff;color:#1e40af;padding:16px;border-radius:8px;text-align:center;font-size:14px;">No plant allergies recorded</div>', unsafe_allow_html=True)


# -------------------------------------------------
# STATUS
# -------------------------------------------------
def get_status(parameter, value):
    for limit, label in STATUS_THRESHOLDS[parameter]:
        if value <= limit:
            return label
    return "Unknown"


def get_badge_class(status):
    if status == "Good":
        return "badge-good"
    if status == "Moderate":
        return "badge-moderate"
    return "badge-high"


from PIL import Image as PILImage

_POLLUTANT_PATH_CACHE: dict[str, str] = {}
_PLACEHOLDER_IMG = PILImage.new("RGB", (500, 300), (245, 245, 245))


def _load_pollutant_image(name: str):
    """Return the file path for a pollutant image so the browser gets the full-res file."""
    if name in _POLLUTANT_PATH_CACHE:
        return _POLLUTANT_PATH_CACHE[name]
    rel_path = POLLUTANT_IMAGES.get(name, "")
    if not rel_path:
        return _PLACEHOLDER_IMG
    img_path = Path(__file__).resolve().parent / rel_path
    if not img_path.exists():
        return _PLACEHOLDER_IMG
    path_str = str(img_path)
    _POLLUTANT_PATH_CACHE[name] = path_str
    return path_str


_FOOTER_CLASS = {"Good": "footer-good", "Moderate": "footer-moderate", "High": "footer-high"}


def pollutant_card(name, value, unit, city=None):
    status = get_status(name, value)
    badge_class = get_badge_class(status)
    footer_class = _FOOTER_CLASS.get(status, "")
    description = POLLUTANT_INFO.get(name, SHORT_INFO.get(name, ""))

    card_key = f"pollutant_card_{name.replace('.', '').lower()}"
    expand_key = f"expand_{name.replace('.', '').lower()}"
    is_expanded = st.session_state.get(expand_key, False)

    with st.container(key=card_key):
        st.image(_load_pollutant_image(name), width='stretch')
        st.markdown(
            f"""
            <div class="pollutant-card-body">
                <div class="pollutant-title">{name}</div>
                <div class="pollutant-desc">{description}</div>
            </div>
            <div class="pollutant-footer {footer_class}">
                <div class="pollutant-footer-badge">
                    <span class="{badge_class}">{status}</span>
                </div>
                <div class="pollutant-footer-divider"></div>
                <div class="pollutant-footer-reading">
                    <div class="pollutant-footer-label">Reading</div>
                    <div class="pollutant-footer-value">{value} {unit}</div>
                </div>
                <div class="pollutant-footer-reading">
                    <div class="pollutant-footer-label">Guide line</div>
                    <div class="pollutant-footer-value">{NEW_GUIDELINES[name]} {unit}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        btn_label = "Hide Trend ▲" if is_expanded else "View Trend ▼"
        if st.button(btn_label, key=f"trend_btn_{name}", width='stretch'):
            st.session_state[expand_key] = not is_expanded
            st.rerun()

        if is_expanded and city:
            trend_df = get_trend_data(city, name)
            if trend_df is not None and not trend_df.empty:
                avg_val = trend_df["value"].mean()
                min_val = trend_df["value"].min()
                max_val = trend_df["value"].max()
                st.markdown(
                    f'<div class="trend-chart-title">7-Day Trend — {name}</div>',
                    unsafe_allow_html=True,
                )
                st.line_chart(trend_df["value"], width='stretch', height=160)
                st.markdown(
                    f"""
                    <div class="trend-stats-row">
                        <div class="trend-stat">
                            <span class="trend-stat-label">Avg</span>
                            <span class="trend-stat-value">{avg_val:.1f}</span>
                        </div>
                        <div class="trend-stat">
                            <span class="trend-stat-label">Min</span>
                            <span class="trend-stat-value">{min_val:.1f}</span>
                        </div>
                        <div class="trend-stat">
                            <span class="trend-stat-label">Max</span>
                            <span class="trend-stat-value">{max_val:.1f}</span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.caption("Trend data unavailable.")


# -------------------------------------------------
# RECOMMENDATION / TEXT
# -------------------------------------------------
def get_outdoor_recommendation(current_data):
    statuses = {p: get_status(p, current_data[p]) for p in PARAMETERS}

    if "High" in statuses.values():
        return (
            "Avoid prolonged outdoor stay",
            "One or more pollutants are currently high. It is better to reduce time outdoors, especially for respiratory-sensitive users."
        )
    elif "Moderate" in statuses.values():
        return (
            "Be cautious outdoors",
            "Air quality is acceptable, but sensitive users should limit longer outdoor exposure."
        )
    else:
        return (
            "Safe to stay outdoors",
            "Air pollution levels are currently low and outdoor stay is generally considered safe."
        )


def generate_ai_text(city, current_data, trend_cache=None):
    """Use the LLM to produce a concise overview of all pollutants with trend context.

    Args:
        city: e.g. "London"
        current_data: dict mapping pollutant name -> current value
        trend_cache: optional dict mapping pollutant name -> trend DataFrame
    Returns:
        A short, readable HTML string.
    """
    cache_key = f"ai_overview_{city}_{hash(frozenset((k, current_data[k]) for k in PARAMETERS))}"
    cached = st.session_state.get(cache_key)
    if cached:
        return cached

    lines = []
    for p in PARAMETERS:
        val = current_data.get(p)
        status = get_status(p, val)
        unit = UNITS[p]
        # guideline = WHO_GUIDELINES[p]
        guideline = NEW_GUIDELINES[p]
        trend_info = ""
        if trend_cache and trend_cache.get(p) is not None and not trend_cache[p].empty:
            df = trend_cache[p]
            avg_7d = df["value"].mean()
            min_7d = df["value"].min()
            max_7d = df["value"].max()
            if val > avg_7d * 1.1:
                direction = "rising compared to the 7-day average"
            elif val < avg_7d * 0.9:
                direction = "falling compared to the 7-day average"
            else:
                direction = "stable around the 7-day average"
            trend_info = f" 7-day avg={avg_7d:.1f}, min={min_7d:.1f}, max={max_7d:.1f}. Trend: {direction}."
        lines.append(
            f"- {p}: {val} {unit} (status: {status}, WHO guideline: {guideline} {unit}).{trend_info}"
        )

    data_block = "\n".join(lines)
    prompt = (
        f"You are AirAware, an air quality advisor. The user is viewing the overview for {city}.\n"
        f"Below are the current pollutant readings, their status, WHO guidelines, and 7-day trend summaries.\n\n"
        f"{data_block}\n\n"
        f"Write a brief, clear, plain-language summary (3-5 sentences max) covering:\n"
        f"1. The overall air quality picture right now.\n"
        f"2. Any pollutants of concern and why.\n"
        f"3. Notable trends (rising/falling/stable).\n"
        f"Do NOT use bullet points or headers. Write in flowing prose. Be concise."
    )

    try:
        from Chatbot.airaware_chat.config import get_openai_client, DEPLOYMENT
        client = get_openai_client()
        resp = client.chat.completions.create(
            model=DEPLOYMENT,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=300,
            temperature=0.4,
        )
        summary = resp.choices[0].message.content.strip()
    except Exception as e:
        summary = _generate_ai_text_fallback(city, current_data, trend_cache)

    st.session_state[cache_key] = summary
    return summary


def _generate_ai_text_fallback(city, current_data, trend_cache=None):
    """Deterministic fallback when the LLM is unavailable."""
    parts = []
    for p in PARAMETERS:
        val = current_data.get(p)
        status = get_status(p, val)
        unit = UNITS[p]
        trend_note = ""
        if trend_cache and trend_cache.get(p) is not None and not trend_cache[p].empty:
            avg_7d = trend_cache[p]["value"].mean()
            if val > avg_7d * 1.1:
                trend_note = " (trending up)"
            elif val < avg_7d * 0.9:
                trend_note = " (trending down)"
            else:
                trend_note = " (stable)"
        parts.append(f"{p} is {status.lower()} at {val} {unit}{trend_note}")
    return f"In {city}: {'; '.join(parts)}."


def answer_question(city, question, parameter, current_value, avg_value):
    """Legacy mock - kept for fallback if Chatbot fails."""
    return (
        f"For {city}, current {parameter} is {current_value} {UNITS[parameter]}, "
        f"while the 7-day average is {avg_value:.1f} {UNITS[parameter]}."
    )


# -------------------------------------------------
# Chatbot
# -------------------------------------------------
@st.cache_resource(show_spinner=False)
def _get_compiled_parent_graph_cached():
    """Load and cache compiled parent graph once per process."""
    from Chatbot.chat_graph import get_compiled_parent_graph

    return get_compiled_parent_graph()


def _render_timing_breakdown_html(timing_log: list[dict], total_elapsed: float = None) -> str:
    """
    Render timing breakdown as HTML (like chat_bot_test's _render_timing).
    Shows each step with elapsed time, highlights parallel tool calls.
    """
    if not timing_log:
        if total_elapsed is not None:
            return f'<div class="chat-timing">Answered in {total_elapsed:.1f}s</div>'
        return ''

    # Find total from timing_log or use provided total_elapsed
    total_entry = next((t for t in timing_log if t.get("step") == "Total" or "Total" in str(t.get("step", ""))), None)
    total_time = total_entry.get("elapsed_s") if total_entry else total_elapsed
    total_str = f" · total {total_time:.2f}s" if total_time else ""

    # Filter out total entries for the table
    steps = [t for t in timing_log if "Total" not in str(t.get("step", ""))]

    if not steps:
        if total_time:
            return f'<div class="chat-timing">Answered in {total_time:.1f}s</div>'
        return ''

    # Build table rows
    rows_html = ""
    for t in steps:
        step = html.escape(str(t.get("step", "")))
        label = html.escape(str(t.get("label", "")))
        elapsed = t.get("elapsed_s", 0)

        # Highlight parallel tool calls
        is_parallel = "parallel" in label.lower()
        time_class = ' class="chat-timing-parallel"' if is_parallel else ''

        rows_html += f"<tr><td>{step}</td><td>{label}</td><td{time_class}>{elapsed:.3f}s</td></tr>"

    # Add total row
    if total_time:
        rows_html += f'<tr><td colspan="2"><strong>Total</strong></td><td><strong>{total_time:.3f}s</strong></td></tr>'

    return f'''<details class="chat-timing-breakdown">
<summary>⏱ Timing breakdown{total_str}</summary>
<table class="chat-timing-table">
<thead><tr><th>Step</th><th>Label</th><th>Time</th></tr></thead>
<tbody>{rows_html}</tbody>
</table>
</details>'''


def invoke_chatbot(
    question: str,
    plant_image,
    chat_history: list,
    is_resume: bool = False,
    status_callback=None,
    stream_callback=None,
) -> tuple[str | None, dict | None]:
    """
    Invoke the AirAware Chatbot (LangGraph). Returns (response_text, result_state).
    On error returns (None, None). When awaiting_interrupt, result_state is stored for resume.
    If status_callback(status_label: str) is provided, it is called as the graph runs (e.g. to show "Thinking...", "Identifying plant...").
    If stream_callback(text_chunk: str) is provided, the final LLM response is streamed token-by-token to this callback.
    """
    try:
        # Do not block UI on warmup; tiny wait only if warmup is just about to finish.
        if not _llm_warmup_done.is_set():
            _llm_warmup_done.wait(timeout=0.05)

        from Chatbot.core import _set_auth_session, DISPLAY_USER_ID, _is_direct_answer_to_interrupt, _get_vision_llm
        from Chatbot.chat_graph import run_graph_with_status

        os.environ["AIRAWARE_API_URL"] = COSMOSDB_API_URL.rstrip("/")
        # Restore refresh_token from cache if session state lost it
        _restore_refresh_token_from_cache()
        # Proactively refresh token occasionally (not every prompt) to reduce latency.
        refresh_token = st.session_state.get("refresh_token")
        if refresh_token:
            now_ts = time.time()
            last_refresh_ts = float(st.session_state.get("auth_last_refresh_ts") or 0.0)
            refresh_interval_sec = 300.0
            if (not st.session_state.get("access_token")) or (now_ts - last_refresh_ts >= refresh_interval_sec):
                if _auth_refresh():
                    st.session_state.auth_last_refresh_ts = now_ts
        _set_auth_session(
            st.session_state.access_token,
            st.session_state.refresh_token,
            st.session_state.get("user") or {},
        )

        user_obj = st.session_state.get("user") or {}
        user_id = user_obj.get("user_id") or DISPLAY_USER_ID
        recent_messages = [
            {"role": "human" if item[0] == "user" else "assistant", "content": item[1] if len(item) > 1 else ""}
            for item in chat_history
        ]
        # Prepend the active response mode so the live and forecast agents pick it up
        _chat_mode = st.session_state.get("chat_mode", "basic")
        recent_messages = [{"role": "human", "content": f"mode: {_chat_mode}"}] + recent_messages

        image_bytes = None
        image_mime = "image/jpeg"
        if plant_image is not None:
            plant_image.seek(0)
            image_bytes = plant_image.read()
            image_mime = getattr(plant_image, "type", None) or "image/jpeg"

        if is_resume and st.session_state.chatbot_last_state:
            last = st.session_state.chatbot_last_state
            interrupt_q = ((last.get("plant_result") or {}).get("text") or "").strip()
            # If user asked a fresh question instead of answering the pending interrupt, do NOT resume old flow.
            if interrupt_q and not _is_direct_answer_to_interrupt(question, interrupt_q, _get_vision_llm()):
                st.session_state.chatbot_last_state = None
                is_resume = False
        if is_resume and st.session_state.chatbot_last_state:
            last = st.session_state.chatbot_last_state
            initial_state = {
                **last,
                "latest_user_message": question,
                "resume_raw_text": question,
                "awaiting_interrupt": False,
                "recent_messages": recent_messages,
                "guardrail_warning": "",
                "chat_mode": _chat_mode,
            }
        else:
            user_text = question.strip() or ("What is this plant?" if plant_image else "Hello, what can you help me with?")
            initial_state = {
                "user_id": user_id,
                "latest_user_message": user_text,
                "image_present": plant_image is not None,
                "image_refs": [],
                "image_path": None,
                "image_bytes": image_bytes,
                "image_mime": image_mime,
                "recent_messages": recent_messages,
                "chat_mode": _chat_mode,
            }
        if stream_callback is not None:
            initial_state["streaming_callback"] = stream_callback

        graph = _get_compiled_parent_graph_cached()
        result = run_graph_with_status(graph, initial_state, status_callback=status_callback)
        _llm_warmup_done.set()  # ensure future first-call waits return immediately

        if result.get("blocked"):
            return (result.get("blocked_message", "I can't answer that."), result)

        final = result.get("final_result") or {}
        text = final.get("text", "No response.")
        return (text, result)
    except Exception as e:
        st.exception(e)
        return (None, None)


# -------------------------------------------------
# Chat helpers
# -------------------------------------------------
def _chat_fragment_rerun():
    """Rerun only the chat fragment to avoid full page refresh."""
    try:
        st.rerun(scope="fragment")
    except Exception:
        st.rerun()


def _assistant_meta_from_text(text: str) -> dict:
    """Infer UI meta flags for assistant messages loaded from persisted session history."""
    low = (text or "").lower()
    memory_updated = any(
        p in low
        for p in (
            "memory updated",
            "i've noted your allergy",
            "i have noted your allergy",
            "i've recorded your allergy",
            "i have recorded your allergy",
            "i'll remember your allergy",
            "i will remember your allergy",
            "got it, i've recorded your allergy",
            "got it, i have recorded your allergy",
        )
    )
    return {"memory_updated": memory_updated}


def _generate_session_title_llm(first_user_message: str) -> str:
    """Generate a short chat topic title without blocking main chatbot response path."""
    msg = (first_user_message or "").strip()
    if not msg:
        return "New chat"
    try:
        from Chatbot.core import _get_vision_llm
        from langchain_core.messages import HumanMessage, SystemMessage

        llm = _get_vision_llm()
        if not llm:
            return "New chat"
        prompt = (
            "Generate a concise chat title (2-5 words) summarizing the user's topic. "
            "No quotes, no punctuation at the end, title case.\n\n"
            f"User message: {msg}"
        )
        raw = llm.invoke([SystemMessage(content="Return only the title text."), HumanMessage(content=prompt)]).content or ""
        title = " ".join(str(raw).strip().replace("\n", " ").split())
        if not title:
            return "New chat"
        return title[:64]
    except Exception:
        return "New chat"
