"""
Forecast agent - answers questions about future air quality and weather.
Uses airaware_chat's forecast_agent (analytics API + Open-Meteo fallback).
Supports parallel tool execution and timing recording.
"""

from datetime import date
from typing import Any

from Chatbot.core import ParentState, _log


def forecast_agent_node(state: ParentState) -> dict[str, Any]:
    """Wrap airaware_chat forecast_agent. Returns forecast_result with timing."""
    _log("graph", "  -> forecast_agent")
    agent_inputs = state.get("agent_inputs") or {}
    my_input = agent_inputs.get("forecast_agent", {})
    msg = my_input.get("message", state.get("latest_user_message") or "")

    if not (msg or "").strip():
        return {"forecast_result": {"status": "placeholder", "text": "No question provided for forecast.", "timing": []}}

    _mode = state.get("chat_mode", "basic")
    messages = [
        {"role": "system", "content": f"mode: {_mode}"},
        {"role": "system", "content": f"today's date: {date.today().isoformat()}"},
        {"role": "user", "content": msg},
    ]

    # Get phase callback from state if available (for UI status updates)
    on_phase_change = state.get("on_phase_change")

    try:
        from airaware_chat.agents.forecast_agent import run_with_timing
        text, timing_log = run_with_timing(messages, on_phase_change=on_phase_change)
        _log("forecast", "Completed with %d timing entries", len(timing_log))
        return {"forecast_result": {"status": "ok", "text": text, "timing": timing_log}}
    except Exception as e:
        _log("forecast", "Agent failed: %s", e)
        return {"forecast_result": {"status": "error", "text": f"Forecast agent error: {e}", "timing": []}}
