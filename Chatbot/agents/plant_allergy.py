"""
Plant allergy agent - plant identification, allergy history, image analysis.
Handles branches A (list allergies), B (named plant check), C (identify image),
D (identify + allergy), E (report allergy).
"""

from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path
from typing import Any, Literal

from Chatbot.core import (
    ParentState,
    PlantAllergyState,
    _get_allergy_records,
    _get_dummy_plant_identification,
    _get_plant_knowledge,
    _get_vision_llm,
    _llm_find_allergy_match,
    _llm_find_allergy_matches_batch,
    _log,
    _mime_from_path,
    _resolve_plant_to_official_name,
    _save_allergy_record,
    _save_health_condition,
)

# -----------------------------------------------------------------------------
# Prompts (plant-specific)
# -----------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a plant classifier and allergy consultant.

If the user provides an image:
1. Identify the most likely plant in the image.
2. State confidence as high, medium, or low.
3. Explain possible allergy or pollen relevance.
4. State the usual season or time of year when this plant is most likely to trigger allergies.
5. Be careful with uncertainty. Do not claim certainty if the image is unclear.
6. Do not provide medical diagnosis.
7. End by asking "Did this plant cause symptoms for you?" ONLY when the user did a simple identification (e.g. "what is this flower?") — NOT when they asked about allergies (e.g. "am I allergic to this?", "could this cause problems?").

If the user does not provide an image:
Answer as a plant classifier and allergy consultant.

Always separate:
- Identification / observed facts
- Allergy interpretation
- Caution / uncertainty"""


IDENTIFY_PLANT_PROMPT = """Identify the plant in this image. Return JSON only:
{
  "plant_identification": "common and/or scientific name",
  "confidence": "high" | "medium" | "low",
  "allergy_relevance": "brief note on pollen/allergy potential",
  "peak_season": "when it typically triggers allergies"
}
No other text."""

TOOLS_SYSTEM_ADDON = """

You have access to tools. ALWAYS use them for image identification and allergy queries — do not identify plants from the image yourself.

1. **identify_plant**: Call FIRST when the user provides an image. Returns structured plant identification. You must call this to get the plant identity — do not infer from the image in your response.

2. **get_allergy_records**: Call when the user asks about their allergies or whether a plant could cause problems. Use plant from identify_plant to check their records. Call AFTER identify_plant when both apply.

3. **classify_allergy_feedback**: ONLY when the user REPORTS symptoms (e.g. "yes I'm sneezing"). NOT for questions. Requires last_plant_context and non-empty symptoms_reported.

4. **record_health_condition**: When the user tells you about a diagnosed health condition related to breathing or air quality (e.g. asthma, COPD, heart disease), record it with a short severity and optional notes so future advice can take it into account.

For "could this plant cause problems for me?" or "am I allergic to this?" with an image: call identify_plant, then get_allergy_records. You MUST give a direct answer: check if the identified plant appears in their allergy records. If yes: "Yes, you have reported [symptoms] to [plant]." If no: "You have no recorded allergies to [plant]." Do not give generic advice — use their actual records.

Do NOT ask "Did this plant cause symptoms for you?" when the user is asking about their allergies. Only ask that when they did a simple identification (e.g. "what is this flower?") without an allergy question."""

STYLE = """
Do NOT start with greetings like "Hello!", "Hi!", or "It sounds like...". Answer the question directly.
Always use proper capitalization for plant names (e.g. Tulip, Rose, Ragweed, not tulip, rose, ragweed)."""


# -----------------------------------------------------------------------------
# Helpers for tools / analyze flow
# -----------------------------------------------------------------------------


def _load_allergy_records() -> str:
    """Load all allergy records. Returns JSON string."""
    records = _get_allergy_records(llm=_get_vision_llm())
    return json.dumps(records, indent=2, ensure_ascii=False)


def _is_image_a_plant(image_bytes: bytes, mime: str, llm: Any) -> bool:
    """Vision check: does the image contain a plant, flower, or botanical subject?"""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not llm or not image_bytes:
        return True
    data_url = f"data:{mime};base64,{base64.b64encode(image_bytes).decode()}"
    prompt = """Does this image show a plant, flower, tree, grass, weed, or any botanical subject?
Exclude: cars, animals, people, food, buildings, objects, etc.
Return JSON only: {"is_plant": true|false}"""
    msg = HumanMessage(content=[
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": data_url}},
    ])
    raw = llm.invoke([SystemMessage(content="Return JSON only."), msg]).content or ""
    m = re.search(r'"is_plant"\s*:\s*(true|false)', raw, re.I)
    return m and m.group(1).lower() == "true"


def _is_allergy_related_text(user_msg: str) -> bool:
    """True if the text asks about allergies/symptoms."""
    if not (user_msg or "").strip():
        return False
    lower = user_msg.lower()
    keywords = ("allerg", "symptom", "what are my", "list my", "what am i allergic", "could this cause", "my allergies")
    return any(k in lower for k in keywords)


def _create_identify_plant_tool(image_bytes: bytes, mime: str):
    """Create identify_plant tool with image in closure."""
    from langchain_core.messages import HumanMessage
    from langchain_core.tools import tool

    @tool
    def identify_plant() -> str:
        """Identify the plant in the image the user provided. Call this FIRST when the user sends an image."""
        llm = _get_vision_llm()
        if not llm:
            return json.dumps({"error": "LLM not configured"})
        data_url = f"data:{mime};base64,{base64.b64encode(image_bytes).decode()}"
        msg = HumanMessage(content=[
            {"type": "text", "text": IDENTIFY_PLANT_PROMPT},
            {"type": "image_url", "image_url": {"url": data_url}},
        ])
        raw = llm.invoke([msg]).content or ""
        if "```" in raw:
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start >= 0 and end > start:
                raw = raw[start:end]
        return raw

    return identify_plant


def _create_tools():
    from langchain_core.tools import tool

    @tool
    def classify_allergy_feedback(
        plant_identification: str,
        symptoms_reported: list[str],
        severity: str,
        notes: str = "",
    ) -> str:
        """Record symptom feedback. ONLY call when the user explicitly reports symptoms."""
        if not symptoms_reported or (isinstance(symptoms_reported, list) and len(symptoms_reported) == 0):
            return "No symptoms to record. Only call this tool when the user reports actual symptoms."
        data = {
            "plant_identification": plant_identification,
            "symptoms_reported": symptoms_reported,
            "severity": severity,
            "notes": notes,
        }
        return _save_allergy_record(data)

    @tool
    def get_allergy_records() -> str:
        """Retrieve the user's saved allergy records."""
        records = _get_allergy_records(llm=_get_vision_llm())
        return json.dumps(records, indent=2, ensure_ascii=False)

    @tool
    def record_health_condition(
        condition_name: str,
        severity: str,
        notes: str = "",
    ) -> str:
        """Record a general health condition the user mentions (e.g. asthma, COPD, heart disease)."""
        data = {
            "condition_name": condition_name,
            "severity": severity,
            "notes": notes,
        }
        return _save_health_condition(data)

    return [classify_allergy_feedback, get_allergy_records, record_health_condition]


def _log_tool_call(name: str, args: dict | None = None) -> None:
    args_str = json.dumps(args, indent=2, ensure_ascii=False) if args else "{}"
    print(f"\n[TOOL CALL] {name}({args_str})\n", file=sys.stderr)


def analyze(
    user_text: str,
    image_bytes: bytes | None = None,
    mime: str = "image/jpeg",
    last_plant_context: str | None = None,
    chat_history: list | None = None,
) -> tuple[str, str | None]:
    """
    Unified flow for API: LLM decides when to call get_allergy_records or classify_allergy_feedback.
    Returns (response_text, updated_context for next turn).
    """
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

    llm = _get_vision_llm()
    if llm is None:
        return ("Error: LLM not configured. Set FOUNDRY_EMBEDDINGS_ENDPOINT and FOUNDRY_EMBEDDINGS_KEY (or AZURE_OPENAI_*) in .env", None)

    tools = _create_tools()
    tool_map = {t.name: t for t in tools}
    tools_to_bind: list = []
    if image_bytes:
        tools_to_bind.append(_create_identify_plant_tool(image_bytes, mime))
    tools_to_bind.append(tool_map["get_allergy_records"])
    tools_to_bind.append(tool_map["record_health_condition"])
    if last_plant_context:
        tools_to_bind.append(tool_map["classify_allergy_feedback"])
    tool_map = {t.name: t for t in tools_to_bind}

    system_content = SYSTEM_PROMPT + TOOLS_SYSTEM_ADDON
    messages: list = [SystemMessage(content=system_content)]

    if chat_history:
        messages.extend(chat_history)
    if last_plant_context and not chat_history:
        messages.append(AIMessage(content=last_plant_context))
    if image_bytes:
        data_url = f"data:{mime};base64,{base64.b64encode(image_bytes).decode()}"
        user_content = user_text or "What plant is this?"
        messages.append(HumanMessage(content=[
            {"type": "text", "text": user_content},
            {"type": "image_url", "image_url": {"url": data_url}},
        ]))
    else:
        messages.append(HumanMessage(content=user_text))

    llm_with_tools = llm.bind_tools(tools_to_bind)
    msg = llm_with_tools.invoke(messages)

    max_tool_rounds = 5
    for _ in range(max_tool_rounds):
        if not getattr(msg, "tool_calls", None):
            break
        messages.append(msg)
        for tc in msg.tool_calls:
            name = getattr(tc, "name", tc.get("name", ""))
            args = getattr(tc, "args", tc.get("args", {}))
            tc_id = getattr(tc, "id", tc.get("id", ""))
            _log_tool_call(name, args)
            if name in tool_map:
                result = tool_map[name].invoke(args) if args else tool_map[name].invoke({})
                messages.append(ToolMessage(tool_call_id=tc_id, content=result))
        msg = llm_with_tools.invoke(messages)

    raw = msg.content or ""
    updated_context = raw if image_bytes else None
    return (raw, updated_context)


# -----------------------------------------------------------------------------
# Classification and branch logic
# -----------------------------------------------------------------------------


def _classify_plant_request(
    user_msg: str,
    has_image: bool,
    llm: Any,
) -> Literal["A", "B", "C", "D", "E", "F"]:
    """Classify request into A/B/C/D/E/F using LLM."""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not llm:
        _log("classify", "no LLM, fallback -> %s", "D" if has_image else "A")
        return "D" if has_image else "A"

    prompt = """Classify the user's plant/allergy request.

Given:
- user_message: the user's text
- has_image: whether they attached an image

Return exactly ONE letter:
A) list_user_allergies - user asks to list/show their allergies (e.g. "what are my allergies?", "what am I allergic to?") - NO specific plant name, NO image
B) check_named_plant_allergy - user ASKS about a SPECIFIC plant (e.g. "am I allergic to daisies?", "do I have an allergy to lavender?") - they want to CHECK if they're allergic
C) identify_plant_from_image - user has image and asks "what is this?" or simple identification only - NO allergy question
D) identify_and_check_allergy_from_image - user has image AND asks about allergies (e.g. "am I allergic to this?", "could this cause problems?")
E) report_allergy - user REPORTS/STATES an allergy (e.g. "I'm allergic to lavender", "I have an allergy to Lavender", "I have an allergy to roses", "I'm allergic to lavender, I get sneezing and temperature") - they are TELLING us, not asking. Use E when they say "I have" or "I'm allergic" (first person, stating). Use B when they ASK "am I allergic" or "do I have an allergy".
F) report_health_condition - user REPORTS a general health condition NOT a plant allergy (e.g. "I have asthma", "I was diagnosed with COPD", "I suffer from hay fever", "I have a heart condition", "I have eczema"). Use F when the condition is a disease/illness, NOT a specific plant name."""

    _log("classify", "calling LLM...")
    msg = HumanMessage(
        content=f"user_message: {user_msg}\nhas_image: {has_image}\n\n{prompt}\n\nReturn JSON only: {{\"request_type\": \"A\"|\"B\"|\"C\"|\"D\"|\"E\"}}"
    )
    raw = llm.invoke([SystemMessage(content="Return JSON only."), msg]).content or ""
    _log("classify", "LLM returned, parsing")
    m = re.search(r'"request_type"\s*:\s*"([ABCDEF])"', raw, re.I)
    if m:
        return m.group(1).upper()
    return "D" if has_image else "A"


