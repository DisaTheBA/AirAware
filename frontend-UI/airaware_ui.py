import base64
import html
import io
import sys
import time

import altair as alt
import pandas as pd
import streamlit as st

from pathlib import Path

# Add project root and Chatbot dir for Chatbot imports (chat_graph uses "from core import")
_root = Path(__file__).resolve().parent.parent
_chatbot_dir = _root / "Chatbot"
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))
if str(_chatbot_dir) not in sys.path:
    sys.path.insert(0, str(_chatbot_dir))

st.set_page_config(page_title="AirAware", page_icon="🌿", layout="wide")

from data import (
    CITIES,
    PARAMETERS,
    POLLUTANT_INFO,
    UNITS,
    SHORT_INFO,
    PARAM_TO_API,
    CITY_TO_API,
    WEATHER_COORDS,
    WHO_GUIDELINES,
    PROJECT_ROOT,
    CHATBOT_DIR,
    AUTH_CACHE_PATH,
)
from styles import CUSTOM_CSS
from functions import (
    _enable_instant_sidebar_search,
    _start_background_warmup,
    _llm_warmup_done,
    _TITLE_EXECUTOR,
    _load_auth_cache,
    _save_auth_cache,
    _restore_refresh_token_from_cache,
    _bootstrap_auth_from_cache,
    api_get,
    _api_get_public_cached,
    _auth_refresh,
    api_get_auth,
    api_delete_auth,
    api_post_auth,
    api_post_file_auth,
    api_post,
    fetch_sessions,
    fetch_session,
    create_session,
    append_session_message,
    update_session_title,
    delete_session,
    toggle_session_menu,
    close_session_menu,
    render_session_options_dialog,
    open_upload_dialog,
    close_upload_dialog,
    render_upload_dialog,
    render_login_page,
    get_current_data,
    get_trend_data,
    get_user_health_profile,
    get_current_weather,
    build_air_quality_summary,
    build_alerts,
    render_user_health_section,
    get_status,
    get_badge_class,
    pollutant_card,
    get_outdoor_recommendation,
    generate_ai_text,
    answer_question,
    _get_compiled_parent_graph_cached,
    _render_timing_breakdown_html,
    invoke_chatbot,
    _chat_fragment_rerun,
    _assistant_meta_from_text,
    _generate_session_title_llm,
)

# -------------------------------------------------
# CUSTOM CSS
# -------------------------------------------------
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
# -------------------------------------------------
# SESSION STATE
# -------------------------------------------------
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "plant_image" not in st.session_state:
    st.session_state.plant_image = None
if "user" not in st.session_state:
    st.session_state.user = None
if "access_token" not in st.session_state:
    st.session_state.access_token = None
if "refresh_token" not in st.session_state:
    st.session_state.refresh_token = None
if "chatbot_last_state" not in st.session_state:
    st.session_state.chatbot_last_state = None
if "current_session_id" not in st.session_state:
    st.session_state.current_session_id = None
if "current_session_title" not in st.session_state:
    st.session_state.current_session_title = None
if "chat_tab_default" not in st.session_state:
    st.session_state.chat_tab_default = None
if "pending_chat_invoke" not in st.session_state:
    st.session_state.pending_chat_invoke = None
if "chat_mode" not in st.session_state:
    st.session_state.chat_mode = "basic"
if "session_cache" not in st.session_state:
    st.session_state.session_cache = {}
if "pending_title_future" not in st.session_state:
    st.session_state.pending_title_future = None
if "session_title_memory" not in st.session_state:
    st.session_state.session_title_memory = {}
if "auth_bootstrap_done" not in st.session_state:
    st.session_state.auth_bootstrap_done = False
if "new_session_flash_id" not in st.session_state:
    st.session_state.new_session_flash_id = None
if "new_session_flash_until" not in st.session_state:
    st.session_state.new_session_flash_until = 0.0
if "open_session_menu_id" not in st.session_state:
    st.session_state.open_session_menu_id = None
if "upload_dialog_open" not in st.session_state:
    st.session_state.upload_dialog_open = False
if "upload_dialog_nonce" not in st.session_state:
    st.session_state.upload_dialog_nonce = 0
if "sessions_list_cache" not in st.session_state:
    st.session_state.sessions_list_cache = []
if "sessions_list_cache_user" not in st.session_state:
    st.session_state.sessions_list_cache_user = None
if "auth_last_refresh_ts" not in st.session_state:
    st.session_state.auth_last_refresh_ts = 0.0
# Start warmup asynchronously so app load is immediate.
_start_background_warmup()

# -------------------------------------------------
# AUTH GATE: show login page if not logged in
# -------------------------------------------------
_bootstrap_auth_from_cache()
if not st.session_state.user:
    render_login_page()
    st.stop()

# -------------------------------------------------
# SIDEBAR
# -------------------------------------------------
with st.sidebar:
    st.markdown("### User Profile")
    col1, col2 = st.columns([1, 2])
    with col1:
        st.image("https://cdn-icons-png.flaticon.com/512/149/149071.png", width=58)
    with col2:
        u = st.session_state.user
        st.markdown(f"**{u.get('name') or u.get('email') or 'User'}**")
        st.caption(u.get("email", ""))

    if st.button("Log out"):
        st.session_state.user = None
        st.session_state.access_token = None
        st.session_state.refresh_token = None
        st.session_state.auth_last_refresh_ts = 0.0
        try:
            if AUTH_CACHE_PATH.exists():
                AUTH_CACHE_PATH.unlink()
        except Exception:
            pass
        st.session_state.chat_history = []
        st.session_state.plant_image = None
        st.session_state.chatbot_last_state = None
        st.session_state.current_session_id = None
        st.session_state.current_session_title = None
        st.session_state.pending_title_future = None
        st.session_state.sessions_list_cache = []
        st.session_state.sessions_list_cache_user = None
        st.rerun()

    st.markdown('<div class="sidebar-app-title">AirAware</div>', unsafe_allow_html=True)
    st.markdown('<div class="sidebar-subtitle">Personal Air Quality Advisor</div>', unsafe_allow_html=True)

    city = st.selectbox("Select location", CITIES, index=1)

