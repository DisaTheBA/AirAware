# Plant Agent Workflow

Describes how the `plant_allergy_agent` is incorporated into the parent multi-agent system in `plant_analysis.py`. Uses LangGraph with router + parallel dispatch + merge pattern.

---

## Parent Graph

![Parent Graph](diagrams/01_fix.png)

**Flow:**
1. **ingest_turn** — Pass-through; state already has `latest_user_message`, `image_present`, `image_refs` from `main()`.
2. **router** — LLM selects agents and splits input. On resume from interrupt (`resume_raw_text` + `pending_plant_context`), routes to `plant_allergy_agent` only.
3. **dispatch_selected** — Sends state to selected agents in parallel (or directly to `finalize_parent_result` if none).
4. **join** — Waits for all dispatched agents to complete.
5. **finalize_parent_result** — LLM combines agent outputs into one response. On interrupt, passes through the interrupt question.

---

## Router Contract

The router populates `selected_agents` and `agent_inputs`:

```python
selected_agents = ["plant_allergy_agent"]
selected_agents = ["pollutant_agent"]
selected_agents = ["plant_allergy_agent", "pollutant_agent"]

# agent_inputs[agent] = {message: str, use_image: bool}
```

**Routing examples:**

| User input | Agent(s) |
|------------|----------|
| "What are my allergies?" | plant_allergy_agent |
| "Am I allergic to roses?" | plant_allergy_agent |
| (image) "What is this plant?" | plant_allergy_agent |
| (image) "Am I allergic to this?" | plant_allergy_agent |
| (image only) | plant_allergy_agent |
| (image) "What are the pollutants?" | plant_allergy_agent + pollutant_agent |

---

## Plant Agent: Request Classification

The plant agent classifies each request into one of four types (A/B/C/D) via `_classify_plant_request`:

![Plant Agent Classification](diagrams/02_fix.png)

| Type | Condition | Branch |
|------|-----------|--------|
| **A** | List allergies — "What are my allergies?" — no specific plant, no image | `_list_user_allergies_branch` |
| **B** | Named plant — "Am I allergic to daisies?" — text, plant name | `_check_named_plant_allergy_branch` |
| **C** | Image ID only — image + "what is this?" — no allergy question | `_identify_plant_from_image_branch` |
| **D** | Image + allergy — image + "am I allergic to this?" | `_identify_and_check_allergy_from_image_branch` (same as C, status `identified_and_checked`) |

---

## Branch A: List User Allergies

![Branch A: List User Allergies](diagrams/03_diag_fix.png)

Simple flow: load allergies from store → build result → finalize.

---

## Branch B: Check Named Plant Allergy

![Branch B: Check Named Plant Allergy](diagrams/04_diag.png)

**Flow:**
1. **Fresh:** Extract plant name → verify it's a real plant → load plant knowledge → lookup user allergy.
2. **If match:** build_plant_result.
3. **If no match:** ask "Have you experienced symptoms from [plant]?" (interrupt).
4. **Resume symptom check:** Classify reply → no/uncertain → build; yes_no_symptoms → ask symptoms; yes_with_symptoms → save allergy → build.
5. **Resume symptoms:** Classify reply → symptom_list/unknown_but_allergic → save → build; unclear → build.

---

## Branch C: Identify Plant from Image

![Branch C: Identify Plant from Image](diagrams/05_diag.png)

**Flow:**
1. **Fresh:** Vision LLM identifies plant → check confidence.
2. **Low confidence:** build_plant_result (no allergy lookup).
3. **Good confidence:** load plant knowledge → lookup user allergy.
4. **If match:** build_plant_result.
5. **If no match:** ask "Did this plant cause symptoms for you?" (interrupt).
6. **Resume allergy_history:** Classify → confirmed_no → build; confirmed_yes_with_symptoms → save → build; confirmed_yes_no_symptoms / symptom_narrative → ask symptoms; uncertain → build.
7. **Resume ask_symptoms:** Same as Branch B symptom reply handling.

---

## Branch D: Identify and Check Allergy from Image

Same flow as Branch C, but `plant_result.status` is set to `identified_and_checked` so the finalize LLM uses an allergy-focused prompt.

---

## Main Loop and Input Parsing

Before the graph is invoked, `main()` parses user input via `_parse_input(line)` which returns `(image_path, user_text, invalid_path)`:

![Main Loop and Input Parsing](diagrams/06_diag.png)

**Invalid path handling:**
- Image extension (`.jpg`, `.png`) but file doesn't exist → "I can't load that image. The file doesn't exist or the path is incorrect."
- Wrong extension (`.json`, `.txt`) → "I can't load that file. It doesn't look like an image (use .jpg or .png)."

---

## Parent State

```python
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
    agent_inputs: dict  # {agent: {message, use_image}}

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
    forecast_result: dict | None

    final_result: dict | None
    debug_log: list[str]
```

---

## Plant Agent State

```python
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
```

---

## Plant Result Statuses

| Status | Branch | Meaning |
|--------|--------|---------|
| `list_allergies` | A | User asked for allergy list |
| `unknown_plant` | B | User asked about non-plant (e.g. "NotAPlant") |
| `named_plant_check` | B | Checked named plant, may have saved allergy |
| `identified` | C | Identified plant from image |
| `identified_and_checked` | D | Identified plant + allergy check |

All branches end at `_build_plant_result` → `_finalize_plant_result_llm` turns structured data into natural language.