def _classify_plant_request_types(
    user_msg: str,
    has_image: bool,
    llm: Any,
) -> list[str]:
    """Classify request into one or more request types (A/B/C/D/E/F)."""
    from langchain_core.messages import HumanMessage, SystemMessage

    valid = {"A", "B", "C", "D", "E", "F"}
    order = ["A", "B", "C", "D", "E", "F"]

    if not llm:
        single = _classify_plant_request(user_msg, has_image, llm)
        return [single]

    prompt = """Classify the user's plant/allergy request into one or more intents.

Given:
- user_message: user's text
- has_image: whether they attached an image

Available intents:
A) list_user_allergies - user asks to list/show their allergies (e.g. "what are my allergies?", "what am I allergic to?", "am I allergic to anything?", "am I allergic to something?", "do I have any allergies?"). "Anything" and "something" are NOT plant names; these mean list all my allergies → A only.
B) check_named_plant_allergy - user asks about allergy to specific named plant(s) (e.g. "am I allergic to roses?")
C) identify_plant_from_image - user asks to identify image only
D) identify_and_check_allergy_from_image - user asks image allergy question (e.g. "am I allergic to this?")
E) report_allergy - user states/reports they are allergic to a plant
F) report_health_condition - user reports a general health condition, NOT a plant allergy (e.g. "I have asthma", "I was diagnosed with COPD", "I suffer from hay fever", "I have a heart condition"). Use F when the named condition is a disease/illness, not a plant name.

Rules:
- Return ALL applicable intents as a list.
- CRITICAL — List-only questions: If the user message is asking to list their allergies and the only "plant" mentioned is a placeholder word (anything, something, stuff, etc.), return ["A"] ONLY. Do NOT include B. Examples that must be ["A"] only: "am I allergic to anything?", "am I allergic to something?", "do I have any allergies?", "am I allergic to stuff?". The word after "allergic to" must be a real plant name (e.g. roses, ragweed) to include B; "anything"/"something"/"stuff" are not plant names.
- If message asks for both image handling and allergy list, include both (e.g. ["A","C"] or ["A","D"]).
- If message has image and asks allergy about image, include D (not C).
- If message has image and includes BOTH:
  - an image-reference allergy check ("this", "this plant", "from this image"), AND
  - one or more explicitly named plants (e.g. tulips, ragweed, sunflower),
  then include BOTH D and B.
- If has_image is true and the user asks a named-plant text check (B) without referring to "this" image, include C as well so image identification is also answered.
- A is ONLY for broad allergy-list requests (e.g. "what are my allergies", "list my allergies", "what am I allergic to").
- If the user asks ONLY about "this" image (e.g. "am I allergic to this?", "do I have a recorded allergy to this?", "is this plant in my allergy records?"), classify as D only unless they ALSO explicitly ask a broad list question.
- If no intent applies, return [].

Examples (required behavior):
- user_message: "what are my allergies?" , has_image: false -> {"request_types":["A"]}
- user_message: "am I allergic to anything?" , has_image: false -> {"request_types":["A"]}
- user_message: "am I allergic to something?" , has_image: false -> {"request_types":["A"]}
- user_message: "do I have any allergies?" , has_image: false -> {"request_types":["A"]}
- user_message: "am I allergic to tulips?" , has_image: false -> {"request_types":["B"]}
- user_message: "I'm allergic to olive tree" , has_image: false -> {"request_types":["E"]}
- user_message: "what is this?" , has_image: true -> {"request_types":["C"]}
- user_message: "am I allergic to this?" , has_image: true -> {"request_types":["D"]}
- user_message: "do I have a recorded allergy to this?" , has_image: true -> {"request_types":["D"]}
- user_message: "is this plant in my allergy records?" , has_image: true -> {"request_types":["D"]}
- user_message: "am I allergic to roses?" , has_image: true -> {"request_types":["B","C"]}
- user_message: "what is this and what are my allergies?" , has_image: true -> {"request_types":["A","C"]}
- user_message: "am I allergic to this and what are my allergies?" , has_image: true -> {"request_types":["A","D"]}
- user_message: "am I allergic to this or tulips and list all my allergies?" , has_image: true -> {"request_types":["A","B","D"]}
- user_message: "am I allergic to this or tulips?" , has_image: true -> {"request_types":["B","D"]}
- user_message: "am I allergic to tulips and what are my allergies?" , has_image: false -> {"request_types":["A","B"]}
- user_message: "what are my allergies and am I allergic to lilac?" , has_image: false -> {"request_types":["A","B"]}

Important:
- For mixed questions, NEVER return only one intent if multiple intents are clearly asked.
- Preserve intent order using this priority when multiple apply: A, B, C, D, E.
- For "am I allergic to anything?" or "am I allergic to something?" you MUST return {"request_types":["A"]} only. NEVER return ["A","B"] or ["B"] for these — "anything"/"something" are not plant names.
- For user_message "am I allergic to tulips and what are my allergies?" you MUST return {"request_types":["A","B"]}, not just ["B"].
- For user_message "what are my allergies and am I allergic to lilac?" you MUST return {"request_types":["A","B"]}.
- For user_message "am I allergic to this or tulips and list all my allergies?" with has_image=true you MUST return {"request_types":["A","B","D"]}.

Return JSON only:
{"request_types": ["A","C"]}"""

    raw = llm.invoke([
        SystemMessage(content="Return JSON only."),
        HumanMessage(content=f"user_message: {user_msg}\nhas_image: {has_image}\n\n{prompt}"),
    ]).content or ""

    parsed_types: list[str] = []
    try:
        raw_text = str(raw).strip()
        if "```" in raw_text:
            fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, re.S | re.I)
            if fence_match:
                raw_text = fence_match.group(1).strip()
        if not raw_text.startswith("{"):
            obj_match = re.search(r"\{.*\}", raw_text, re.S)
            if obj_match:
                raw_text = obj_match.group(0).strip()

        data = json.loads(raw_text)
        items = data.get("request_types", [])
        if not isinstance(items, list):
            # tolerate single-intent shape from model: {"request_type":"B"}
            single = data.get("request_type")
            if single is not None:
                items = [single]
        if isinstance(items, list):
            for item in items:
                t = str(item).strip().upper()
                if t in valid and t not in parsed_types:
                    parsed_types.append(t)
    except json.JSONDecodeError:
        pass

    if not parsed_types:
        low = (user_msg or "").lower()
        _health_kw = ("i have asthma", "i have copd", "i have eczema", "i have hay fever",
                       "i was diagnosed with", "i suffer from", "i have a heart condition",
                       "i have diabetes", "i have bronchitis")
        if has_image and any(t in low for t in ("am i allergic to this", "allergic to this", "could this cause", "this plant")):
            parsed_types = ["D"]
        elif any(t in low for t in ("i'm allergic to", "i am allergic to", "im allergic to", "i have an allergy to", "i have allergy to")):
            parsed_types = ["E"]
        elif any(t in low for t in _health_kw):
            parsed_types = ["F"]
        elif any(t in low for t in ("what are my allergies", "list my allergies", "what am i allergic to")):
            parsed_types = ["A"]
        elif "allergic to" in low or "allergy to" in low:
            parsed_types = ["B"]
        elif has_image:
            parsed_types = ["C"]
        else:
            parsed_types = ["A"]

    # Heuristic: "allergy to X" / "allergic to X" should run B so we can return
    # unknown_plant for non-plants (e.g. ninja), but avoid forcing B for pure
    # first-person REPORT statements that are already E (e.g. "I'm allergic to X").
    msg_lower = (user_msg or "").lower()
    is_report_statement = any(
        phrase in msg_lower for phrase in (
            "i'm allergic to",
            "i am allergic to",
            "im allergic to",
            "i have an allergy to",
            "i have allergy to",
        )
    )
    is_explicit_check_question = (
        "?" in (user_msg or "")
        or "am i allergic to" in msg_lower
        or "do i have an allergy to" in msg_lower
        or "do i have allergy to" in msg_lower
        or "could this cause" in msg_lower
    )

    # Pure list request with no plant name → A only; do not add B. Includes "am i allergic to anything/something?" (classifier often returns A+B; strip B).
    msg_stripped = (user_msg or "").strip().lower()
    pure_list_msg = (
        re.match(r"^(what am i allergic to|what are my allergies|list my allergies)\s*[?.!]*$", msg_stripped)
        or re.match(r"^(am i allergic to (anything|something|stuff)|do i have any allergies?)\s*[?.!]*$", msg_stripped)
        or ("allergic to anything" in msg_stripped or "allergic to something" in msg_stripped or "if im allergic to anything" in msg_stripped or "if i'm allergic to anything" in msg_stripped)
    )
    if pure_list_msg:
        if "B" in parsed_types:
            parsed_types = [t for t in parsed_types if t != "B"]
        if "A" not in parsed_types:
            parsed_types = ["A"] + [t for t in parsed_types if t != "A"]

    if "B" not in parsed_types and ("allergic to" in msg_lower or "allergy to" in msg_lower):
        if is_report_statement and not is_explicit_check_question:
            pass
        elif "A" in parsed_types and pure_list_msg:
            pass
        elif has_image:
            m = re.search(r"(?:allergy to|allergic to)\s+(\w+)", msg_lower)
            if m and m.group(1).strip() in ("this", "it", "that"):
                pass  # "this" = image; D handles it, do not add B
            else:
                parsed_types.append("B")
        else:
            parsed_types.append("B")

    # If classifier returned both E and B for a pure report statement, prefer E.
    if "E" in parsed_types and "B" in parsed_types and is_report_statement and not is_explicit_check_question:
        parsed_types = [t for t in parsed_types if t != "B"]

    return [t for t in order if t in parsed_types]


def _format_plant_name(name: str) -> str:
    """Normalize plant name: capitalize each word."""
    if not name or not isinstance(name, str):
        return name or ""
    if "(" in name and ")" in name:
        common, _, rest = name.partition("(")
        latin = rest.rstrip(")")
        return " ".join(w.capitalize() for w in common.strip().split()) + " (" + latin + ")"
    return " ".join(w.capitalize() for w in name.strip().split())


def _normalize_plant_data_for_display(data: dict) -> dict:
    """Normalize plant_result for display/finalize."""
    out = dict(data)
    plant = out.get("plant") or out.get("plant_identification")
    if plant:
        out["plant"] = _format_plant_name(str(plant))
    return out


def _format_allergy_list_text(recs: list[dict]) -> str:
    """Deterministic list-allergies formatting for readable output. Skips unknown/empty plant_identification."""
    _skip = ("", "unknown", "unknown plant")
    valid = [r for r in (recs or []) if (r.get("plant_identification") or "").strip() and (r.get("plant_identification") or "").strip().lower() not in _skip]
    if not valid:
        return "No recorded allergies."
    lines: list[str] = []
    for r in valid:
        plant = str(r.get("plant_identification", "?") or "?").strip()
        syms = r.get("symptoms_reported") or []
        sym_text = ", ".join(str(s).strip() for s in syms if str(s).strip()) or "no symptoms reported"
        lines.append(f"- {plant}: {sym_text}")
    return "Your recorded allergies:\n" + "\n".join(lines)