# -------------------------------------------------
# LOAD DATA
# -------------------------------------------------
current = get_current_data(city)

all_trends = {p: get_trend_data(city, p) for p in PARAMETERS}

recommendation_title, recommendation_text = get_outdoor_recommendation(current)

# -------------------------------------------------
# HEADER
# -------------------------------------------------
st.title("AirAware")
st.caption("Simple air-quality dashboard for daily decisions and health guidance")

header_col1, header_col2 = st.columns(2)
header_col1.metric("Location", city)
header_col2.metric("Last updated", current["updated_at"])

# -------------------------------------------------
# TABS
# -------------------------------------------------
_tab_labels = ["Overview", "Comparison", "Ask AirAware", "Health Metrics", "Game"	]
_default_tab = st.session_state.get("chat_tab_default")
try:
    tab1, tab2, tab3, tab4, tab5 = st.tabs(_tab_labels, default=_default_tab if _default_tab in _tab_labels else None)
except TypeError:
    tab1, tab2, tab3, tab4, tab5 = st.tabs(_tab_labels)
if _default_tab:
    st.session_state.chat_tab_default = None

# -------------------------------------------------
# OVERVIEW
# -------------------------------------------------
with tab1:
    top_left, top_right = st.columns([2.2, 1.1])

    left_col, right_col = st.columns([2.2, 1.1])

    with left_col:
        st.markdown('<div class="section-title">Current Air Quality</div>', unsafe_allow_html=True)

        r1c1, r1c2, r1c3 = st.columns(3)
        with r1c1:
            pollutant_card("PM2.5", current["PM2.5"], UNITS["PM2.5"], city)
        with r1c2:
            pollutant_card("PM10", current["PM10"], UNITS["PM10"], city)
        with r1c3:
            pollutant_card("NO2", current["NO2"], UNITS["NO2"], city)

        r2c1, r2c2, r2c3 = st.columns(3)
        with r2c1:
            pollutant_card("O3", current["O3"], UNITS["O3"], city)
        with r2c2:
            pollutant_card("CO", current["CO"], UNITS["CO"], city)
        with r2c3:
            pollutant_card("SO2", current["SO2"], UNITS["SO2"], city)


    with right_col:
        st.markdown('<div class="section-title">AI interpretation</div>', unsafe_allow_html=True)
        with st.spinner("Generating AI summary..."):
            ai_summary = generate_ai_text(city, current, all_trends)
        st.markdown(
            f'<div class="plain-text-box">{ai_summary}</div>',
            unsafe_allow_html=True
        )
        st.markdown('<div class="line"></div>', unsafe_allow_html=True)
        st.markdown(
            f"""
            <div class="recommend-box">
                <div class="recommend-title">{recommendation_title}</div>
                <div class="recommend-text">{recommendation_text}</div>
            </div>
            """,
            unsafe_allow_html=True
        )
        weather = get_current_weather(city)
        if weather is None:
            st.caption("Weather unavailable for this location or API error.")
        else:
            from datetime import datetime as _dt
            forecast_rows = ""
            for day in weather.get("forecast", [])[1:]:
                try:
                    day_name = _dt.strptime(day["date"], "%Y-%m-%d").strftime("%a")
                except Exception:
                    day_name = day["date"]
                high = f"+{day['high']:.0f}°" if day["high"] is not None else "--"
                low = f"+{day['low']:.0f}°" if day["low"] is not None else "--"
                forecast_rows += f"""
                <div class="wf-row">
                    <span class="wf-day">{day_name}</span>
                    <span class="wf-icon">{day["icon"]}</span>
                    <span class="wf-cond">{day["condition"]}</span>
                    <span class="wf-temps">{high} <span class="wf-low">{low}</span></span>
                </div>"""

            st.markdown(
                f"""
                <div class="weather-card">
                    <div class="wc-header">
                        <span class="wc-location">📍 {city}</span>
                    </div>
                    <div class="wc-hero">
                        <span class="wc-icon">{weather["icon"]}</span>
                        <div class="wc-temp-block">
                            <span class="wc-temp">{weather["temp_raw"]:.0f}<sup>°</sup></span>
                            <span class="wc-condition">{weather["condition"]}</span>
                        </div>
                    </div>
                    <div class="wc-stats">
                        <div class="wc-stat">
                            <span class="wc-stat-icon">💨</span>
                            <span class="wc-stat-val">{weather["wind_raw"]} km/h</span>
                            <span class="wc-stat-lbl">Wind</span>
                        </div>
                        <div class="wc-stat">
                            <span class="wc-stat-icon">💧</span>
                            <span class="wc-stat-val">{weather["humidity_raw"]}%</span>
                            <span class="wc-stat-lbl">Humidity</span>
                        </div>
                        <div class="wc-stat">
                            <span class="wc-stat-icon">🌧️</span>
                            <span class="wc-stat-val">{weather["rain_raw"]} mm</span>
                            <span class="wc-stat-lbl">Rain</span>
                        </div>
                    </div>
                    <details class="wc-forecast">
                        <summary class="wf-title">7-Day Forecast ▾</summary>
                        {forecast_rows}
                    </details>
                </div>
                """,
                unsafe_allow_html=True,
            )
        
