"""
Live air quality agent - wrapper around airaware_chat's live_airquality_agent.
Preserves her agent's expected input format: mode + today's date + user message.
Supports parallel tool execution and timing recording.
"""

from datetime import date
from typing import Any

from Chatbot.core import ParentState, _log


def live_airquality_agent_node(state: ParentState) -> dict[str, Any]:
    """Wrap airaware_chat live_airquality_agent. Returns live_airquality_result with timing."""
    _log("graph", "  -> live_airquality_agent")
    agent_inputs = state.get("agent_inputs") or {}
    my_input = agent_inputs.get("live_airquality_agent", {})
    msg = my_input.get("message", state.get("latest_user_message") or "")

    if not (msg or "").strip():
        return {"live_airquality_result": {"status": "placeholder", "text": "No question provided for air quality.", "timing": []}}

    _mode = state.get("chat_mode", "basic")
    messages = [
        {"role": "system", "content": f"mode: {_mode}"},
        {"role": "system", "content": f"today's date: {date.today().isoformat()}"},
        {"role": "user", "content": msg},
    ]

    # Get phase callback from state if available (for UI status updates)
    on_phase_change = state.get("on_phase_change")

    try:
        from airaware_chat.agents.live_airquality_agent import run_with_timing
        text, timing_log = run_with_timing(messages, on_phase_change=on_phase_change)
        _log("live_airquality", "Completed with %d timing entries", len(timing_log))
        return {"live_airquality_result": {"status": "ok", "text": text, "timing": timing_log}}
    except Exception as e:
        _log("live_airquality", "Agent failed: %s", e)
        return {"live_airquality_result": {"status": "error", "text": f"Live air quality agent error: {e}", "timing": []}}