def _finalize_plant_result_llm(plant_data: dict, *, omit_symptom_questions: bool = False) -> str:
    """LLM that turns plant agent's structured output into a natural answer.
    When omit_symptom_questions is True (combined 2+ plants with one follow-up), do not ask for symptoms in the text."""
    from langchain_core.messages import HumanMessage, SystemMessage

    plant_data = _normalize_plant_data_for_display(plant_data)
    # User said no/negative to "Did this plant cause symptoms?" — one short line only, never repeat plant ID.
    if plant_data.get("short_ack_only"):
        plant = plant_data.get("plant", "?")
        return f"Alright, no problem - you don't have any recorded allergies to {plant}."
    # Image flow resume "no": status "identified" with no known allergy is always the follow-up ack (first turn returns an interrupt, so we never finalize that).
    status = plant_data.get("status", "")
    if status == "list_allergies":
        return _format_allergy_list_text(plant_data.get("allergies", []) or [])
    if status in ("identified", "identified_and_checked") and not plant_data.get("known_user_allergy") and not plant_data.get("allergy_saved"):
        plant = plant_data.get("plant", "?")
        return f"Alright, no problem - you don't have any recorded allergies to {plant}."
    if status == "health_condition_saved":
        return plant_data.get("text", "Memory updated. Health condition recorded.")
    if status == "multi_plant_symptoms_saved":
        saved = plant_data.get("saved") or []
        lines = [f"{r.get('plant_identification', '?')}: {', '.join(r.get('symptoms_reported', []))}" for r in saved]
        return "Memory updated. I've recorded your allergies: " + "; ".join(lines) + ". Try to avoid exposure and keep antihistamines handy if needed."
    if status == "multi_plant_no_symptoms":
        plants = plant_data.get("plants") or []
        if not plants:
            return "Alright, no problem - you don't have any recorded allergies to those plants."
        if len(plants) == 1:
            return f"Alright, no problem - you don't have any recorded allergies to {plants[0]}."
        if len(plants) == 2:
            return f"Alright, no problem - you don't have any recorded allergies to {plants[0]} or {plants[1]}."
        return "Alright, no problem - you don't have any recorded allergies to " + ", ".join(plants[:-1]) + ", or " + plants[-1] + "."
    llm = _get_vision_llm()
    if not llm:
        if plant_data.get("status") == "health_condition_saved":
            return plant_data.get("text", "Memory updated. Health condition recorded.")
        if plant_data.get("status") == "combined":
            parts = plant_data.get("parts", []) or []
            out_parts: list[str] = []
            for part in parts:
                if not isinstance(part, dict):
                    continue
                t = str(part.get("text", "") or "").strip()
                if t:
                    out_parts.append(t)
            return "\n\n".join(out_parts).strip()
        if plant_data.get("status") == "list_allergies":
            recs = [r for r in (plant_data.get("allergies") or []) if (r.get("plant_identification") or "").strip() and (r.get("plant_identification") or "").strip().lower() not in ("unknown", "unknown plant")]
            if not recs:
                return "No recorded allergies."
            lines = [f"- {r.get('plant_identification', '?')}: {', '.join(r.get('symptoms_reported', []))}" for r in recs]
            return "Your recorded allergies:\n" + "\n".join(lines)
        if plant_data.get("status") == "error":
            return plant_data.get("error_message", plant_data.get("text", "An error occurred."))
        if plant_data.get("status") == "unknown_plant":
            plant = str(plant_data.get("plant", "") or "").strip()
            if not plant or plant.lower() == "unknown plant":
                return "I don't recognize that as a plant name. Please provide a real plant name so I can check your allergies."
            return f'I don\'t recognize "{plant}" as a plant name. Please provide a real plant name so I can check your allergies.'
        if plant_data.get("status") == "named_plant_check":
            plant = plant_data.get("plant", "?")
            if plant_data.get("duplicate_report"):
                return f"I already have your allergy to {plant} recorded. Try to avoid high-pollen exposure and keep your usual symptom plan ready."
            if plant_data.get("allergy_saved"):
                if plant_data.get("symptoms_unknown"):
                    return f"Memory updated. I've recorded your allergy to {plant}. No specific symptoms were recorded. Try to avoid direct contact and keep antihistamines handy if needed."
                sym_list = (plant_data.get("stored_allergy_record") or {}).get("symptoms_reported") or []
                sym = ", ".join(sym_list) if sym_list else ""
                return f"Memory updated. I've recorded your allergy to {plant}" + (f" ({sym})." if sym else ". ") + " Try to avoid direct contact and keep antihistamines handy if needed."
            if plant_data.get("known_user_allergy"):
                rec = plant_data.get("stored_allergy_record", {})
                sym_list = rec.get("symptoms_reported") or []
                if not sym_list:
                    return f"Yes, you have a recorded allergy to {plant}. No specific symptoms were recorded. It's advisable to avoid direct exposure and keep antihistamines handy if needed."
                sym = ", ".join(sym_list)
                return f"Yes, you have reported allergies to {plant}: {sym}."
            return f"Alright, no problem - you don't have any recorded allergies to {plant}."
        if plant_data.get("status") == "identified":
            plant = plant_data.get("plant", "?")
            rel = plant_data.get("allergy_relevance", "")
            peak = plant_data.get("peak_season", "")
            return f"The plant in the picture is {plant}. {rel} Peak season: {peak}."
        if plant_data.get("status") == "identified_and_checked":
            plant = plant_data.get("plant", "?")
            if plant_data.get("known_user_allergy"):
                rec = plant_data.get("stored_allergy_record", {}) or {}
                sym = ", ".join(rec.get("symptoms_reported", []))
                if sym:
                    return f"Yes, you have a recorded allergy to {plant}. Your recorded symptoms are {sym}."
                return f"Yes, you have a recorded allergy to {plant}."
            return f"No, you do not have a recorded allergy to {plant}."
        if plant_data.get("status") == "multi_plant_symptoms_saved":
            saved = plant_data.get("saved") or []
            lines = [f"{r.get('plant_identification', '?')}: {', '.join(r.get('symptoms_reported', []))}" for r in saved]
            return "Memory updated. I've recorded your allergies: " + "; ".join(lines) + ". Try to avoid exposure and keep antihistamines handy if needed."
        if plant_data.get("status") == "multi_plant_no_symptoms":
            plants = plant_data.get("plants") or []
            if len(plants) <= 1:
                return f"Alright, no problem - you don't have any recorded allergies to {plants[0] if plants else 'those plants'}."
            if len(plants) == 2:
                return f"Alright, no problem - you don't have any recorded allergies to {plants[0]} or {plants[1]}."
            return "Alright, no problem - you don't have any recorded allergies to " + ", ".join(plants[:-1]) + ", or " + plants[-1] + "."
        return json.dumps(plant_data)

    status = plant_data.get("status", "")
    if status == "combined":
        parts = plant_data.get("parts", []) or []
        if not parts:
            return ""
        # Special case: report+check merged for the same named plant after a new save.
        # Prefer explicit "noted" confirmation wording over generic combined phrasing.
        if all(isinstance(p, dict) and p.get("status") == "named_plant_check" for p in parts):
            saved_parts = [p for p in parts if p.get("allergy_saved")]
            if saved_parts:
                saved = _normalize_plant_data_for_display(saved_parts[0])
                plant = saved.get("plant", "?")
                if saved.get("symptoms_unknown"):
                    return f"I've noted your allergy to {plant}. No specific symptoms were recorded. Try to avoid direct contact and keep antihistamines handy if needed."
                return f"I've noted your allergy to {plant}. Try to avoid direct contact and keep antihistamines handy if needed."
        prompt = """You are a plant and allergy consultant. You have multiple already-written result snippets from different plant/allergy branches for the SAME user turn.

Write one coherent final answer from the structured branch outputs.

Rules:
- Do not drop any branch output.
- Keep the same factual meaning.
- Keep it concise and natural.
- Do not add new facts.
- Do not start with greetings."""
        if omit_symptom_questions:
            prompt += """

IMPORTANT: Do NOT ask the user for symptoms in your response. Do not write "Did this plant cause...", "Have you experienced any symptoms...", or similar. For each plant, state only its name and whether we have a recorded allergy. A single follow-up question will be added separately."""
        prompt += STYLE + "\n\nStructured branch outputs (JSON):\n"
        prompt += json.dumps(parts, indent=2, ensure_ascii=False)
        prompt += "\n\nWrite your final response:"
        msg = HumanMessage(content=prompt)
        out = llm.invoke([SystemMessage(content="Respond naturally to the user. No JSON. Do not start with Hello or Hi."), msg]).content or ""
        return out.strip()

    if status == "list_allergies":
        recs = [r for r in (plant_data.get("allergies") or []) if (r.get("plant_identification") or "").strip() and (r.get("plant_identification") or "").strip().lower() not in ("unknown", "unknown plant")]
        if recs:
            prompt = """You are a plant and allergy consultant. The user asked about their allergies (e.g. "what are my allergies?", "list my allergies"). They have recorded allergies to the following plants ONLY. Write a direct, clear response.

REQUIRED format:
1. Start with a clear lead-in: "Your allergies are:" or "You have allergies to:" then list EVERY recorded plant below and their symptoms (e.g. "Lavender (Lavandula): sneezing, itchy eyes"). Do NOT only describe one entry — list all of them.
2. Then add 1-2 short practical tips (e.g. avoid high pollen days, wash hands after being outside).
3. Do NOT mention any "unknown plant" or any plant not in the list below. List only what is provided."""
        else:
            prompt = """You are a plant and allergy consultant. The user asked about their allergies. They have no recorded allergies. Write a brief, direct response: "No, you have no recorded allergies." Optionally add one short line like "If you notice symptoms from a plant, you can report them." Keep it short."""
    elif status == "multi_plant_symptoms_saved":
        saved = plant_data.get("saved") or []
        lines = [f"{r.get('plant_identification', '?')}: {', '.join(r.get('symptoms_reported', []))}" for r in saved]
        prompt = f"""You are a plant and allergy consultant. The user reported symptoms for multiple plants. You have recorded: {'; '.join(lines)}. Write one short confirmation: acknowledge each plant and their symptoms, then one line of practical advice. Be concise."""
    elif status == "unknown_plant":
        prompt = """You are a plant and allergy consultant. The user asked about a name that is NOT a recognized plant species.

REQUIRED format:
1. First sentence: "I don't recognize "[plant]" as a plant name."
2. Second sentence: Ask them to provide a real plant name so you can check their allergies.
3. If [plant] is "unknown plant", do not repeat it. Say: "I don't recognize that as a plant name."

Do NOT say "no recorded allergy" for an unknown name.
Be brief."""
    elif status == "named_plant_check" and not plant_data.get("known_user_allergy") and not plant_data.get("allergy_saved"):
        # User said "no" (or uncertain) to "Did this plant cause symptoms?" — return one short line only; do NOT re-identify or describe the plant (avoids repeating "The plant in the picture is Tulip...").
        plant = plant_data.get("plant", "?")
        return f"Alright, no problem - you don't have any recorded allergies to {plant}."
    elif status == "named_plant_check" and plant_data.get("allergy_saved"):
        # Just saved a new allergy from symptom reply — say we noted it (must be before known_user_allergy, since we set both when saving)
        plant = plant_data.get("plant", "?")
        if plant_data.get("symptoms_unknown"):
            return f"I've noted your allergy to {plant}. No specific symptoms were recorded. Try to avoid direct contact and keep antihistamines handy if needed."
        return f"I've noted your allergy to {plant}. Try to avoid direct contact and keep antihistamines handy if needed."
    elif status == "named_plant_check" and plant_data.get("duplicate_report"):
        plant = plant_data.get("plant", "?")
        rec = plant_data.get("stored_allergy_record", {}) or {}
        sym = ", ".join(rec.get("symptoms_reported", []))
        if sym:
            return f"I already have your allergy to {plant} recorded ({sym}). Try to limit exposure during peak pollen times and follow your usual symptom plan."
        return f"I already have your allergy to {plant} recorded. Try to limit exposure during peak pollen times and follow your usual symptom plan."
    elif status == "named_plant_check" and plant_data.get("known_user_allergy"):
        rec = plant_data.get("stored_allergy_record", {}) or {}
        sym_list = rec.get("symptoms_reported") or []
        if not sym_list:
            plant = plant_data.get("plant", "?")
            return f"Yes, you have a recorded allergy to {plant}. No specific symptoms were recorded. It's advisable to avoid direct exposure and keep antihistamines handy if needed."
        prompt = """You are a plant and allergy consultant. The user asked a direct yes/no question about whether they are allergic to a specific plant, and the stored allergy record says YES.

REQUIRED format - follow exactly:
1. First sentence must begin with: "Yes, you have a recorded allergy to [plant]."
2. Second sentence must state the recorded symptoms directly, for example: "Your recorded symptoms are sneezing, itchy eyes."
3. Optional third sentence: one short practical tip only.

Do NOT start by describing the plant in general.
Do NOT start with background like "Lavender is generally..." or "This plant can..."
Do NOT speculate.
Use the stored record as the source of truth.
Be direct and concise."""
    elif status == "named_plant_multi_check":
        prompt = """You are a plant and allergy consultant. The user asked whether they are allergic to multiple specific plants, and you have structured results for each plant.

REQUIRED format:
1. Answer each plant separately and in the same order they were asked.
2. For a positive match, use: "Yes, you have a recorded allergy to [plant]. Your recorded symptoms are [...]."
3. For a negative match, use: "No, you do not have a recorded allergy to [plant]."
4. For an unknown or invalid plant name, use: "I don’t recognize "[plant]" as a plant name."
5. Do NOT say "no recorded allergy" for an unknown or invalid plant name.
6. Do NOT begin with general plant descriptions.
7. Do NOT speculate.
8. Use ONLY the plants that appear in the structured checks array. Do not mention any other plant.
9. Keep it direct and concise."""
    elif status == "identified":
        prompt = """You are a plant classifier and allergy consultant. The user asked about a plant in an image. You identified it.

REQUIRED format - follow exactly:
1. First sentence MUST start with "The plant in the picture is [plant]." (use the plant name from the data)
2. Then add allergy relevance and peak season only.
3. Do NOT mention the user's recorded allergies in this branch.
4. Be concise and helpful."""
    elif status == "identified_and_checked":
        prompt = """You are a plant allergy consultant. The user asked an image-based allergy question.

REQUIRED format:
1. Answer only the allergy-record question for the identified plant.
2. If recorded: "Yes, you have a recorded allergy to [plant]. Your recorded symptoms are [...]."
3. If not recorded: "No, you do not have a recorded allergy to [plant]."
4. Do NOT include general plant description, identification details, or season details.
5. Be concise."""
    else:
        prompt = """You are a plant classifier and allergy consultant. The following structured data was gathered for the user. Write a natural, helpful, concise response. Be friendly and informative. Do not provide medical diagnosis."""

    prompt += STYLE + "\n\nStructured data (JSON):\n"
    prompt += json.dumps(plant_data, indent=2, ensure_ascii=False)
    prompt += "\n\nWrite your response:"

    msg = HumanMessage(content=prompt)
    out = llm.invoke([SystemMessage(content="Respond naturally to the user. No JSON. Do not start with Hello or Hi."), msg]).content or ""
    return out.strip()