# -------------------------------------------------
# COMPARISON
# -------------------------------------------------
with tab2:
  
    
    # Header
    st.markdown('''
        <div class="compare-header">
            <h2 class="compare-title">City Comparison</h2>
            <p class="compare-subtitle">Compare air quality metrics between two cities in real-time</p>
        </div>
    ''', unsafe_allow_html=True)
    
    # Selection row
    sel_col1, sel_col2, sel_col3 = st.columns(3)
    
    with sel_col1:
        st.markdown('<div class="compare-selector-label">First City</div>', unsafe_allow_html=True)
        with st.container(key="compare_city_1"):
            city_1 = st.selectbox("First city", CITIES, index=0, key="city_1_select", label_visibility="collapsed")
    
    with sel_col2:
        st.markdown('<div class="compare-selector-label">Second City</div>', unsafe_allow_html=True)
        with st.container(key="compare_city_2"):
            city_2 = st.selectbox("Second city", CITIES, index=1, key="city_2_select", label_visibility="collapsed")
    
    with sel_col3:
        st.markdown('<div class="compare-selector-label">Pollutant</div>', unsafe_allow_html=True)
        with st.container(key="compare_pollutant"):
            compare_parameter = st.selectbox("Pollutant", PARAMETERS, key="compare_param_select", label_visibility="collapsed")

    if city_1 == city_2:
        st.markdown('''
            <div class="compare-warning-card">
                <span class="compare-warning-icon">⚠️</span>
                <span class="compare-warning-text">Please select two different cities to compare</span>
            </div>
        ''', unsafe_allow_html=True)
    else:
        df1 = get_trend_data(city_1, compare_parameter)
        df2 = get_trend_data(city_2, compare_parameter)
        if df1 is None or df2 is None:
            st.error("Could not load trend data for one or both cities. Check the Air Quality API (port 8001).")
        else:
            comparison_df = pd.DataFrame({
                city_1: df1["value"].values,
                city_2: df2["value"].values
            }, index=df1.index)

            avg1 = comparison_df[city_1].mean()
            avg2 = comparison_df[city_2].mean()
            
            # Determine which city is better
            better_city = city_1 if avg1 < avg2 else city_2
            worse_city = city_2 if avg1 < avg2 else city_1
            diff_pct = abs(avg1 - avg2) / max(avg1, avg2) * 100 if max(avg1, avg2) > 0 else 0
            
            # Prepare data for Altair chart
            chart_data = comparison_df.reset_index()
            chart_data.columns = ["Date", city_1, city_2]
            chart_data_melted = chart_data.melt(id_vars=["Date"], var_name="City", value_name="Value")
            
            # Calculate current values for display
            current_val_1 = comparison_df[city_1].iloc[-1] if len(comparison_df) > 0 else 0
            current_val_2 = comparison_df[city_2].iloc[-1] if len(comparison_df) > 0 else 0
            change_1 = ((comparison_df[city_1].iloc[-1] - comparison_df[city_1].iloc[0]) / comparison_df[city_1].iloc[0] * 100) if len(comparison_df) > 1 and comparison_df[city_1].iloc[0] != 0 else 0
            change_2 = ((comparison_df[city_2].iloc[-1] - comparison_df[city_2].iloc[0]) / comparison_df[city_2].iloc[0] * 100) if len(comparison_df) > 1 and comparison_df[city_2].iloc[0] != 0 else 0
            
            # Chart Card with modern styling
            st.markdown(f'''
                <div class="compare-chart-card-modern">
                    <div class="compare-chart-header-modern">
                        <div class="compare-chart-info">
                            <div class="compare-chart-label">{compare_parameter} Comparison</div>
                            <div class="compare-chart-values">
                                <span class="compare-value-primary">{current_val_1:.1f}</span>
                                <span class="compare-value-unit">{UNITS[compare_parameter]}</span>
                                <span class="compare-value-vs">vs</span>
                                <span class="compare-value-secondary">{current_val_2:.1f}</span>
                                <span class="compare-value-unit">{UNITS[compare_parameter]}</span>
                            </div>
                            <div class="compare-chart-change">
                                <span class="change-badge {'positive' if change_1 < 0 else 'negative'}">{'+' if change_1 > 0 else ''}{change_1:.1f}% {city_1}</span>
                                <span class="compare-period">· last 7 days</span>
                            </div>
                        </div>
                        <div class="compare-chart-legend-modern">
                            <div class="compare-legend-item-modern">
                                <span class="legend-color city1"></span>
                                <span>{city_1}</span>
                            </div>
                            <div class="compare-legend-item-modern">
                                <span class="legend-color city2"></span>
                                <span>{city_2}</span>
                            </div>
                        </div>
                    </div>
                </div>
            ''', unsafe_allow_html=True)
            
            # Create the Altair line chart (no area fill)
            chart = alt.Chart(chart_data_melted).mark_line(
                strokeWidth=2.5,
                point=False
            ).encode(
                x=alt.X('Date:T', axis=alt.Axis(
                    format='%b %d',
                    labelColor='#6b7280',
                    titleColor='#6b7280',
                    gridColor='#f3f4f6',
                    domainColor='#e5e7eb',
                    tickColor='#e5e7eb',
                    labelFont='Inter, system-ui, sans-serif',
                    labelFontSize=11,
                    title=None
                )),
                y=alt.Y('Value:Q', axis=alt.Axis(
                    labelColor='#6b7280',
                    titleColor='#6b7280',
                    gridColor='#f3f4f6',
                    domainColor='#e5e7eb',
                    tickColor='#e5e7eb',
                    labelFont='Inter, system-ui, sans-serif',
                    labelFontSize=11,
                    title=None
                )),
                color=alt.Color('City:N', scale=alt.Scale(
                    domain=[city_1, city_2],
                    range=['#14b8a6', '#f97316']
                ), legend=None)
            ).properties(
                height=320,
                padding={'left': 0, 'right': 0, 'top': 20, 'bottom': 0}
            ).configure_view(
                strokeWidth=0
            ).configure_axis(
                grid=True,
                gridOpacity=0.5
            )
            
            with st.container(key="compare_chart"):
                st.altair_chart(chart, width='stretch')
            
            st.markdown('</div>', unsafe_allow_html=True)
            
            # Stats Cards
            st.markdown('<div class="compare-stats-grid">', unsafe_allow_html=True)
            
            stat_col1, stat_col2 = st.columns(2)
            
            with stat_col1:
                trend1 = "better" if avg1 <= avg2 else "worse"
                trend1_text = f"{'↓' if trend1 == 'better' else '↑'} {'Lower' if trend1 == 'better' else 'Higher'} than {city_2}"
                st.markdown(f'''
                    <div class="compare-stat-card city1">
                        <div class="compare-stat-city">
                            <span class="city-icon">📍</span>
                            {city_1}
                        </div>
                        <div class="compare-stat-value">{avg1:.1f}<span class="compare-stat-unit">{UNITS[compare_parameter]}</span></div>
                        <div class="compare-stat-label">7-day average {compare_parameter}</div>
                        <div class="compare-stat-trend {trend1}">{trend1_text}</div>
                    </div>
                ''', unsafe_allow_html=True)
            
            with stat_col2:
                trend2 = "better" if avg2 <= avg1 else "worse"
                trend2_text = f"{'↓' if trend2 == 'better' else '↑'} {'Lower' if trend2 == 'better' else 'Higher'} than {city_1}"
                st.markdown(f'''
                    <div class="compare-stat-card city2">
                        <div class="compare-stat-city">
                            <span class="city-icon">📍</span>
                            {city_2}
                        </div>
                        <div class="compare-stat-value">{avg2:.1f}<span class="compare-stat-unit">{UNITS[compare_parameter]}</span></div>
                        <div class="compare-stat-label">7-day average {compare_parameter}</div>
                        <div class="compare-stat-trend {trend2}">{trend2_text}</div>
                    </div>
                ''', unsafe_allow_html=True)
            
            st.markdown('</div>', unsafe_allow_html=True)
            
            # Insight Card
            insight_text = f"{better_city} has {diff_pct:.0f}% lower {compare_parameter} levels compared to {worse_city} on average over the past 7 days."
            if diff_pct < 10:
                insight_text = f"Both cities have similar {compare_parameter} levels, with less than 10% difference between them."
            
            st.markdown(f'''
                <div class="compare-insight-card">
                    <div class="compare-insight-icon">💡</div>
                    <div class="compare-insight-content">
                        <div class="compare-insight-title">AI Insight</div>
                        <div class="compare-insight-text">{insight_text}</div>
                    </div>
                </div>
            ''', unsafe_allow_html=True)
    
    st.markdown('</div>', unsafe_allow_html=True)

