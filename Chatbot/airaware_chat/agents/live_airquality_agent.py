"""live air quality agent -- answers questions about current air quality and weather.

uses two data sources via the AirAware API:
  1. live_airquality_tool -- current AQ readings from Open-Meteo Air Quality API
  2. weather_forecast_tool -- weather data from Open-Meteo Weather API
  3. openmeteo_live_tool -- fallback when primary API is unreachable

the agent explains how current weather is affecting air quality right now.
"""

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from airaware_chat.config import get_openai_client, DEPLOYMENT
from airaware_chat.prompts.live_airquality_prompt import SYSTEM_PROMPT
from airaware_chat.tools.live_airquality_tool import TOOLS as AQ_TOOLS, execute as execute_aq
from airaware_chat.tools.weather_forecast_tool import TOOLS as WX_TOOLS, execute as execute_wx
from airaware_chat.tools.openmeteo_live_tool import TOOLS as OM_TOOLS, execute as execute_om

logger = logging.getLogger("airaware.agents.live")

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


def run(
    messages: list[dict],
    on_phase_change=None,
) -> str:
    """run the live air quality agent. returns the assistant's response."""
    return run_with_timing(messages, on_phase_change=on_phase_change)[0]


def run_with_timing(
    messages: list[dict],
    on_phase_change=None,
) -> tuple[str, list[dict]]:
    """
    Run the live air quality agent with timing info.
    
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