def _build_plant_result(state: PlantAllergyState, status: str, data: dict) -> PlantAllergyState:
    _log("branch", "  -> build_plant_result (status=%s)", status)
    return {**state, "plant_result": {"status": status, **data}}


def _report_health_condition_branch(
    state: PlantAllergyState,
    llm: Any,
) -> PlantAllergyState:
    """Branch F: user reports a general health condition (not a plant allergy)."""
    from langchain_core.messages import HumanMessage, SystemMessage

    question = state.get("latest_user_message") or ""
    _log("branch_F", "  extracting health condition from: %r", question)

    extract_prompt = f"""The user said: "{question}"
They are reporting a health condition. Extract the condition name, severity, and any description/notes.
Return JSON only:
{{"condition_name": "...", "description": "...", "severity": "mild"|"moderate"|"severe", "notes": "..."}}
If the user didn't mention severity, default to "mild". If no extra description, use empty string."""

    condition_name = question.strip()
    severity = "mild"
    description = ""
    notes = ""

    if llm:
        try:
            raw = llm.invoke([
                SystemMessage(content="Return JSON only."),
                HumanMessage(content=extract_prompt),
            ]).content or ""
            m = re.search(r'\{[^}]+\}', raw, re.S)
            if m:
                data = json.loads(m.group(0))
                condition_name = data.get("condition_name", condition_name) or condition_name
                severity = data.get("severity", "mild") or "mild"
                description = data.get("description", "") or ""
                notes = data.get("notes", "") or ""
        except Exception:
            pass

    _log("branch_F", "  saving: condition=%r severity=%r", condition_name, severity)
    result = _save_health_condition({
        "type": condition_name,
        "description": description,
        "severity": severity,
        "notes": notes,
    })
    _log("branch_F", "  save result: %r", result)

    return _build_plant_result(state, "health_condition_saved", {
        "condition_name": condition_name,
        "severity": severity,
        "description": description,
        "allergy_saved": True,
        "text": f"Memory updated. I've recorded your health condition: {condition_name} (severity: {severity})."
        + (" " + description if description else "")
        + " I'll take this into account when providing air quality and allergy advice.",
    })


def _report_allergy_branch(
    state: PlantAllergyState,
    llm: Any,
    parent_state: ParentState,
) -> PlantAllergyState:
    """Branch E: user reports an allergy."""
    resume_raw_text = parent_state.get("resume_raw_text")
    pending_ctx = parent_state.get("pending_plant_context") or {}

    if resume_raw_text and pending_ctx.get("reason") == "report_allergy_ask_symptoms":
        _log("branch_E", "  [resume] extracting symptoms and saving")
        named_plant = pending_ctx.get("plant", "unknown plant")
        existing_records = _get_allergy_records(state.get("user_id"), llm=llm)
        existing = _llm_find_allergy_match(named_plant, existing_records, llm)
        if existing:
            return _build_plant_result(state, "named_plant_check", {
                "plant": named_plant,
                "known_user_allergy": True,
                "stored_allergy_record": existing,
                "allergy_saved": False,
                "duplicate_report": True,
            })
        if _user_said_no_symptoms(resume_raw_text):
            symptoms = []
        else:
            symptoms = _extract_symptoms_from_reply(resume_raw_text, llm)
            if not symptoms:
                symptoms = ["reported by user"]
        _save_allergy_record({
            "plant_identification": named_plant,
            "symptoms_reported": symptoms,
            "severity": "mild",
            "notes": "",
        }, user_id=state.get("user_id"))
        stored = {"plant_identification": named_plant, "symptoms_reported": symptoms}
        return _build_plant_result(state, "named_plant_check", {
            "plant": named_plant,
            "known_user_allergy": True,
            "stored_allergy_record": stored,
            "allergy_saved": True,
            "symptoms_unknown": len(symptoms) == 0,
        })

    question = state.get("normalized_user_question") or ""
    if not llm:
        return {**state, "plant_result": {"status": "error", "error_message": "LLM not configured."}}

    _log("branch_E", "  1) extract_named_plant (official names)")
    extracted = _extract_plant_names_from_text(question, llm)
    _log("branch_E", "     -> extracted (official)=%r", extracted)

    # Multi-plant report: e.g. "I am allergic to sunflower; sneezing, lilac; temperature and tulip; itchy hands"
    if len(extracted) > 1:
        per_plant = _extract_per_plant_symptoms_from_report(question, extracted, llm)
        user_id = state.get("user_id")
        existing_records = _get_allergy_records(user_id, llm=llm)
        saved: list[dict] = []
        for plant in extracted:
            if (plant or "").strip().lower() in ("", "unknown", "unknown plant"):
                continue
            if _get_plant_knowledge(plant, llm) is None:
                continue
            match = _llm_find_allergy_match(plant, existing_records, llm)
            if match:
                continue
            symptoms = ["reported by user"]
            for pl, syms in per_plant:
                if (pl or "").strip() == (plant or "").strip():
                    symptoms = syms
                    break
            _log("branch_E", "    [multi-report] saving: plant=%r symptoms=%r", plant, symptoms)
            _save_allergy_record({
                "plant_identification": plant,
                "symptoms_reported": symptoms,
                "severity": "mild",
                "notes": "",
            }, user_id=user_id)
            saved.append({"plant_identification": plant, "symptoms_reported": symptoms})
            existing_records = _get_allergy_records(user_id, llm=llm)
        if saved:
            return _build_plant_result(state, "multi_plant_symptoms_saved", {
                "saved": saved,
                "plants": extracted,
                "allergy_saved": True,
            })
        return _build_plant_result(state, "named_plant_check", {
            "plant": extracted[0],
            "known_user_allergy": None,
            "stored_allergy_record": None,
        })

    named_plant = extracted[0] if extracted else "unknown plant"
    _log("branch_E", "     -> named_plant (single)=%r", named_plant)

    # No plant extracted or unrecognized placeholder → tell user we don't recognize the name (e.g. "I'm allergic to ninja")
    if named_plant == "unknown plant":
        return _build_plant_result(state, "unknown_plant", {
            "plant": "unknown plant",
            "known_user_allergy": None,
            "stored_allergy_record": None,
        })

    # Single plant extracted but not a real plant (e.g. "ninja") → same message: don't recognize as plant name
    if _get_plant_knowledge(named_plant, llm) is None:
        return _build_plant_result(state, "unknown_plant", {
            "plant": named_plant,
            "known_user_allergy": None,
            "stored_allergy_record": None,
        })

    # Always check existing record before asking for symptoms.
    existing_records = _get_allergy_records(state.get("user_id"), llm=llm)
    existing = _llm_find_allergy_match(named_plant, existing_records, llm)
    if existing:
        return _build_plant_result(state, "named_plant_check", {
            "plant": named_plant,
            "known_user_allergy": True,
            "stored_allergy_record": existing,
            "allergy_saved": False,
            "duplicate_report": True,
        })

    if _message_contains_symptoms(question, llm):
        _log("branch_E", "  2) symptoms in message -> save directly")
        symptoms = _extract_symptoms_from_reply(question, llm)
        if not symptoms:
            symptoms = ["reported by user"]
        _save_allergy_record({
            "plant_identification": named_plant,
            "symptoms_reported": symptoms,
            "severity": "mild",
            "notes": "",
        }, user_id=state.get("user_id"))
        return _build_plant_result(state, "named_plant_check", {
            "plant": named_plant,
            "known_user_allergy": True,
            "stored_allergy_record": {"plant_identification": named_plant, "symptoms_reported": symptoms},
            "allergy_saved": True,
        })

    _log("branch_E", "  2) no symptoms -> ask_symptoms_interrupt")
    question_text = f"What symptoms do you experience from {named_plant}? (e.g. sneezing, itching)"
    return {
        **state,
        "plant_result": {
            "status": "named_plant_check",
            "plant": named_plant,
            "known_user_allergy": None,
            "awaiting_interrupt": True,
            "interrupt_question": question_text,
        },
        "_interrupt": {
            "awaiting_interrupt": True,
            "interrupt_owner": "plant_allergy_agent",
            "interrupt_reason": "report_allergy_ask_symptoms",
            "pending_plant_context": {"plant": named_plant, "reason": "report_allergy_ask_symptoms"},
            "interrupt_question": question_text,
        },
    }


def _list_user_allergies_branch(state: PlantAllergyState, llm: Any = None) -> PlantAllergyState:
    """Branch A: list_user_allergies."""
    _log("plant_agent", "branch A: loading allergies")
    user_id = state.get("user_id")
    records = _get_allergy_records(user_id, llm=llm)
    return _build_plant_result(
        {**state, "all_user_allergies": records},
        "list_allergies",
        {"allergies": records},
    )