# -------------------------------------------------
# CHATBOT
# -------------------------------------------------
@st.fragment
def _render_chat_column():
    """Chat column as fragment - only this area refreshes on send, not the whole app."""
    user_obj = st.session_state.get("user") or {}
    user_id = user_obj.get("user_id", "")
    user_name = user_obj.get("name") or user_obj.get("email") or "You"
    fut = st.session_state.pending_title_future
    if (
        fut is not None
        and st.session_state.current_session_id
        and (st.session_state.current_session_title in (None, "", "New chat"))
        and fut.done()
    ):
        try:
            generated_title = fut.result(timeout=0) or "New chat"
        except Exception:
            generated_title = "New chat"
        if generated_title and generated_title != "New chat":
            st.session_state.current_session_title = generated_title
            st.session_state.session_title_memory[st.session_state.current_session_id] = generated_title
            if user_id:
                update_session_title(user_id, st.session_state.current_session_id, generated_title)
            sid = st.session_state.current_session_id
            if sid in st.session_state.session_cache:
                st.session_state.session_cache[sid]["title"] = generated_title
            if st.session_state.sessions_list_cache:
                for sess_row in st.session_state.sessions_list_cache:
                    if sess_row.get("session_id") == sid:
                        sess_row["title"] = generated_title
                        break
        st.session_state.pending_title_future = None
        st.rerun()

    if st.session_state.current_session_id:
        session_title = st.session_state.current_session_title or "Untitled"
    else:
        session_title = "New chat"
    st.markdown(
        f'<div class="chat-session-title">Chat: <strong>{html.escape(session_title)}</strong></div>',
        unsafe_allow_html=True,
    )

    _CHAT_WINDOW_HEIGHT = 760
    chat_window = st.container(height=_CHAT_WINDOW_HEIGHT)
    with chat_window:
        if not st.session_state.chat_history:
            # Get user's first name for personalized greeting
            user_first_name = ""
            if st.session_state.user:
                full_name = st.session_state.user.get("name") or st.session_state.user.get("email") or ""
                user_first_name = full_name.split()[0] if full_name else ""
            greeting_name = html.escape(user_first_name) if user_first_name else "there"
            
            st.markdown(f'''
                <div class="chat-welcome-container">
                    <div class="chat-welcome-logo">
                        <svg width="60" height="60" viewBox="0 0 60 60" fill="none" xmlns="http://www.w3.org/2000/svg">
                            <rect x="8" y="8" width="18" height="18" rx="3" fill="#10a37f"/>
                            <rect x="34" y="8" width="18" height="18" rx="3" fill="#10a37f"/>
                            <rect x="8" y="34" width="18" height="18" rx="3" fill="#10a37f"/>
                            <rect x="34" y="34" width="18" height="10" rx="3" fill="#10a37f"/>
                            <rect x="34" y="48" width="18" height="4" rx="2" fill="#10a37f"/>
                        </svg>
                    </div>
                    <h1 class="chat-welcome-title">Hey {greeting_name}, let's talk.</h1>
                    <div class="chat-suggestion-cards">
                        <div class="chat-suggestion-card" onclick="document.querySelector('input[type=text]').value='How is the air quality today?'; document.querySelector('input[type=text]').dispatchEvent(new Event('input', {{bubbles: true}}));">
                            <div class="chat-suggestion-icon">🌬️</div>
                            <div class="chat-suggestion-content">
                                <h3 class="chat-suggestion-title">Air Quality</h3>
                                <p class="chat-suggestion-desc">Check real-time air quality and pollutant levels.</p>
                            </div>
                        </div>
                        <div class="chat-suggestion-card" onclick="document.querySelector('input[type=text]').value='What plants am I allergic to?'; document.querySelector('input[type=text]').dispatchEvent(new Event('input', {{bubbles: true}}));">
                            <div class="chat-suggestion-icon">🌿</div>
                            <div class="chat-suggestion-content">
                                <h3 class="chat-suggestion-title">Plants & Allergies</h3>
                                <p class="chat-suggestion-desc">Identify plants and check your allergy history.</p>
                            </div>
                        </div>
                        <div class="chat-suggestion-card" onclick="document.querySelector('input[type=text]').value='What is the weather forecast?'; document.querySelector('input[type=text]').dispatchEvent(new Event('input', {{bubbles: true}}));">
                            <div class="chat-suggestion-icon">☀️</div>
                            <div class="chat-suggestion-content">
                                <h3 class="chat-suggestion-title">Weather Forecast</h3>
                                <p class="chat-suggestion-desc">Get weather predictions and pollen forecasts.</p>
                            </div>
                        </div>
                    </div>
                </div>
            ''', unsafe_allow_html=True)
        else:
            stream_placeholder = None

            def _thinking_html(status: str = "Thinking..."):
                safe = html.escape(status)
                safe_attr = html.escape(status, quote=True)
                return (
                    '<div class="chat-thinking-wrap">'
                    '<div class="chat-thinking-bubble" aria-label="AirAware is thinking">'
                    '<div class="chat-thinking-orbit">'
                    '<div class="orbit orbit-outer"></div>'
                    '<div class="orbit orbit-middle"></div>'
                    '<div class="orbit orbit-inner"></div>'
                    '<div class="chat-thinking-face">'
                    '<span class="face-eyes"></span>'
                    '<span class="face-mouth"></span>'
                    '</div>'
                    '</div>'
                    '<span class="chat-thinking-status" data-text="' + safe_attr + '">' + safe + '</span>'
                    '</div>'
                    '</div>'
                )

            for item in st.session_state.chat_history:
                role = item[0]
                message = item[1] if len(item) > 1 else ""
                img_ref = item[2] if len(item) > 2 else None
                img_mime = item[3] if len(item) > 3 else "image/jpeg"
                if role == "user":
                    safe_msg = html.escape(message).replace("\n", "<br>")
                    img_html = ""
                    if img_ref:
                        if isinstance(img_ref, str) and img_ref.startswith(("http://", "https://")):
                            img_html = f'<img src="{html.escape(img_ref, quote=True)}" alt="plant" />'
                        else:
                            mime = img_mime or "image/jpeg"
                            img_html = f'<img src="data:{mime};base64,{img_ref}" alt="plant" />'
                    st.markdown(
                        f'<div class="chat-bubble-wrap"><div class="chat-bubble-user"><div class="chat-label">You</div>{img_html}{safe_msg or ""}</div></div>',
                        unsafe_allow_html=True
                    )
                elif role == "assistant" and message == "__thinking__":
                    if st.session_state.pending_chat_invoke:
                        stream_placeholder = st.empty()
                        stream_placeholder.markdown(_thinking_html("Thinking..."), unsafe_allow_html=True)
                    else:
                        st.markdown(_thinking_html("Thinking..."), unsafe_allow_html=True)
                else:
                    safe_msg = html.escape(message).replace("\n", "<br>")
                    elapsed = item[4] if len(item) > 4 and item[4] is not None else None
                    meta = item[5] if len(item) > 5 and isinstance(item[5], dict) else {}
                    memory_badge = (
                        '<div class="memory-indicator-row"><div class="memory-indicator"><span class="plant">&#127807;</span><span>Memory updated</span></div></div>'
                        if meta.get("memory_updated")
                        else ""
                    )
                    timing_log = meta.get("timing_log", [])
                    if timing_log:
                        timing_html = _render_timing_breakdown_html(timing_log, elapsed)
                    else:
                        timing_html = f'<div class="chat-timing">Answered in {elapsed:.1f}s</div>' if isinstance(elapsed, (int, float)) else ''
                    st.markdown(
                        f'<div class="chat-bubble-wrap">{memory_badge}<div class="chat-bubble-bot"><div class="chat-label">AirAware</div>{safe_msg}{timing_html}</div></div>',
                        unsafe_allow_html=True
                    )
            st.markdown('<div style="clear: both;"></div>', unsafe_allow_html=True)

            if stream_placeholder is not None and st.session_state.pending_chat_invoke:
                user_msg, img_b64, img_mime = st.session_state.pending_chat_invoke
                plant_img_for_invoke = io.BytesIO(base64.b64decode(img_b64)) if img_b64 else None
                is_resume = bool(st.session_state.chatbot_last_state)
                status_callback = lambda s: stream_placeholder.markdown(_thinking_html(s), unsafe_allow_html=True)
                streamed_text = [""]

                def _on_stream_chunk(chunk: str):
                    if chunk:
                        streamed_text[0] += chunk
                        safe = html.escape(streamed_text[0]).replace("\n", "<br>")
                        stream_placeholder.markdown(
                            f'<div class="chat-bubble-wrap"><div class="chat-bubble-bot"><div class="chat-label">AirAware</div>{safe}</div></div>',
                            unsafe_allow_html=True,
                        )

                _start = time.perf_counter()
                answer, result = invoke_chatbot(
                    user_msg,
                    plant_img_for_invoke,
                    st.session_state.chat_history[:-1],
                    is_resume=is_resume,
                    status_callback=status_callback,
                    stream_callback=_on_stream_chunk,
                )
                _elapsed = time.perf_counter() - _start
                st.session_state.pending_chat_invoke = None
                if answer is not None:
                    plant_result = (result or {}).get("plant_result") or ((result or {}).get("final_result") or {}).get("plant_result") or {}
                    memory_updated = bool(plant_result.get("allergy_saved")) or ("memory updated" in (answer or "").lower())
                    memory_badge = (
                        '<div class="memory-indicator-row"><div class="memory-indicator"><span class="plant">&#127807;</span><span>Memory updated</span></div></div>'
                        if memory_updated else ""
                    )
                    final_result = (result or {}).get("final_result") or {}
                    timing_log = final_result.get("timing", [])
                    _timing_html = _render_timing_breakdown_html(timing_log, _elapsed)
                    safe = html.escape(answer).replace("\n", "<br>")
                    stream_placeholder.markdown(
                        f'<div class="chat-bubble-wrap">{memory_badge}<div class="chat-bubble-bot"><div class="chat-label">AirAware</div>{safe}{_timing_html}</div></div>',
                        unsafe_allow_html=True,
                    )
                    for i in range(len(st.session_state.chat_history) - 1, -1, -1):
                        if st.session_state.chat_history[i][0] == "assistant" and st.session_state.chat_history[i][1] == "__thinking__":
                            st.session_state.chat_history[i] = ("assistant", answer, None, None, _elapsed, {"memory_updated": memory_updated, "timing_log": timing_log})
                            break
                    if result and result.get("awaiting_interrupt"):
                        st.session_state.chatbot_last_state = dict(result)
                    else:
                        st.session_state.chatbot_last_state = None
                    created_new_session = False
                    if user_id:
                        if not st.session_state.current_session_id:
                            title = "New chat"
                            new_sess = create_session(user_id, title)
                            if new_sess:
                                st.session_state.current_session_id = new_sess.get("session_id")
                                st.session_state.current_session_title = new_sess.get("title", title)
                                if st.session_state.current_session_id:
                                    st.session_state.new_session_flash_id = st.session_state.current_session_id
                                    st.session_state.new_session_flash_until = time.time() + 8.0
                                    st.session_state.session_title_memory[st.session_state.current_session_id] = (
                                        st.session_state.current_session_title or title or "New chat"
                                    )
                                    sid = st.session_state.current_session_id
                                    if st.session_state.sessions_list_cache_user == user_id:
                                        exists = any((row.get("session_id") == sid) for row in st.session_state.sessions_list_cache)
                                        if not exists:
                                            st.session_state.sessions_list_cache = [new_sess] + list(st.session_state.sessions_list_cache)
                                created_new_session = True
                                if st.session_state.pending_title_future is None:
                                    st.session_state.pending_title_future = _TITLE_EXECUTOR.submit(
                                        _generate_session_title_llm,
                                        user_msg,
                                    )
                        if st.session_state.current_session_id:
                            append_session_message(user_id, st.session_state.current_session_id, "human", user_msg)
                            append_session_message(user_id, st.session_state.current_session_id, "assistant", answer)
                            sid = st.session_state.current_session_id
                            st.session_state.session_cache[sid] = {
                                "messages": list(st.session_state.chat_history),
                                "title": st.session_state.session_title_memory.get(sid) or st.session_state.current_session_title or "Untitled",
                            }
                    try:
                        from Chatbot.core import get_current_auth
                        auth = get_current_auth()
                        if auth and st.session_state.get("access_token"):
                            st.session_state.access_token = auth["access_token"]
                            if auth.get("refresh_token"):
                                st.session_state.refresh_token = auth["refresh_token"]
                                st.session_state.auth_last_refresh_ts = time.time()
                            if auth.get("user"):
                                st.session_state.user = auth["user"]
                            if auth.get("refresh_token"):
                                _save_auth_cache(
                                    st.session_state.access_token,
                                    auth["refresh_token"],
                                    st.session_state.user or {},
                                )
                    except Exception:
                        pass
                    if created_new_session:
                        st.rerun()
                    else:
                        _chat_fragment_rerun()
                else:
                    st.session_state.chat_history = [x for x in st.session_state.chat_history if not (x[0] == "assistant" and x[1] == "__thinking__")]
                    stream_placeholder.markdown(
                        '<div class="chat-bubble-wrap"><div class="chat-bubble-bot"><div class="chat-label">AirAware</div>Sorry, something went wrong.</div></div>',
                        unsafe_allow_html=True
                    )
                    st.error("Chatbot failed. Check that the API is running and .env is configured.")

    # Mode toggle — sits above the input bar, aligned right
    with st.container(key="chat_mode_row"):
        _spacer, _mode_col = st.columns([7, 3])
        with _mode_col:
            _is_technical = st.session_state.chat_mode == "technical"
            _mode_type = "primary" if _is_technical else "secondary"
            if st.button(
                "⚙ Technical: ON" if _is_technical else "⚙ Technical mode",
                key="chat_mode_btn",
                type=_mode_type,
                width='stretch',
                help="Toggle technical / standard response mode",
            ):
                st.session_state.chat_mode = "basic" if _is_technical else "technical"
                _chat_fragment_rerun()

    # Chat input below conversation
    st.markdown('<div class="chat-input-area">', unsafe_allow_html=True)
    with st.container(key="chat_compose_row"):
        with st.container(key="chat_compose_shell"):
            if st.session_state.plant_image is not None:
                col_plus, col_attach, col_form = st.columns([0.5, 1.8, 7.7], gap="small", vertical_alignment="center")
            else:
                col_plus, col_form = st.columns([0.5, 9.5], gap="small", vertical_alignment="center")
            with col_plus:
                st.button("+", key="open_upload_dialog_btn", use_container_width=False, on_click=open_upload_dialog)
            if st.session_state.plant_image is not None:
                with col_attach:
                    img = st.session_state.plant_image
                    file_name = getattr(img, "name", None) or "image.jpg"
                    safe_name = html.escape(file_name)
                    st.markdown(
                        f'<div class="chat-upload-chip"><span class="chat-upload-chip-name">{safe_name}</span><span class="chat-upload-chip-x">x</span></div>',
                        unsafe_allow_html=True,
                    )
                    if st.button("", key="remove_plant_img", help="Remove image", use_container_width=False):
                        st.session_state.plant_image = None
                        _chat_fragment_rerun()
            with col_form:
                with st.form("chat_form", clear_on_submit=True):
                    col_input, col_send = st.columns([8.5, 1.1], gap="small", vertical_alignment="center")
                    with col_input:
                        question = st.text_input(
                            "Ask a question",
                            placeholder="Ask a question... (Enter to send)",
                            autocomplete="off",
                            label_visibility="collapsed",
                        )
                    with col_send:
                        send_clicked = st.form_submit_button("Send")
    st.markdown('</div>', unsafe_allow_html=True)

    if st.session_state.get("upload_dialog_open"):
        render_upload_dialog()

    if send_clicked:
        plant_img = st.session_state.get("plant_image")
        if question.strip() or plant_img:
            user_msg = question.strip() or "What is this plant?"
            img_b64 = None
            img_mime = "image/jpeg"
            if plant_img is not None:
                plant_img.seek(0)
                img_b64 = base64.b64encode(plant_img.read()).decode("utf-8")
                img_mime = getattr(plant_img, "type", None) or "image/jpeg"
                plant_img.seek(0)
            st.session_state.chat_history.append(("user", user_msg, img_b64, img_mime))
            st.session_state.chat_history.append(("assistant", "__thinking__", None, None))
            st.session_state.pending_chat_invoke = (user_msg, img_b64, img_mime)
            st.session_state.plant_image = None
            st.session_state.chat_tab_default = "Ask AirAware"
            _chat_fragment_rerun()
        else:
            st.warning("Please enter a question or upload a plant image.")


