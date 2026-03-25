"""forecast air quality agent — answers questions about future air quality.

uses two data sources:
  forecast_airquality_tool — 7-day daily forecasts, 6-month forecasts,
                             seasonal patterns, long-term trends, exceedances.
  weather_forecast_tool    — 1-7 day daily weather forecast and current
                             conditions, used to explain why air quality
                             is forecast the way it is.
  openmeteo_forecast_tool  — fallback AQ forecast when analytics API is down.
"""

import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from airaware_chat.config import get_openai_client, DEPLOYMENT
from airaware_chat.prompts.forecast_prompt import SYSTEM_PROMPT
from airaware_chat.tools.forecast_airquality_tool import TOOLS as AQ_TOOLS, execute as execute_aq
from airaware_chat.tools.weather_forecast_tool import TOOLS as WX_TOOLS, execute as execute_wx
from airaware_chat.tools.openmeteo_forecast_tool import TOOLS as OM_TOOLS, execute as execute_om

logger = logging.getLogger("airaware.agents.forecast")

MAX_TOOL_ROUNDS = 10

ALL_TOOLS = AQ_TOOLS + WX_TOOLS + OM_TOOLS

_AQ_NAMES = {t["function"]["name"] for t in AQ_TOOLS}
_WX_NAMES = {t["function"]["name"] for t in WX_TOOLS}
_OM_NAMES = {t["function"]["name"] for t in OM_TOOLS}


def _dispatch(name: str, arguments: str) -> str:
    """route a tool call to the correct executor."""
    if name in _AQ_NAMES:
        return execute_aq(name, arguments)
    if name in _WX_NAMES:
        return execute_wx(name, arguments)
    if name in _OM_NAMES:
        return execute_om(name, arguments)
    return json.dumps({"error": f"unknown tool: {name}"})


def _last_user_message(messages: list[dict]) -> str:
    for m in reversed(messages):
        if (m.get("role") or "").lower() in ("user", "human"):
            return (m.get("content") or "").strip()
    return ""


def _mentions_supported_city(text: str) -> bool:
    low = (text or "").lower()
    return any(c in low for c in ("london", "cape town", "berlin", "madrid", "zagreb"))


def _is_forecast_data_question(text: str) -> bool:
    low = (text or "").lower()
    return any(
        t in low
        for t in (
            "forecast",
            "next week",
            "this week",
            "weekend",
            "next month",
            "over the next",
            "coming days",
            "expected",
            "pm2.5",
            "pm10",
            "aqi",
            "air quality",
            "exceed",
            "who guideline",
        )
    )


def run(
    messages: list[dict],
    on_phase_change=None,
) -> str:
    """run the forecast agent. returns the assistant's response."""
    return run_with_timing(messages, on_phase_change=on_phase_change)[0]


def run_with_timing(
    messages: list[dict],
    on_phase_change=None,
) -> tuple[str, list[dict]]:
    """
    Run the forecast agent with timing info.
    
    Returns:
        response: str — the assistant's final text
        timing_log: list[dict] — timing breakdown {step, label, elapsed_s}
    """
    client = get_openai_client()
    timing_log: list[dict] = []
    turn_start = time.perf_counter()

    def _set_phase(text: str):
        if on_phase_change:
            on_phase_change(text)

    if not any(m.get("content", "") == SYSTEM_PROMPT for m in messages):
        messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})

    for round_num in range(MAX_TOOL_ROUNDS):
        if round_num == 0:
            _set_phase("Thinking...")
        
        llm_start = time.perf_counter()
        response = client.chat.completions.create(
            model=DEPLOYMENT,
            messages=messages,
            tools=ALL_TOOLS,
        )
        llm_elapsed = time.perf_counter() - llm_start
        timing_log.append({
            "step": f"Round {round_num + 1}",
            "label": "LLM call",
            "elapsed_s": llm_elapsed,
        })
        
        msg = response.choices[0].message

        if not msg.tool_calls:
            user_q = _last_user_message(messages)
            reply_low = (msg.content or "").lower()
            asked_city_in_reply = bool(
                re.search(r"\b(which city|what city|confirm .*city|asking about .*city|is it .*city)\b", reply_low)
            )
            needs_tool_retry = (
                round_num == 0
                and _is_forecast_data_question(user_q)
                and (
                    _mentions_supported_city(user_q)
                    or asked_city_in_reply
                )
            )
            if needs_tool_retry:
                messages.append({"role": "assistant", "content": msg.content or ""})
                messages.append({
                    "role": "system",
                    "content": (
                        "You must call at least one relevant tool before answering forecast/data questions. "
                        "If the user already named a supported city, do not ask to confirm city again."
                    ),
                })
                continue
            reply = msg.content or ""
            logger.info("responded after %d tool round(s)", round_num)
            total_elapsed = time.perf_counter() - turn_start
            timing_log.append({
                "step": "Total",
                "label": "End-to-end",
                "elapsed_s": total_elapsed,
            })
            return reply, timing_log

        messages.append({
            "role": "assistant",
            "content": msg.content,
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ],
        })

        # Execute tool calls in parallel
        _set_phase("Fetching data...")

        def _run_tool(tc):
            t0 = time.perf_counter()
            tc_name = tc.function.name
            tc_args = tc.function.arguments
            result = _dispatch(tc_name, tc_args)
            return tc.id, tc_name, result, time.perf_counter() - t0

        tool_results: dict[str, tuple] = {}
        parallel_start = time.perf_counter()

        with ThreadPoolExecutor(max_workers=len(msg.tool_calls)) as pool:
            futures = {pool.submit(_run_tool, tc): tc for tc in msg.tool_calls}
            for future in as_completed(futures):
                tc_id, tc_name, result, elapsed = future.result()
                tool_results[tc_id] = (tc_name, result, elapsed)
                logger.info("tool %s completed in %.3fs", tc_name, elapsed)

        parallel_elapsed = time.perf_counter() - parallel_start

        for tc_id, (tc_name, _, elapsed) in tool_results.items():
            timing_log.append({
                "step": f"Round {round_num + 1}",
                "label": f"Tool: {tc_name}",
                "elapsed_s": elapsed,
            })
        if len(msg.tool_calls) > 1:
            timing_log.append({
                "step": f"Round {round_num + 1}",
                "label": f"Tools wall-clock ({len(msg.tool_calls)} parallel)",
                "elapsed_s": parallel_elapsed,
            })

        for tc in msg.tool_calls:
            _, result, _ = tool_results[tc.id]
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

        _set_phase("Returning answer...")

    total_elapsed = time.perf_counter() - turn_start
    timing_log.append({
        "step": "Total",
        "label": "End-to-end (max rounds hit)",
        "elapsed_s": total_elapsed,
    })
    return "reached maximum tool rounds. please try a simpler question.", timing_log