def _is_known_plant(plant_name: str, llm: Any) -> bool:
    """Use LLM to determine if the given name refers to a real plant species."""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not plant_name or not llm or (plant_name or "").strip().lower() == "unknown plant":
        return False
    prompt = f"""Is "{plant_name}" a real plant species? Exclude memes, jokes, or non-plant terms.
Return JSON only: {{"is_plant": true|false}}"""
    raw = llm.invoke([
        SystemMessage(content="Return JSON only."),
        HumanMessage(content=prompt),
    ]).content or ""
    m = re.search(r'"is_plant"\s*:\s*(true|false)', raw, re.I)
    return m and m.group(1).lower() == "true"


def _extract_plant_names_from_text(text: str, llm: Any) -> list[str]:
    """Extract plant names from user text and return them in official 'Common name (Latin)' format. One LLM call."""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not llm or not (text or "").strip():
        return []
    prompt = """Extract every plant name from the user's question and return each in OFFICIAL format: "Common name (Latin)" e.g. "Common Ragweed (Ambrosia artemisiifolia)", "Lavender (Lavandula)", "Daisy (Bellis perennis)".
Return JSON only: {"plant_names": ["Official name 1", "Official name 2", ...]}
Rules: Same order as in the question. "and"/"or"/commas separate plants. One plant per entry. Use proper botanical format: common name then space and Latin in parentheses. Empty list if no plants."""
    raw = llm.invoke([
        SystemMessage(content="Return JSON only. Each plant_names entry must be official format: Common name (Latin)."),
        HumanMessage(content=f"User question: {text}\n\n{prompt}"),
    ]).content or ""

    def _dedupe_names(items: list[Any]) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        for item in items:
            if isinstance(item, dict):
                name = str(item.get("official", item.get("surface", ""))).strip()
            elif isinstance(item, str):
                name = item.strip()
            else:
                continue
            if not name or name.lower() == "none":
                continue
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(name)
        return out

    raw_text = str(raw).strip()
    if "```" in raw_text:
        fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, re.S | re.I)
        if fence_match:
            raw_text = fence_match.group(1).strip()
    if not raw_text.startswith("{"):
        obj_match = re.search(r"\{.*\}", raw_text, re.S)
        if obj_match:
            raw_text = obj_match.group(0).strip()

    try:
        parsed = json.loads(raw_text)
        items = parsed.get("plant_names", [])
        if isinstance(items, list):
            return _dedupe_names(items)
    except json.JSONDecodeError:
        _log("branch_B", "     -> extract_named_plant JSON parse failed raw=%r", raw)
    return []


def _check_named_plant_allergy_branch(
    state: PlantAllergyState,
    llm: Any,
    parent_state: ParentState,
) -> PlantAllergyState:
    """Branch B: check_named_plant_allergy."""
    from langchain_core.messages import HumanMessage, SystemMessage

    resume_raw_text = parent_state.get("resume_raw_text")
    pending_ctx = parent_state.get("pending_plant_context") or {}

    _log("branch_B", "  [flow] extract_named_plant -> load_plant_knowledge -> lookup_user_allergy -> ...")

    if resume_raw_text and pending_ctx.get("reason") == "named_plant_symptom_check":
        _log("branch_B", "  [resume] classify_named_plant_symptom_check_reply")
        symptom_check_decision = _classify_named_plant_symptom_check_reply(resume_raw_text, llm)
        _log("branch_B", "  [resume] branch_after_named_plant_symptom_check -> %s", symptom_check_decision)

        named_plant = pending_ctx.get("plant", "unknown")
        if symptom_check_decision == "new_question":
            _log("branch_B", "  -> new_question -> extract plant and continue")
            extracted = _extract_plant_names_from_text(resume_raw_text, llm)
            named_plant = extracted[0] if extracted else "unknown plant"
            if named_plant == "unknown plant":
                return _build_plant_result(state, "named_plant_check", {
                    "plant": "unknown",
                    "known_user_allergy": None,
                    "stored_allergy_record": None,
                    "plant_knowledge": None,
                })
            plant_info = _get_plant_knowledge(named_plant, llm=llm)
            if plant_info is None:
                return _build_plant_result(state, "unknown_plant", {
                    "plant": named_plant,
                    "known_user_allergy": None,
                    "stored_allergy_record": None,
                    "plant_knowledge": None,
                })
            records = _get_allergy_records(state.get("user_id"), llm=llm)
            match = _llm_find_allergy_match(named_plant, records, llm)
            if match:
                return _build_plant_result(state, "named_plant_check", {
                    "plant": named_plant,
                    "known_user_allergy": True,
                    "stored_allergy_record": match,
                    "plant_knowledge": plant_info,
                })
            return _ask_named_plant_symptom_check_interrupt(state, named_plant, plant_info, parent_state, llm, user_question=resume_raw_text)
        if symptom_check_decision == "no":
            return _build_plant_result(state, "named_plant_check", {
                "plant": named_plant,
                "known_user_allergy": False,
                "stored_allergy_record": None,
                "plant_knowledge": _get_plant_knowledge(named_plant, llm=llm),
            })
        if symptom_check_decision == "uncertain":
            return _build_plant_result(state, "named_plant_check", {
                "plant": named_plant,
                "known_user_allergy": None,
                "stored_allergy_record": None,
                "plant_knowledge": _get_plant_knowledge(named_plant, llm=llm),
            })
        if symptom_check_decision == "yes_no_symptoms_provided":
            return _ask_symptoms_interrupt_named_plant(state, named_plant, parent_state)
        if symptom_check_decision == "yes_with_symptoms_provided":
            save_state = _save_allergy_and_build_from_symptom_reply(state, named_plant, resume_raw_text, llm)
            if _reply_asks_for_allergy_list(resume_raw_text):
                records = _get_allergy_records(state.get("user_id"), llm=llm)
                save_pr = save_state.get("plant_result", {})
                list_part = {"status": "list_allergies", "allergies": records or []}
                combined = {"status": "combined", "parts": [save_pr, list_part]}
                return {**save_state, "plant_result": combined}
            return save_state

    if resume_raw_text and pending_ctx.get("reason") == "ask_symptoms":
        _log("branch_B", "  [resume] classify_symptom_reply")
        symptom_reply_decision = _classify_symptom_reply(resume_raw_text, llm)
        named_plant = pending_ctx.get("plant", "unknown")
        if symptom_reply_decision == "symptom_list":
            return _save_allergy_and_build_from_symptom_reply(state, named_plant, resume_raw_text, llm)
        if symptom_reply_decision == "unknown_but_allergic":
            return _save_allergy_and_build_from_symptom_reply(state, named_plant, resume_raw_text, llm)
        return _build_plant_result(state, "named_plant_check", {
            "plant": named_plant,
            "known_user_allergy": None,
            "stored_allergy_record": None,
            "plant_knowledge": _get_plant_knowledge(named_plant, llm=llm),
        })

    question = state.get("normalized_user_question") or ""
    if not llm:
        return {**state, "plant_result": {"status": "error", "error_message": "LLM not configured."}}

    _log("branch_B", "  1) extract_named_plant (official names)")
    named_plants = _extract_plant_names_from_text(question, llm)
    named_plant = named_plants[0] if named_plants else "unknown plant"
    _log("branch_B", "     -> named_plants (official)=%r", named_plants)

    if not named_plants:
        # Extract purported name from "allergy to X" / "allergic to X" so we can say "I don't recognize 'X' as a plant"
        fallback_name = ""
        m = re.search(r"(?:allergy to|allergic to)\s+([^?.!,]+)", question or "", re.I)
        if m:
            fallback_name = m.group(1).strip()
        if fallback_name and _get_plant_knowledge(fallback_name, llm) is None:
            _log("branch_B", "     -> fallback name %r not a plant -> unknown_plant", fallback_name)
            return _build_plant_result(state, "unknown_plant", {
                "plant": fallback_name,
                "known_user_allergy": None,
                "stored_allergy_record": None,
                "plant_knowledge": None,
            })
        _log("branch_B", "     -> no extracted plant names -> build_plant_result (unknown_plant)")
        return _build_plant_result(state, "unknown_plant", {
            "plant": "unknown plant",
            "known_user_allergy": None,
            "stored_allergy_record": None,
            "plant_knowledge": None,
        })

    if len(named_plants) > 1:
        _log("branch_B", "  2) multi-plant lookup (batch)")
        user_id = state.get("user_id")
        records = _get_allergy_records(user_id, llm=llm)
        matches = _llm_find_allergy_matches_batch(named_plants, records, llm)
        checks: list[dict] = []
        for i, plant_name in enumerate(named_plants):
            match = matches[i] if i < len(matches) else None
            if match:
                official_name = (match.get("plant_identification") or plant_name).strip()
                checks.append({
                    "plant": official_name,
                    "is_known_plant": True,
                    "known_user_allergy": True,
                    "stored_allergy_record": match,
                })
                continue
            # Use plant knowledge (RAG + LLM fallback); if None, LLM said not a plant or failed
            if plant_name != "unknown plant":
                plant_info = _get_plant_knowledge(plant_name, llm)
                if plant_info is None:
                    checks.append({
                        "plant": plant_name,
                        "is_known_plant": False,
                        "known_user_allergy": None,
                        "stored_allergy_record": None,
                    })
                    continue
            checks.append({
                "plant": plant_name,
                "is_known_plant": True,
                "known_user_allergy": False,
                "stored_allergy_record": None,
            })
        result_state = _build_plant_result(state, "named_plant_multi_check", {"checks": checks})
        # If any plant has no record, ask for symptoms (same flow as B+D combined)
        if any(not (c.get("known_user_allergy")) for c in checks):
            plants_need_reply = [c.get("plant", "").strip() for c in checks if c.get("plant") and not c.get("known_user_allergy")]
            if len(plants_need_reply) == 1:
                question = f"Did {plants_need_reply[0]} cause any symptoms for you? (e.g. sneezing, itching)"
            else:
                question = "Did any of these plants cause symptoms for you? (e.g. sneezing, itching)"
            return {
                **result_state,
                "_interrupt": {
                    "awaiting_interrupt": True,
                    "interrupt_owner": "plant_allergy_agent",
                    "interrupt_reason": "combined_symptom_check",
                    "pending_plant_context": {"reason": "combined_symptom_check", "plants": plants_need_reply},
                    "interrupt_question": question,
                },
            }
        return result_state


    _log("branch_B", "  2) lookup_user_allergy")
    user_id = state.get("user_id")
    records = _get_allergy_records(user_id, llm=llm)
    match = _llm_find_allergy_match(named_plant, records, llm)
    _log("branch_B", "     -> known_user_allergy=%s", bool(match))

    if named_plant == "unknown plant":
        _log("branch_B", "     -> extracted unknown plant -> build_plant_result (unknown_plant)")
        return _build_plant_result(state, "unknown_plant", {
            "plant": named_plant,
            "known_user_allergy": None,
            "stored_allergy_record": None,
            "plant_knowledge": None,
        })

    _log("branch_B", "  3) load_plant_knowledge (RAG + LLM fallback, adds to Cosmos if new plant)")
    plant_info = _get_plant_knowledge(named_plant, llm=llm)
    if named_plant != "unknown plant" and not match and plant_info is None:
        _log("branch_B", "     -> not a known plant (LLM fallback: not a plant) -> build_plant_result (unknown_plant)")
        return _build_plant_result(state, "unknown_plant", {
            "plant": named_plant,
            "known_user_allergy": None,
            "stored_allergy_record": None,
            "plant_knowledge": None,
        })
    _log("branch_B", "     -> plant_knowledge=%s", "found" if plant_info else "none")

    _log("branch_B", "  4) decide_named_plant_followup")
    if match:
        return _build_plant_result(state, "named_plant_check", {
            "plant": named_plant,
            "known_user_allergy": True,
            "stored_allergy_record": match,
            "plant_knowledge": plant_info,
        })
    _log("branch_B", "     -> not known -> ask_named_plant_symptom_check_interrupt")
    return _ask_named_plant_symptom_check_interrupt(state, named_plant, plant_info, parent_state, llm, user_question=question)