@st.fragment
def _render_chat_tab():
    cur_sid = st.session_state.current_session_id
    pulse_active = bool(
        cur_sid
        and cur_sid == st.session_state.get("new_session_flash_id")
        and time.time() < float(st.session_state.get("new_session_flash_until") or 0.0)
    )

    col_side, col_chat = st.columns([2, 6])
    with col_side:
        st.markdown('<div class="chat-sidebar-anchor" aria-hidden="true"></div>', unsafe_allow_html=True)
        pulse_cls = "chat-sidebar-pulse-flag active" if pulse_active else "chat-sidebar-pulse-flag"
        st.markdown(f'<div class="{pulse_cls}" aria-hidden="true"></div>', unsafe_allow_html=True)
        user_id = st.session_state.user.get("user_id", "") if st.session_state.user else ""
        user_name = (st.session_state.user.get("name") or st.session_state.user.get("email") or "You") if st.session_state.user else "You"

        if user_id:
            if st.session_state.sessions_list_cache_user != user_id or not st.session_state.sessions_list_cache:
                st.session_state.sessions_list_cache = fetch_sessions(user_id) or []
                st.session_state.sessions_list_cache_user = user_id
            sessions_list = list(st.session_state.sessions_list_cache)
        else:
            sessions_list = []

        if user_id and sessions_list:
            for s in sessions_list:
                sid = s.get("session_id", "")
                api_title = s.get("title", "Untitled")
                if sid and sid not in st.session_state.session_title_memory:
                    st.session_state.session_title_memory[sid] = api_title
                if sid and sid not in st.session_state.session_cache:
                    sess = fetch_session(user_id, sid)
                    if sess:
                        messages = [
                            ("user", m["content"], None, None)
                            if m.get("role") == "human"
                            else ("assistant", m["content"], None, None, None, _assistant_meta_from_text(m.get("content", "")))
                            for m in sess.get("messages", [])
                        ]
                        st.session_state.session_cache[sid] = {
                            "messages": messages,
                            "title": st.session_state.session_title_memory.get(sid) or sess.get("title", "Untitled"),
                        }
            if cur_sid and cur_sid not in st.session_state.session_cache and st.session_state.chat_history:
                st.session_state.session_cache[cur_sid] = {
                    "messages": list(st.session_state.chat_history),
                    "title": st.session_state.current_session_title or "New chat",
                }

        st.markdown('<div class="chat-sidebar-section">Your chats</div>', unsafe_allow_html=True)
        search = st.text_input("Search chats", placeholder="Search chats...", key="chat_sidebar_search", label_visibility="collapsed")
        _ = st.button(".", key="chat_search_live_trigger")
        st.markdown('<hr class="chat-sidebar-divider" />', unsafe_allow_html=True)

        existing_ids = {s.get("session_id", "") for s in sessions_list}
        if cur_sid and cur_sid not in existing_ids:
            sessions_list = [{
                "session_id": cur_sid,
                "title": st.session_state.session_title_memory.get(cur_sid) or st.session_state.current_session_title or "New chat",
                "message_count": 0
            }] + sessions_list
        ordered = []
        for s in sessions_list:
            sid = s.get("session_id", "")
            if sid == cur_sid:
                ordered.insert(0, s)
            else:
                ordered.append(s)

        search_lower = (search or "").strip().lower()
        if search_lower:
            ordered = [s for s in ordered if search_lower in (s.get("title") or "").lower()]

        session_title_lookup = {}

        chat_list_container = st.container(height=700)
        with chat_list_container:
            for s in ordered:
                sid = s.get("session_id", "")
                api_title = s.get("title") or "Untitled"
                mem_title = st.session_state.session_title_memory.get(sid)
                cache_title = (st.session_state.session_cache.get(sid) or {}).get("title")
                effective_title = mem_title or cache_title or (st.session_state.current_session_title if sid == cur_sid else None) or api_title
                session_title_lookup[sid] = effective_title
                title = (effective_title[:50] + ("..." if len(effective_title) > 50 else ""))
                is_current = sid == cur_sid

                row_main, row_menu = st.columns([8, 1.5], gap="small", vertical_alignment="center")
                with row_main:
                    btn_type = "primary" if is_current else "secondary"
                    if st.button(title, key=f"session_btn_{sid}", width='stretch', type=btn_type):
                        cached = st.session_state.session_cache.get(sid)
                        if cached:
                            st.session_state.chat_history = list(cached["messages"])
                            st.session_state.current_session_id = sid
                            st.session_state.current_session_title = (
                                st.session_state.session_title_memory.get(sid)
                                or cached.get("title", "Untitled")
                            )
                            st.session_state.chatbot_last_state = None
                            st.session_state.open_session_menu_id = None
                            st.rerun(scope="fragment")
                        else:
                            sess = fetch_session(user_id, sid)
                            if sess:
                                messages = [
                                    ("user", m["content"], None, None)
                                    if m.get("role") == "human"
                                    else ("assistant", m["content"], None, None, None, _assistant_meta_from_text(m.get("content", "")))
                                    for m in sess.get("messages", [])
                                ]
                                local_title = st.session_state.session_title_memory.get(sid) or sess.get("title", "Untitled")
                                st.session_state.session_cache[sid] = {"messages": messages, "title": local_title}
                                st.session_state.chat_history = messages
                                st.session_state.current_session_id = sid
                                st.session_state.current_session_title = local_title
                                st.session_state.chatbot_last_state = None
                                st.session_state.open_session_menu_id = None
                                st.rerun(scope="fragment")
                with row_menu:
                    st.button(
                        "⋯",
                        key=f"session_menu_btn_{sid}",
                        type="secondary",
                        width='stretch',
                        on_click=toggle_session_menu,
                        args=(sid,),
                    )

        if st.button("+ New chat", key="new_chat_btn", width='stretch', type="secondary"):
            st.session_state.chat_history = []
            st.session_state.plant_image = None
            st.session_state.chatbot_last_state = None
            st.session_state.current_session_id = None
            st.session_state.current_session_title = None
            st.session_state.pending_title_future = None
            st.session_state.new_session_flash_id = None
            st.session_state.new_session_flash_until = 0.0
            st.session_state.open_session_menu_id = None
            st.rerun(scope="fragment")

        _enable_instant_sidebar_search()

        open_sid = st.session_state.get("open_session_menu_id")
        if open_sid and user_id:
            open_title = session_title_lookup.get(open_sid) or st.session_state.session_title_memory.get(open_sid) or "Selected chat"
            render_session_options_dialog(user_id, open_sid, open_title)

    with col_chat:
        _render_chat_column()


with tab3:
    _render_chat_tab()

# -------------------------------------------------
# HEALTH METRICS
# -------------------------------------------------
with tab4:
    render_user_health_section(current, city)


# -------------------------------------------------
# GAME
# -------------------------------------------------
with tab5:
    _game_token = st.session_state.get("access_token") or ""
    st.components.v1.iframe(
        f"http://127.0.0.1:8000/game/index.html?token={_game_token}",
        height=720,
        scrolling=False,
    )