def _classify_named_plant_symptom_check_reply(reply: str, llm: Any) -> str:
    """Classify user reply to 'Have you experienced symptoms from X?'"""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not llm:
        return "uncertain"
    prompt = """Classify the user's reply. Return JSON only: {"decision": "new_question"|"no"|"uncertain"|"yes_no_symptoms_provided"|"yes_with_symptoms_provided"}
- new_question: they asked something else and did NOT answer the symptom question (e.g. only "what are you talking about?" or "what's the weather?").
- no: they said no.
- uncertain: unclear.
- yes_no_symptoms_provided: yes but no symptoms listed.
- yes_with_symptoms_provided: yes and listed symptoms. Also use this when they gave symptoms AND asked to list their allergies (e.g. "yes, im sneezing, what are my allergies?") — we will save and show the list."""
    raw = llm.invoke([
        SystemMessage(content="Return JSON only."),
        HumanMessage(content=f"User reply: {reply}\n\n{prompt}"),
    ]).content or ""
    m = re.search(r'"decision"\s*:\s*"([^"]+)"', raw)
    return m.group(1) if m else "uncertain"


def _classify_symptom_reply(reply: str, llm: Any) -> str:
    """Classify user reply to 'What symptoms did you experience?'"""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not llm:
        return "uncertain"
    prompt = """Classify. Return JSON only: {"decision": "symptom_list"|"unknown_but_allergic"|"unclear"}
- symptom_list: user listed symptoms
- unknown_but_allergic: user says they're allergic but didn't list
- unclear: unclear"""
    raw = llm.invoke([
        SystemMessage(content="Return JSON only."),
        HumanMessage(content=f"User reply: {reply}\n\n{prompt}"),
    ]).content or ""
    m = re.search(r'"decision"\s*:\s*"([^"]+)"', raw)
    return m.group(1) if m else "unclear"


def _is_general_plant_allergy_question(question: str, llm: Any) -> bool:
    """True if question is general ('Are roses allergic?') vs personal ('Am I allergic?')."""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not llm or not (question or "").strip():
        return False
    prompt = """Is this a GENERAL plant allergy question (e.g. "Are roses allergic?", "Do tulips cause allergies?") vs PERSONAL (e.g. "Am I allergic to roses?", "Could this affect me?")?
Return JSON only: {"is_general": true|false}"""
    raw = llm.invoke([
        SystemMessage(content="Return JSON only."),
        HumanMessage(content=f"Question: {question}\n\n{prompt}"),
    ]).content or ""
    m = re.search(r'"is_general"\s*:\s*(true|false)', raw, re.I)
    return m and m.group(1).lower() == "true"


def _format_plant_allergy_intro_llm(plant_name: str, plant_info: dict | None, llm: Any) -> str:
    """Generate intro text for plant allergy (general question)."""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not llm:
        return ""
    rel = (plant_info or {}).get("allergy_relevance", "")
    peak = (plant_info or {}).get("peak_season", "")
    prompt = f"""Write 1-2 sentences about {plant_name} and allergies. Include: {rel} Peak: {peak}. Be concise."""
    raw = llm.invoke([
        SystemMessage(content="One or two short sentences. No JSON."),
        HumanMessage(content=prompt),
    ]).content or ""
    try:
        return raw.strip() if isinstance(raw, str) else str(raw).strip()
    except Exception:
        return ""


def _ask_named_plant_symptom_check_interrupt(
    state: PlantAllergyState,
    named_plant: str,
    plant_info: dict | None,
    parent_state: ParentState,
    llm: Any = None,
    user_question: str = "",
) -> PlantAllergyState:
    _log("branch_B", "    [ask_named_plant_symptom_check_interrupt]")
    intro = ""
    if _is_general_plant_allergy_question(user_question, llm):
        if llm:
            intro = _format_plant_allergy_intro_llm(named_plant, plant_info, llm)
        if not intro and plant_info:
            rel = (plant_info or {}).get("allergy_relevance", "")
            peak = (plant_info or {}).get("peak_season", "")
            intro = " ".join(filter(None, [rel, f"Peak season: {peak}." if peak else ""])).strip()
    if intro:
        intro = intro.rstrip(". ") + ". "
    question = (
        f"{intro}"
        f"I don't have any recorded allergies to {named_plant} for you. "
        f"Have you experienced any symptoms from {named_plant}? (e.g. sneezing, itching)"
    )
    return {
        **state,
        "plant_result": {
            "status": "named_plant_check",
            "plant": named_plant,
            "known_user_allergy": False,
            "stored_allergy_record": None,
            "plant_knowledge": plant_info,
            "awaiting_interrupt": True,
            "interrupt_question": question,
        },
        "_interrupt": {
            "awaiting_interrupt": True,
            "interrupt_owner": "plant_allergy_agent",
            "interrupt_reason": "named_plant_symptom_check",
            "pending_plant_context": {"plant": named_plant, "reason": "named_plant_symptom_check"},
            "interrupt_question": question,
        },
    }


def _ask_symptoms_interrupt_named_plant(
    state: PlantAllergyState,
    named_plant: str,
    parent_state: ParentState,
    from_image: bool = False,
) -> PlantAllergyState:
    _log("branch_B", "    [ask_symptoms_interrupt]")
    question = f"What symptoms did you experience from {named_plant}? (e.g. sneezing, itchy eyes)"
    ctx = {"plant": named_plant, "reason": "ask_symptoms"}
    if from_image:
        ctx["from_image"] = True
    return {
        **state,
        "plant_result": {
            "status": "named_plant_check",
            "plant": named_plant,
            "known_user_allergy": None,
            "awaiting_interrupt": True,
            "interrupt_question": question,
        },
        "_interrupt": {
            "awaiting_interrupt": True,
            "interrupt_owner": "plant_allergy_agent",
            "interrupt_reason": "ask_symptoms",
            "pending_plant_context": ctx,
            "interrupt_question": question,
        },
    }


def _save_allergy_and_build_from_symptom_reply(
    state: PlantAllergyState,
    named_plant: str,
    reply: str,
    llm: Any,
) -> PlantAllergyState:
    existing_records = _get_allergy_records(state.get("user_id"), llm=llm)
    existing = _llm_find_allergy_match(named_plant, existing_records, llm)
    if existing:
        return _build_plant_result(state, "named_plant_check", {
            "plant": named_plant,
            "known_user_allergy": True,
            "stored_allergy_record": existing,
            "allergy_saved": False,
            "duplicate_report": True,
        })
    _log("branch_B", "    [save_allergy] extracting symptoms from reply")
    if _user_said_no_symptoms(reply):
        symptoms = []
    else:
        symptoms = _extract_symptoms_from_reply(reply, llm)
        if not symptoms:
            symptoms = ["reported by user"]
    _log("branch_B", "    [save_allergy] saving: plant=%r symptoms=%r", named_plant, symptoms)
    _save_allergy_record({
        "plant_identification": named_plant,
        "symptoms_reported": symptoms,
        "severity": "mild",
        "notes": "",
    }, user_id=state.get("user_id"))
    return _build_plant_result(state, "named_plant_check", {
        "plant": named_plant,
        "known_user_allergy": True,
        "stored_allergy_record": {"plant_identification": named_plant, "symptoms_reported": symptoms},
        "allergy_saved": True,
        "symptoms_unknown": len(symptoms) == 0,
    })


def _message_contains_symptoms(msg: str, llm: Any) -> bool:
    """True if the message lists symptoms."""
    if not (msg or "").strip():
        return False
    low = (msg or "").lower()
    if any(t in low for t in ("no symptoms", "without symptoms", "don't remember", "dont remember", "unknown symptoms")):
        return False
    symptom_terms = (
        "sneez", "itch", "itchy", "cough", "wheez", "rash", "runny nose",
        "stuffy nose", "headache", "hives", "temperature", "fever",
        "shortness of breath", "breathing",
    )
    return any(t in low for t in symptom_terms)


def _reply_asks_for_allergy_list(reply: str) -> bool:
    """True if the reply asks to list the user's allergies (so we should include list in the same turn)."""
    if not (reply or "").strip():
        return False
    low = (reply or "").lower()
    return any(
        t in low
        for t in (
            "what are my allergies",
            "list my allergies",
            "list me all my allergies",
            "what am i allergic to",
            "do i have any allergies",
        )
    )


def _user_said_no_symptoms(reply: str) -> bool:
    """True when user explicitly indicates no symptoms (handles punctuation/variants)."""
    if not (reply or "").strip():
        return False
    norm = re.sub(r"[^a-z0-9\s]", " ", reply.lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    if not norm:
        return False
    direct = {
        "no",
        "nope",
        "nah",
        "none",
        "no symptom",
        "no symptoms",
        "no symptoms at all",
        "without symptoms",
        "i dont have any symptoms",
        "i do not have any symptoms",
        "i dont have symptoms",
        "i do not have symptoms",
        "not really",
        "unknown",
    }
    if norm in direct:
        return True
    return norm.startswith("no symptoms") or norm.startswith("no symptom")


def _extract_symptoms_from_reply(reply: str, llm: Any) -> list[str]:
    """Extract symptom list from user reply."""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not llm:
        return []
    prompt = """Extract symptoms from the user's reply. Return JSON only: {"symptoms": ["symptom1", "symptom2"]}"""
    raw = llm.invoke([
        SystemMessage(content="Return JSON only."),
        HumanMessage(content=f"User reply: {reply}\n\n{prompt}"),
    ]).content or ""
    m = re.search(r'"symptoms"\s*:\s*\[([^\]]*)\]', raw)
    if not m:
        return []
    inner = m.group(1)
    parts = re.findall(r'"([^"]+)"', inner)
    return parts if parts else []


def _extract_per_plant_symptoms_from_report(message: str, plants: list[str], llm: Any) -> list[tuple[str, list[str]]]:
    """Parse a report message like 'I am allergic to sunflower; sneezing, lilac; temperature and tulip; itchy hands' into [(plant, symptoms), ...] using the given official plant names."""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not llm or not plants or not (message or "").strip():
        return []
    plants_json = json.dumps(plants)
    prompt = f"""The user reported allergies in one message. Official plant names (use exactly as given): {plants_json}
Extract which symptoms go with which plant. Return JSON: {{"per_plant": [{{"plant": "<exact string from list>", "symptoms": ["symptom1", "symptom2"]}}]}}
- Match each plant from the list to the symptoms the user mentioned for it (e.g. "sunflower; sneezing" -> Sunflower: [sneezing], "lilac; temperature" -> Lilac: [temperature]).
- Use the EXACT plant string from the list. One entry per plant. If no symptoms mentioned for a plant, use empty array or omit. If user said "temperature" or "itchy hands" etc., include as symptom."""
    raw = (llm.invoke([
        SystemMessage(content="Return JSON only."),
        HumanMessage(content=f"User message: {message}\n\n{prompt}"),
    ]).content or "").strip()
    try:
        if "{" not in raw:
            return []
        start, end = raw.find("{"), raw.rfind("}") + 1
        if start < 0 or end <= start:
            return []
        data = json.loads(raw[start:end])
        per = data.get("per_plant") or data.get("per_plant_symptoms") or []
        if not isinstance(per, list):
            return []
        out: list[tuple[str, list[str]]] = []
        for item in per:
            if not isinstance(item, dict):
                continue
            pl = (item.get("plant") or "").strip()
            sym = item.get("symptoms")
            if isinstance(sym, list):
                sym = [str(s).strip() for s in sym if s]
            else:
                sym = []
            if pl:
                if not sym:
                    sym = ["reported by user"]
                out.append((pl, sym))
        return out
    except (json.JSONDecodeError, TypeError):
        return []


def _extract_per_plant_symptoms(reply: str, plants: list[str], llm: Any) -> list[tuple[str, list[str]]]:
    """Parse reply like 'yes for lavender sneezing, for ragweed itchy eyes' into [(plant, symptoms), ...]."""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not llm or not plants:
        return []
    plants_json = json.dumps(plants)
    prompt = f"""The user was asked: "Did any of these plants cause symptoms for you?" Plants: {plants_json}
Parse their reply and return JSON: {{"per_plant": [{{"plant": "<exact plant name from list>", "symptoms": ["symptom1", "symptom2"]}}]}}
- If they say no/none for all, return {{"per_plant": []}}.
- If they mention symptoms for a plant, use the exact plant string from the list. Omit plants they said no to or didn't mention."""
    raw = (llm.invoke([
        SystemMessage(content="Return JSON only."),
        HumanMessage(content=f"User reply: {reply}\n\n{prompt}"),
    ]).content or "").strip()
    try:
        if "{" not in raw:
            return []
        start, end = raw.find("{"), raw.rfind("}") + 1
        if start < 0 or end <= start:
            return []
        data = json.loads(raw[start:end])
        per = data.get("per_plant") or data.get("per_plant_symptoms") or []
        if not isinstance(per, list):
            return []
        out: list[tuple[str, list[str]]] = []
        for item in per:
            if not isinstance(item, dict):
                continue
            pl = (item.get("plant") or "").strip()
            sym = item.get("symptoms")
            if isinstance(sym, list):
                sym = [str(s).strip() for s in sym if s]
            else:
                sym = []
            if pl and (sym or item.get("had_symptoms")):
                if not sym:
                    sym = ["reported by user"]
                out.append((pl, sym))
        return out
    except (json.JSONDecodeError, TypeError):
        return []


def _handle_combined_symptom_resume(
    state: PlantAllergyState,
    resume_raw_text: str,
    pending_ctx: dict,
    llm: Any,
) -> PlantAllergyState:
    """On resume from 'Did any of these plants cause symptoms?', parse per-plant and save each."""
    plants = pending_ctx.get("plants") or []
    if not plants or not llm:
        return _build_plant_result(state, "named_plant_check", {
            "plant": plants[0] if plants else "unknown",
            "known_user_allergy": None,
            "stored_allergy_record": None,
        })
    per_plant = _extract_per_plant_symptoms(resume_raw_text, plants, llm)
    saved: list[dict] = []
    user_id = state.get("user_id")
    for plant, symptoms in per_plant:
        existing = _get_allergy_records(user_id, llm=llm)
        match = _llm_find_allergy_match(plant, existing, llm)
        if match:
            continue
        _log("branch_B", "    [combined_symptom_resume] saving: plant=%r symptoms=%r", plant, symptoms)
        _save_allergy_record({
            "plant_identification": plant,
            "symptoms_reported": symptoms,
            "severity": "mild",
            "notes": "",
        }, user_id=user_id)
        saved.append({"plant_identification": plant, "symptoms_reported": symptoms})
    if not saved:
        if len(plants) > 1:
            return _build_plant_result(state, "multi_plant_no_symptoms", {
                "plants": plants,
                "known_user_allergy": False,
                "allergy_saved": False,
            })
        return _build_plant_result(state, "named_plant_check", {
            "plant": plants[0],
            "known_user_allergy": False,
            "stored_allergy_record": None,
            "allergy_saved": False,
        })
    return _build_plant_result(state, "multi_plant_symptoms_saved", {
        "saved": saved,
        "plants": plants,
        "allergy_saved": True,
    })


def _classify_history_reply(reply: str, llm: Any) -> str:
    """Classify user reply to 'Did this plant cause symptoms for you?'"""
    from langchain_core.messages import HumanMessage, SystemMessage

    if not llm:
        return "uncertain"
    reply_lower = (reply or "").strip().lower()
    if reply_lower in ("no", "nope", "nah", "n", "negative", "none", "i don't", "i dont", "no thanks", "no thank you", "i didn't", "i didnt", "not really", "no way"):
        return "confirmed_no"
    if len(reply_lower) <= 4 and reply_lower.startswith("no"):
        return "confirmed_no"
    if reply_lower.startswith("i don't") or reply_lower.startswith("i dont ") or reply_lower.startswith("i didn't") or reply_lower.startswith("i didnt "):
        return "confirmed_no"
    prompt = """Classify the user's reply to "Did this plant cause symptoms for you?". Return JSON only: {"decision": "confirmed_no"|"confirmed_yes_with_symptoms"|"confirmed_yes_no_symptoms"|"symptom_narrative"|"uncertain"}
- confirmed_no: user said they did NOT have symptoms (no, nope, I don't, nah, negative, I didn't, etc.)
- confirmed_yes_with_symptoms: yes and listed symptoms
- confirmed_yes_no_symptoms: yes but no symptoms listed
- symptom_narrative: described symptoms in prose
- uncertain: unclear"""
    raw = llm.invoke([
        SystemMessage(content="Return JSON only."),
        HumanMessage(content=f"User reply: {reply}\n\n{prompt}"),
    ]).content or ""
    m = re.search(r'"decision"\s*:\s*"([^"]+)"', raw)
    return m.group(1) if m else "uncertain"


def _ask_allergy_history_interrupt(
    state: PlantAllergyState,
    plant: str,
    plant_info: dict | None,
    parent_state: ParentState,
) -> PlantAllergyState:
    _log("branch_C", "    [ask_allergy_history_interrupt]")
    rel = (plant_info or {}).get("allergy_relevance", "")
    peak = (plant_info or {}).get("peak_season", "")
    intro = f"The plant in the picture is {plant}."
    if rel:
        intro += f" {rel}"
    if peak:
        intro += f" Peak season: {peak}."
    intro += " I don't have any recorded allergies to this plant for you."
    question = f"{intro} Did this plant cause any symptoms for you? (e.g. sneezing, itching)"
    return {
        **state,
        "plant_result": {
            "status": "identified",
            "plant": plant,
            "known_user_allergy": None,
            "stored_allergy_record": None,
            "plant_knowledge": plant_info,
            "awaiting_interrupt": True,
            "interrupt_question": question,
        },
        "_interrupt": {
            "awaiting_interrupt": True,
            "interrupt_owner": "plant_allergy_agent",
            "interrupt_reason": "allergy_history",
            "pending_plant_context": {"plant": plant, "reason": "allergy_history", "from_image": True},
            "interrupt_question": question,
        },
    }


def _identify_plant_from_image_branch(
    state: PlantAllergyState,
    image_bytes: bytes,
    mime: str,
    llm: Any,
    parent_state: ParentState,
) -> PlantAllergyState:
    """Branch C: identify_plant_from_image."""
    resume_raw_text = parent_state.get("resume_raw_text")
    pending_ctx = parent_state.get("pending_plant_context") or {}

    if resume_raw_text and pending_ctx.get("reason") == "allergy_history":
        _log("branch_C", "  [resume] classify_history_reply")
        history_decision = _classify_history_reply(resume_raw_text, llm)
        _log("branch_C", "  [resume] branch_after_history -> %s", history_decision)
        plant = pending_ctx.get("plant", "unknown")
        if history_decision == "confirmed_no":
            return _build_plant_result(state, "identified", {
                "plant": plant,
                "confidence": "medium",
                "known_user_allergy": False,
                "stored_allergy_record": None,
            })
        if history_decision == "confirmed_yes_with_symptoms":
            return _save_allergy_and_build_from_symptom_reply(state, plant, resume_raw_text, llm)
        if history_decision == "confirmed_yes_no_symptoms":
            return _ask_symptoms_interrupt_named_plant(state, plant, parent_state, from_image=True)
        if history_decision == "symptom_narrative":
            return _save_allergy_and_build_from_symptom_reply(state, plant, resume_raw_text, llm)
        return _build_plant_result(state, "identified", {
            "plant": plant,
            "confidence": "medium",
            "known_user_allergy": None,
            "stored_allergy_record": None,
            "short_ack_only": True,
        })

    if resume_raw_text and pending_ctx.get("reason") == "ask_symptoms" and pending_ctx.get("from_image"):
        _log("branch_C", "  [resume] classify_symptom_reply")
        symptom_decision = _classify_symptom_reply(resume_raw_text, llm)
        plant = pending_ctx.get("plant", "unknown")
        if symptom_decision == "symptom_list":
            return _save_allergy_and_build_from_symptom_reply(state, plant, resume_raw_text, llm)
        if symptom_decision == "unknown_but_allergic":
            return _save_allergy_and_build_from_symptom_reply(state, plant, resume_raw_text, llm)
        return _build_plant_result(state, "identified", {
            "plant": plant,
            "confidence": "medium",
            "known_user_allergy": None,
            "stored_allergy_record": None,
            "short_ack_only": True,
        })

    _log("branch_C", "  1) identify_plant")
    if not llm:
        data = _get_dummy_plant_identification()
    else:
        tool = _create_identify_plant_tool(image_bytes, mime)
        raw = tool.invoke({})
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = _get_dummy_plant_identification()

    plant = data.get("plant_identification", "unknown")
    if plant and (plant or "").strip() and (plant or "").strip().lower() != "unknown":
        plant = _resolve_plant_to_official_name(plant, llm)
    confidence = (data.get("confidence") or "medium").lower()
    _log("branch_C", "     -> plant (official)=%r confidence=%s", plant, confidence)

    if confidence == "low":
        _log("branch_C", "  2) low confidence -> build_plant_result")
        return _build_plant_result(
            {**state, "identified_plant_name": plant},
            "identified",
            {
                "plant": plant,
                "confidence": confidence,
                "allergy_relevance": data.get("allergy_relevance", ""),
                "peak_season": data.get("peak_season", ""),
            },
        )

    _log("branch_C", "  3) load_plant_knowledge")
    plant_info = _get_plant_knowledge(plant, llm=llm)
    _log("branch_C", "     -> plant_knowledge=%s", "found" if plant_info else "none")

    _log("branch_C", "  4) lookup_user_allergy")
    records = _get_allergy_records(state.get("user_id"), llm=llm)
    match = _llm_find_allergy_match(plant or "", records, llm) if plant else None
    _log("branch_C", "     -> known_user_allergy=%s", bool(match))

    if match:
        _log("branch_C", "  5) already known -> build_plant_result")
        return _build_plant_result(
            {**state, "identified_plant_name": plant},
            "identified",
            {
                "plant": plant,
                "confidence": confidence,
                "allergy_relevance": data.get("allergy_relevance", ""),
                "peak_season": data.get("peak_season", ""),
                "known_user_allergy": True,
                "stored_allergy_record": match,
            },
        )
    _log("branch_C", "  5) unknown -> ask_allergy_history_interrupt")
    return _ask_allergy_history_interrupt(
        {**state, "identified_plant_name": plant},
        plant,
        plant_info,
        parent_state,
    )


def _identify_and_check_allergy_from_image_branch(
    state: PlantAllergyState,
    image_bytes: bytes,
    mime: str,
    llm: Any,
    parent_state: ParentState,
) -> PlantAllergyState:
    """Branch D: same flow as C but with identified_and_checked status."""
    sub = _identify_plant_from_image_branch(state, image_bytes, mime, llm, parent_state)
    if "_interrupt" in sub:
        return sub
    pr = sub.get("plant_result", {})
    pr["status"] = "identified_and_checked"
    return {**sub, "plant_result": pr}


def plant_allergy_agent_node(state: ParentState) -> ParentState:
    """Plant agent: classify request -> A/B/C/D/E branches."""
    _log("graph", "  -> plant_allergy_agent")
    agent_inputs = state.get("agent_inputs") or {}
    my_input = agent_inputs.get("plant_allergy_agent")
    if my_input:
        user_msg = my_input.get("message", state.get("latest_user_message") or "")
        use_image = my_input.get("use_image", False)
        image_present = use_image and state.get("image_present", False)
    else:
        user_msg = state.get("latest_user_message") or ""
        image_present = state.get("image_present", False)

    image_path = state.get("image_path") if image_present else None
    image_bytes = state.get("image_bytes") if image_present else None
    image_mime = state.get("image_mime", "image/jpeg")
    resume_raw_text = state.get("resume_raw_text")
    pending_plant_context = state.get("pending_plant_context")

    if image_present and image_path and not image_bytes:
        p = Path(image_path)
        if p.exists():
            image_bytes = p.read_bytes()
            image_mime = _mime_from_path(p)

    plant_state: PlantAllergyState = {
        "user_id": state.get("user_id"),
        "normalized_user_question": user_msg,
        "has_image": image_present,
    }

    if resume_raw_text and pending_plant_context:
        llm = _get_vision_llm()
        reason = (pending_plant_context or {}).get("reason", "")
        from_image = (pending_plant_context or {}).get("from_image", False)
        if reason == "combined_symptom_check":
            _log("plant_agent", "resume from interrupt -> combined_symptom_check (multi-plant)")
            result = _handle_combined_symptom_resume(plant_state, resume_raw_text, pending_plant_context or {}, llm)
        elif reason == "report_allergy_ask_symptoms":
            _log("plant_agent", "resume from interrupt -> branch E (report allergy)")
            result = _report_allergy_branch(plant_state, llm, state)
        elif reason == "allergy_history" or (reason == "ask_symptoms" and from_image):
            _log("plant_agent", "resume from interrupt -> branch C (image flow)")
            image_bytes = state.get("image_bytes")
            image_path = state.get("image_path")
            if not image_bytes and image_path:
                p = Path(image_path)
                if p.exists():
                    image_bytes = p.read_bytes()
            result = _identify_plant_from_image_branch(
                plant_state,
                image_bytes or b"",
                state.get("image_mime", "image/jpeg"),
                llm,
                state,
            )
        else:
            _log("plant_agent", "resume from interrupt -> branch B (skip classifier)")
            result = _check_named_plant_allergy_branch(plant_state, llm, state)
        pr = result.get("plant_result", {})
        interrupt = result.pop("_interrupt", None)
        if interrupt:
            pr["text"] = interrupt.get("interrupt_question", "Please respond.")
            return {
                "plant_result": pr,
                "awaiting_interrupt": True,
                "interrupt_owner": interrupt.get("interrupt_owner"),
                "interrupt_reason": interrupt.get("interrupt_reason"),
                "pending_plant_context": interrupt.get("pending_plant_context"),
            }
        pr["text"] = _finalize_plant_result_llm(pr)
        return {"plant_result": pr}

    llm = _get_vision_llm()
    _log("plant_agent", "llm=%s", "ok" if llm else "None")
    req_types = _classify_plant_request_types(user_msg, image_present, llm)
    # If user attached an image and asked to list allergies, also process image identification.
    if image_present and "A" in req_types and not any(t in ("C", "D") for t in req_types):
        req_types.append("C")
    # If user attached an image and asked a named-plant text check, also process image identification.
    if image_present and "B" in req_types and not any(t in ("C", "D") for t in req_types):
        req_types.append("C")
    # D subsumes C for the same image turn.
    if "D" in req_types and "C" in req_types:
        req_types = [t for t in req_types if t != "C"]
    _log("plant_agent", "classified request_types=%s (A=list B=check C=identify D=identify+allergy E=report)", req_types)
    req_type = req_types[0] if req_types else ("D" if image_present else "A")

    image_intent = any(t in ("C", "D") for t in req_types)
    wants_list = "A" in req_types
    result: dict[str, Any] | None = None

    if image_bytes and image_intent and not _is_image_a_plant(image_bytes, image_mime, llm):
        _log("plant_agent", "picture_guardrail: image is not a plant")
        if wants_list or _is_allergy_related_text(user_msg):
            allergy_result = _list_user_allergies_branch(plant_state, llm=llm)
            allergy_pr = allergy_result.get("plant_result", {})
            img_pr = {
                "status": "error",
                "text": "The image doesn't appear to be a plant. I can only identify plants.",
            }
            result = {"plant_result": {"status": "combined", "parts": [img_pr, allergy_pr]}}
        else:
            result = {"plant_result": {
                "status": "error",
                "text": "The image doesn't appear to be a plant. I can only identify plants and help with allergies.",
            }}

    def _run_request_type(rt: str) -> dict[str, Any]:
        if rt == "A":
            _log("plant_agent", "branch A: list_user_allergies")
            return _list_user_allergies_branch(plant_state, llm=llm)
        if rt == "F":
            _log("plant_agent", "branch F: report_health_condition")
            return _report_health_condition_branch(plant_state, llm)
        if rt == "E":
            _log("plant_agent", "branch E: report_allergy")
            return _report_allergy_branch(plant_state, llm, state)
        if rt == "B":
            _log("plant_agent", "branch B: check_named_plant_allergy")
            return _check_named_plant_allergy_branch(plant_state, llm, state)
        if rt == "C":
            _log("plant_agent", "branch C: identify_plant_from_image")
            if image_bytes:
                return _identify_plant_from_image_branch(plant_state, image_bytes, image_mime, llm, state)
            return {**plant_state, "plant_result": {"status": "error", "error_message": "No image provided."}}
        _log("plant_agent", "branch D: identify_and_check_allergy_from_image")
        if image_bytes:
            return _identify_and_check_allergy_from_image_branch(plant_state, image_bytes, image_mime, llm, state)
        return {**plant_state, "plant_result": {"status": "error", "error_message": "No image provided."}}

    if result is None and len(req_types) > 1:
        _log("plant_agent", "combined mode: intents=%s", req_types)
        part_results_order: list[str] = []  # preserve classifier order for finalize
        part_by_rt: dict[str, dict] = {}
        pending_interrupt: dict | None = None
        interrupting_pr: dict | None = None
        # Run E (report) before B (check) so that "I'm allergic to X, I get Y" saves first and B sees the record
        combined_order = ["A", "F", "E", "B", "C", "D"]
        for rt in combined_order:
            if rt not in req_types:
                continue
            sub = _run_request_type(rt)
            interrupt = sub.pop("_interrupt", None)
            sub_pr = sub.get("plant_result", {}) or {}
            part_results_order.append(rt)
            part_by_rt[rt] = sub_pr
            if interrupt:
                # If E already asked for symptoms for this plant, don't overwrite with B's "Did any of these cause symptoms?"
                if pending_interrupt and rt == "B":
                    prev_reason = (pending_interrupt.get("interrupt_reason") or "")
                    prev_plant = ((pending_interrupt.get("pending_plant_context") or {}).get("plant") or "").strip().lower()
                    curr_plant = (sub_pr.get("plant") or "").strip().lower()
                    if prev_reason == "report_allergy_ask_symptoms" and prev_plant and curr_plant == prev_plant:
                        continue  # keep E's interrupt
                pending_interrupt = interrupt
                interrupting_pr = sub_pr
        part_results = [part_by_rt[rt] for rt in part_results_order]
        # If any branch returned an interrupt, merge all parts then append one short question (avoid repeating plant IDs)
        if pending_interrupt and interrupting_pr is not None:
            # When 2+ parts, tell finalize to not embed symptom questions (we add one at the end)
            omit_questions = len(part_results) >= 2
            combined = {"status": "combined", "parts": part_results}
            combined_text = _finalize_plant_result_llm(combined, omit_symptom_questions=omit_questions)
            # Collect plants from all parts; plants_need_reply = unique list of those without a recorded allergy (so "no" response and resume use correct set)
            plants_from_parts: list[str] = []
            plants_need_reply: list[str] = []
            for p in part_results:
                pl = (p.get("plant") or "").strip()
                if pl and pl not in plants_from_parts:
                    plants_from_parts.append(pl)
                if pl and not p.get("known_user_allergy") and pl not in plants_need_reply:
                    plants_need_reply.append(pl)
            # One short question: if only one plant needs a reply, ask about that plant; else "any of these plants"
            if len(part_results) >= 2:
                if len(plants_need_reply) == 1:
                    follow_up = f"Did {plants_need_reply[0]} cause any symptoms for you? (e.g. sneezing, itching)"
                else:
                    follow_up = "Did any of these plants cause symptoms for you? (e.g. sneezing, itching)"
            else:
                iq = (pending_interrupt.get("interrupt_question") or "").strip()
                if iq.startswith("The plant in the picture is ") and "Did this plant" in iq:
                    follow_up = "Did this plant cause any symptoms for you? (e.g. sneezing, itching)"
                else:
                    follow_up = iq or "Please respond."
            interrupting_pr["text"] = (combined_text.strip() + "\n\n" + follow_up).strip()
            ctx = dict(pending_interrupt.get("pending_plant_context") or {})
            if len(plants_from_parts) >= 2:
                ctx["reason"] = "combined_symptom_check"
                ctx["plants"] = plants_need_reply if plants_need_reply else plants_from_parts
            return {
                "plant_result": interrupting_pr,
                "awaiting_interrupt": True,
                "interrupt_owner": pending_interrupt.get("interrupt_owner"),
                "interrupt_reason": pending_interrupt.get("interrupt_reason"),
                "pending_plant_context": ctx,
            }
        result = {
            "plant_result": {
                "status": "combined",
                "parts": part_results,
                # Surface this for UI memory badge when any combined part saved data.
                "allergy_saved": any(bool((p or {}).get("allergy_saved")) for p in part_results),
            }
        }
    elif result is None:
        result = _run_request_type(req_type)

    pr = result.get("plant_result", {})
    interrupt = result.pop("_interrupt", None)

    if interrupt:
        _log("plant_agent", "interrupt: awaiting user reply")
        # For multi-plant check we need to show the finalized answer plus the question (single-plant branch already has full text in interrupt_question)
        if pr.get("status") == "named_plant_multi_check":
            pr["text"] = (_finalize_plant_result_llm(pr) + "\n\n" + interrupt.get("interrupt_question", "Please respond.")).strip()
        else:
            pr["text"] = interrupt.get("interrupt_question", "Please respond.")
        return {
            "plant_result": pr,
            "awaiting_interrupt": True,
            "interrupt_owner": interrupt.get("interrupt_owner"),
            "interrupt_reason": interrupt.get("interrupt_reason"),
            "pending_plant_context": interrupt.get("pending_plant_context"),
        }

    _log("plant_agent", "calling finalize_plant_result LLM...")
    # When combined includes unknown_plant for a specific name (e.g. ninja), respond only with that
    if pr.get("status") == "combined":
        parts = pr.get("parts", []) or []
        for part in parts:
            if part.get("status") == "unknown_plant":
                p = (part.get("plant") or "").strip().lower()
                if p and p not in ("unknown", "unknown plant"):
                    pr = dict(part)
                    break
        else:
            # No specific unknown_plant name: if one part is list_allergies and the rest are irrelevant (e.g. unknown_plant with no name), use list format only.
            list_part = next((p for p in parts if isinstance(p, dict) and p.get("status") == "list_allergies"), None)
            if list_part and len(parts) == 2:
                other = next((p for p in parts if p != list_part), None)
                if other and other.get("status") == "unknown_plant" and (other.get("plant") or "").strip().lower() in ("unknown", "unknown plant"):
                    pr = dict(list_part)
    pr["text"] = _finalize_plant_result_llm(pr)
    _log("plant_agent", "done status=%s", pr.get("status", "?"))
    return {"plant_result": pr}
