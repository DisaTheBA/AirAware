# AirAware Chatbot — Architecture and Code Overview

**Version:** 1.1  
**Audience:** Engineers, architects, and maintainers  
**Primary code locations:** `Chatbot/chat_graph.py`, `Chatbot/core.py`, `Chatbot/agents/`, `Chatbot/airaware_chat/`

---

## Table of contents

1. [Purpose and design goals](#1-purpose-and-design-goals)  
2. [Repository layout](#2-repository-layout)  
3. [High-level architecture](#3-high-level-architecture)  
4. [Execution model: LangGraph parent graph](#4-execution-model-langgraph-parent-graph)  
5. [Shared state: `ParentState`](#5-shared-state-parentstate)  
6. [Node-by-node reference](#6-node-by-node-reference)  
7. [Router: selection, safeguards, and audit](#7-router-selection-safeguards-and-audit)  
8. [Domain agents](#8-domain-agents)  
9. [Plant / allergy agent (deep dive)](#9-plant--allergy-agent-deep-dive)  
10. [Live air quality and forecast agents](#10-live-air-quality-and-forecast-agents)  
11. [Final agent (synthesis)](#11-final-agent-synthesis)  
12. [`Chatbot/core.py`: APIs, auth, and helpers](#12-chatbotcorepy-apis-auth-and-helpers)  
13. [Helper and utility function catalog](#13-helper-and-utility-function-catalog)  
14. [Configuration and entry points](#14-configuration-and-entry-points)  
15. [Optional observability](#15-optional-observability)  
16. [Related documentation](#16-related-documentation)

---

## 1. Purpose and design goals

The AirAware chatbot is a **multi-agent** conversational system built on **LangGraph**. Each user turn flows through:

1. **Ingestion** and **guardrails** (safety and scope).  
2. **Routing** to zero or more **domain agents** (plant/allergy, live air quality, forecast).  
3. **Join** and **final synthesis** into a single user-visible reply.

Design goals:

- **Separation of concerns:** Domain logic lives in specialist agents; orchestration lives in `chat_graph.py`.  
- **Composable turns:** Multiple agents can run in parallel for one message; results are merged in order.  
- **Stateful plant flows:** Symptom follow-ups use **interrupt / resume** state on `ParentState`.  
- **Backend integration:** Users, allergies, plant knowledge (RAG), sessions, and finalize’s `get_user` tool use **`AIRAWARE_API_URL`** via `core.py`. Live and forecast **tool** HTTP calls use **`API_BASE_URL`** in `airaware_chat/config.py` (same default host as `AIRAWARE_API_URL` but a separate env var—set both in deployment if backends differ). **Open-Meteo fallback** tools call **public Open-Meteo URLs directly**, not the AirAware API.

---

## 2. Repository layout

| Path | Role |
|------|------|
| `Chatbot/chat_graph.py` | Parent LangGraph: guardrails, router, dispatch, join, finalize, jailbreak detection. |
| `Chatbot/core.py` | `ParentState`, HTTP client, auth, allergy/plant helpers, vision LLM factory, session helpers. |
| `Chatbot/agents/plant_allergy.py` | Plant/allergy agent node and all branch logic (**A–F**), interrupts, combined intents. |
| `Chatbot/agents/live_airquality.py` | Thin wrapper → `airaware_chat.agents.live_airquality_agent`. |
| `Chatbot/agents/forecast.py` | Thin wrapper → `airaware_chat.agents.forecast_agent`. |
| `Chatbot/airaware_chat/` | OpenAI-style agent loops, prompts, tools for live AQ and forecast. |


---

## 3. High-level architecture

### 3.1 Logical pipeline

```mermaid
flowchart TB
    U[User / UI] --> IN[Ingest turn]
    IN --> GR[Guardrails]
    GR -->|blocked| BR[Blocked response]
    GR -->|pass / filter| RT[Router]
    RT -->|0 agents| FN[Final agent]
    RT -->|1+ agents| PA[Plant agent]
    RT --> LA[Live air agent]
    RT --> FC[Forecast agent]
    PA --> JN[Join]
    LA --> JN
    FC --> JN
    JN --> FN
    FN --> OUT[final_result.text]
    BR --> OUT
```

### 3.2 Parallel dispatch (when multiple agents selected)

```mermaid
flowchart LR
    RT[Router] --> PA[Plant agent]
    RT --> LA[Live air]
    RT --> FC[Forecast]
    RT -->|skip| FN[Final agent]
    PA --> J[Join]
    LA --> J
    FC --> J
    J --> FN
```

### 3.3 Data flow (state keys)

- **Input:** `latest_user_message`, `image_*`, `recent_messages`, `user_id`, interrupt fields if resuming.  
- **After guardrails:** optional `guardrail_warning`, possibly rewritten `latest_user_message` (filtered on-topic text).  
- **After router:** `selected_agents`, `agent_inputs` (per-agent `message`, `use_image`).  
- **After agents:** `plant_result`, `live_airquality_result`, `forecast_result`.  
- **After finalize:** `final_result` (includes `text` and optional embedded result refs).

---

## 4. Execution model: LangGraph parent graph

**Definition:** `build_parent_graph()` in `chat_graph.py` constructs a `StateGraph(ParentState)`.

**Nodes registered:**

| Node name | Python function |
|-----------|-----------------|
| `ingest_turn` | `ingest_turn_node` |
| `guardrails` | `guardrails_node` |
| `blocked_response` | `blocked_response_node` |
| `router` | `router_node` |
| `plant_allergy_agent` | `plant_allergy_agent_node` |
| `live_airquality_agent` | `live_airquality_agent_node` |
| `forecast_agent` | `forecast_agent_node` |
| `join` | `join_node` |
| `finalize_parent_result` | `finalize_parent_result_node` |

**Edges:**

- `START` → `ingest_turn` → `guardrails`.  
- `guardrails` → `blocked_response` **or** `router` (conditional on `blocked`).  
- `blocked_response` → `END`.  
- `router` → conditional `dispatch_selected`: either `Send` to each selected agent, or direct edge to `finalize_parent_result` if `selected_agents` is empty.  
- Each domain agent → `join` → `finalize_parent_result` → `END`.

**Compilation:** `get_compiled_parent_graph()` returns a cached compiled graph via `@lru_cache`.

---

## 5. Shared state: `ParentState`

Defined in `core.py` as a `TypedDict` with `total=False` (all fields optional). Key fields:

| Field | Meaning |
|-------|---------|
| `user_id`, `thread_id` | Session / user identity for API calls. |
| `latest_user_message` | Current turn text (may be guardrail-filtered). |
| `image_present`, `image_path`, `image_bytes`, `image_mime`, `image_refs` | Image attachment handling. |
| `selected_agents` | Ordered list: `plant_allergy_agent`, `live_airquality_agent`, `forecast_agent`. |
| `agent_inputs` | Dict mapping agent name → `{"message": str, "use_image": bool}`. |
| `awaiting_interrupt`, `interrupt_owner`, `interrupt_reason` | Plant interrupt UX. |
| `resume_raw_text`, `pending_plant_context` | Next-turn resume payload for plant agent. |
| `plant_result`, `live_airquality_result`, `forecast_result` | Domain outputs (typically include `text`, `status`, optional `timing`). |
| `final_result` | Final reply object for UI (`text`, optional nested results). |
| `blocked`, `blocked_message` | Full block path. |
| `guardrail_warning` | Prefix for mixed-message declines (e.g. “I can’t answer questions about …”). |
| `recent_messages` | Chat history for guardrails / finalize. |
| `on_phase_change`, `streaming_callback` | UI hooks (status labels, streaming tokens). |
| `chat_mode` | Passed into live/forecast wrappers (e.g. `basic`); shapes system context in agent messages. |
| `pollutant_result` | Optional domain slot on state (reserved / future use; not wired in parent graph nodes in this repo). |
| `running_summary`, `user_profile_summary`, `conditions_summary` | Optional summaries for richer context (set by orchestration/UI when used). |
| `debug_log` | Optional append-only debug strings for troubleshooting. |

**Plant-only sub-state:** `PlantAllergyState` in `core.py` is used inside `plant_allergy.py` for branch-local fields (`named_plant`, `plant_result` structure, etc.).

---

## 6. Node-by-node reference

### 6.1 `ingest_turn_node`

- **File:** `chat_graph.py`  
- **Role:** Deduplicate duplicated user text (`_dedupe_user_message`); pass through `image_present`.  
- **Does not** call LLMs or APIs.

### 6.2 `guardrails_node`

- **File:** `chat_graph.py`  
- **Role:**  
  1. **Deterministic jailbreak / prompt-exfiltration:** `_is_jailbreak_or_prompt_exfiltration` → `blocked` + `GUARDRAILS_SECURITY_REFUSAL`.  
  2. **Symptom interrupt shortcut:** If `resume_raw_text` + `pending_plant_context` and reply looks like a pure symptom answer, bypass guardrails LLM.  
  3. **LLM classifier:** `_guardrails_check` → `PASS`, `FILTER` (mixed), or `BLOCK`.  
- **Outputs:** May set `guardrail_warning` and replace `latest_user_message` with `on_topic_message` for FILTER.  
- **Recovery logic:** Prevents false clears of mixed state when allergy phrases appear alongside off-topic markers (e.g. Oscars, elections); deterministic mixed fallback when needed.

### 6.3 `blocked_response_node`

- Sets `final_result.text` from `blocked_message` and ends the graph.

### 6.4 `router_node`

- **File:** `chat_graph.py`  
- **Role:** Populate `selected_agents` and `agent_inputs` via `_router_llm_select_agents_and_inputs`, with interrupt/hybrid handling when `resume_raw_text` is set.  
- **See [Section 7](#7-router-selection-safeguards-and-audit).**

### 6.5 `join_node`

- Pass-through sync after parallel agent nodes complete.

### 6.6 `finalize_parent_result_node`

- Calls `_finalize_parent_result_llm` to produce one string in `final_result.text`.  
- **See [Section 11](#11-final-agent-synthesis).**

---

## 7. Router: selection, safeguards, and audit

**Primary function:** `_router_llm_select_agents_and_inputs(msg, image_present, llm, recent_messages, resume_raw_text, pending_plant_context)`.

### 7.1 Router LLM behaviour (conceptual)

- Parses **intents** from the current `user_message` only (not assistant history) into agent list + per-agent sub-messages.  
- **Plant:** allergies, plants, images, symptom replies, resume text.  
- **Live air:** “now”, “today”, current AQI/pollutants.  
- **Forecast:** tomorrow, weekend, next week, forecast, expected trends.  
- **Empty selection:** Allowed when the message is purely general (greetings, “what’s my name?”, summarize) — final agent handles it.

### 7.2 Structural safeguards (code)

- Drop agent rows whose `message` is not a substring of the user message (prevents hallucinated routing), with exceptions for `resume_raw_text` and default image prompt.  
- If no agents but message mentions allergies → inject `plant_allergy_agent`.  
- If allergies + future weather/air phrases → append `forecast_agent` and/or `live_airquality_agent` with full `msg` as payload (substring-safe).  
- **Audit pass:** `_router_llm_audit_selection` can refine mixed time-horizon routing; **post-audit recovery** re-adds plant/forecast if audit cleared selection while message still contains on-topic content.

### 7.3 Hybrid interrupt + new topics

When the user answers a plant interrupt **and** asks new on-topic questions in the same turn, the router may route **both** the resume text to the plant agent and additional agents (live/forecast) using the full user message for those agents.

### 7.4 Router diagram

```mermaid
flowchart TB
    M[latest_user_message] --> R[Router LLM]
    R --> S{selected_agents}
    S --> SG[Safeguards]
    SG --> AU{Audit?}
    AU --> REC[Post-audit recovery if empty]
    REC --> OUT[selected_agents + agent_inputs]
```

---

## 8. Domain agents

| Agent node | Module | Backend |
|------------|--------|---------|
| `plant_allergy_agent` | `agents/plant_allergy.py` | LangChain tools + `core` API helpers + vision LLM |
| `live_airquality_agent` | `agents/live_airquality.py` | `airaware_chat.agents.live_airquality_agent` (OpenAI tools + HTTP) |
| `forecast_agent` | `agents/forecast.py` | `airaware_chat.agents.forecast_agent` (OpenAI tools + HTTP) |

Each wrapper builds a **message list** with:

- `mode: {chat_mode}`  
- `today's date: {ISO date}`  
- `user` content = `agent_inputs[agent]["message"]` or fallback `latest_user_message`.

---

## 9. Plant / allergy agent (deep dive)

**Entry:** `plant_allergy_agent_node(state: ParentState) -> ParentState` in `agents/plant_allergy.py`.

### 9.1 Request classification (intents A–F)

Multi-intent classification via `_classify_plant_request_types` (LLM JSON). Intents **A–E** cover plants and allergies; **F** is separate (general health conditions).

| Code | Intent | Typical user phrasing |
|------|--------|------------------------|
| **A** | `list_user_allergies` | “What are my allergies?”, “List my allergies”, “Am I allergic to anything?” (placeholder → list only) |
| **B** | `check_named_plant_allergy` | “Am I allergic to roses?” |
| **C** | `identify_plant_from_image` | Image + “What is this?” (identification only) |
| **D** | `identify_and_check_allergy_from_image` | Image + “Am I allergic to this?” |
| **E** | `report_allergy` | “I’m allergic to lavender …” (user states allergy) |
| **F** | `report_health_condition` | “I have asthma”, “I was diagnosed with COPD” (general health, not a plant) — `_report_health_condition_branch` |

**Combined turns:** Multiple types in one message are executed in fixed order **`A → F → E → B → C → D`** (`plant_allergy.py` `combined_order`) so list and health reports run before plant saves and checks.

**Post-classification image heuristics** (after `_classify_plant_request_types`, still in `plant_allergy_agent_node`):

- If an image is present and intent **A** is included but neither **C** nor **D**, **append C** (run identification alongside list-allergies).
- If an image is present and intent **B** is included but neither **C** nor **D**, **append C** (run identification alongside named-plant check).
- If **D** is present, **remove C** from the list (**D** subsumes image identification + allergy check for that turn).

### 9.2 Interrupt / resume

When the agent needs user follow-up (symptoms, yes/no on image plant, multi-plant symptom batch), it returns:

- `plant_result.text` = question shown to user  
- `awaiting_interrupt`, `pending_plant_context` (plant name(s), `reason`), `resume_raw_text` preparation on the **next** turn via graph/orchestrator (frontend passes resume state).

**Resume routing** inside `plant_allergy_agent_node` uses `pending_plant_context["reason"]`:

- `combined_symptom_check` → `_handle_combined_symptom_resume`  
- `report_allergy_ask_symptoms` → `_report_allergy_branch`  
- `allergy_history` / image `ask_symptoms` (with `from_image`) → `_identify_plant_from_image_branch`  
- **`named_plant_symptom_check` and any other `reason`** (fallback `else` in code) → `_check_named_plant_allergy_branch`

### 9.3 Branches (functions)

| Branch | Function | Summary |
|--------|----------|---------|
| A | `_list_user_allergies_branch` | `_get_allergy_records` → formatted list |
| B | `_check_named_plant_allergy_branch` | Extract plants, RAG/knowledge, record match, symptom interrupt, save |
| C | `_identify_plant_from_image_branch` | Vision identify, optional allergy interrupt |
| D | `_identify_and_check_allergy_from_image_branch` | Same pipeline, allergy-focused framing |
| E | `_report_allergy_branch` | Ask symptoms → save via `_save_allergy_record` |
| F | `_report_health_condition_branch` | Record asthma/COPD/etc. via `_save_health_condition` |

### 9.3.1 Branch F — health conditions (not plant allergies)

**Purpose:** When the user **reports a diagnosed or stated health condition** that affects breathing or general wellness (asthma, COPD, hay fever as a condition, eczema, heart disease, etc.) **without** naming a specific plant as the allergen target, the classifier assigns **F** (`report_health_condition`). This is distinct from **E** (`report_allergy`), which is for *“I’m allergic to [plant]”*.

**Behaviour (`_report_health_condition_branch`):**

1. Takes the current user message and (if an LLM is available) runs a short extraction prompt to get `condition_name`, `severity` (`mild` / `moderate` / `severe`), `description`, and `notes`.  
2. Persists via **`_save_health_condition`** in `core.py` (backend API), same family as allergy saves but for non-plant conditions.  
3. Returns `plant_result` with **`status: health_condition_saved`**, confirmation text (often prefixed **“Memory updated.”**), and structured fields for finalize.  
4. **No symptom interrupt** in the same way as branch E: F is typically **one-shot** on that turn (unlike E, which may ask for symptoms then resume).

**Tools:** The standalone `analyze()` / tool path exposes **`record_health_condition`** alongside allergy tools; branch F in the graph path uses `_save_health_condition` directly after LLM extraction.

**Combined order:** In multi-intent turns, **F runs after A and before E** (`A → F → E → B → C → D`) so listing allergies and recording a health condition happen before new allergy reports and plant checks.

### 9.4 Tools (LangChain) — `analyze` / tool-using path

`_create_tools()` returns:

- `get_allergy_records` — JSON of user allergies.  
- `classify_allergy_feedback` — persists allergy with symptoms (wraps `_save_allergy_record`).  
- `record_health_condition` — `_save_health_condition` (non-plant conditions).

`_create_identify_plant_tool` binds image bytes for `identify_plant` vision call.

### 9.5 Plant agent internal diagram

```mermaid
flowchart TB
    IN[User message + optional image] --> CL{Classify A–F}
    CL --> A[_list_user_allergies_branch]
    CL --> B[_check_named_plant_allergy_branch]
    CL --> C[_identify_plant_from_image_branch]
    CL --> D[_identify_and_check_allergy_from_image_branch]
    CL --> E[_report_allergy_branch]
    CL --> Fb[_report_health_condition_branch]
    A --> RES[plant_result]
    B --> RES
    C --> RES
    D --> RES
    E --> RES
    Fb --> RES
    B -.-> IQ[Interrupt question]
    C -.-> IQ
    D -.-> IQ
    E -.-> IQ
    IQ --> NEXT[Next turn: resume_raw_text]
```

### 9.6 Dependencies (plant agent)

- **`core`:** `_get_allergy_records`, `_save_allergy_record`, `_save_health_condition`, `_get_plant_knowledge`, `_get_vision_llm`, `_llm_find_allergy_match`, `_llm_find_allergy_matches_batch`, `_merge_allergy_records`, `_plant_canonical_batch_llm`, `_resolve_plant_to_official_name`, and related LLM helpers.  
- **Vision:** plant identification, “is this image a plant?”, various classifiers.  
- **RAG:** `_get_plant_knowledge` → API search / Azure fallback / LLM-generated stub. **Persistence:** when RAG misses and the LLM generates a plant document, `core.py` calls **`POST /plant-knowledge`** (`_add_plant_knowledge_via_api`), which the backend implements as an **add/upsert into Cosmos DB** (typically the `plant_knowledge` container). **Search vs Cosmos:** `POST /plant-knowledge/search` queries **Azure AI Search** (or equivalent); that index is **fed from Cosmos DB** via an **indexer**, commonly on a **daily** schedule so search stays aligned with stored documents—documents written via `POST /plant-knowledge` become searchable after the next successful indexer run.

---

## 10. Live air quality and forecast agents

### 10.1 Wrapper nodes

Both `live_airquality_agent_node` and `forecast_agent_node`:

1. Read routed sub-message from `agent_inputs`.  
2. Call `run_with_timing(messages, on_phase_change=...)` in the respective `airaware_chat` module.  
3. Return `{ "<agent>_result": { "status", "text", "timing" } }`.

**HTTP bases:** `live_airquality_tool` and `forecast_airquality_tool` use **`API_BASE_URL`** from `airaware_chat/config.py` (default `http://localhost:8000`)—not `AIRAWARE_API_URL` from `core.py`, though defaults often match. **`openmeteo_*` tools** call **Open-Meteo’s public APIs** directly when used as fallback.

### 10.2 Live air quality — `airaware_chat/agents/live_airquality_agent.py`

- **LLM:** `get_openai_client()` + `DEPLOYMENT` from `airaware_chat.config`.  
- **Tool bundles:**  
  - `live_airquality_tool`: `get_current_airquality`, `get_recent_airquality`  
  - `weather_forecast_tool`: `get_weather_forecast`, `get_current_weather`, `get_supported_cities`  
  - `openmeteo_live_tool`: `get_openmeteo_current_airquality`, `get_openmeteo_recent_airquality`  
- **Loop:** Up to `MAX_TOOL_ROUNDS` (10); tool calls executed in parallel via `ThreadPoolExecutor`.  
- **Prompt:** `airaware_chat/prompts/live_airquality_prompt.py` — `SYSTEM_PROMPT`.

### 10.3 Forecast — `airaware_chat/agents/forecast_agent.py`

- **Tool bundles:**  
  - `forecast_airquality_tool`: `get_airquality_forecast`, `get_monthly_forecast`, `get_current_summary`, `get_long_term_trends`, `get_seasonal_patterns`, `get_exceedance_report`  
  - `weather_forecast_tool`: same three as live  
  - `openmeteo_forecast_tool`: `get_openmeteo_aq_forecast`  
- **Prompt:** `airaware_chat/prompts/forecast_prompt.py` — `SYSTEM_PROMPT`.  
- **Helpers:** `_mentions_supported_city`, `_is_forecast_data_question` (routing hints inside agent).

### 10.4 Air / forecast stack diagram

```mermaid
flowchart LR
    subgraph live["Live airquality agent"]
        L1[OpenAI chat + tools]
        L2[AQ API tools]
        L3[Weather tools]
        L4[Open-Meteo fallback]
    end
    subgraph fc["Forecast agent"]
        F1[OpenAI chat + tools]
        F2[Analytics forecast tools]
        F3[Weather tools]
        F4[Open-Meteo AQ forecast]
    end
```

---

## 11. Final agent (synthesis)

**Function:** `_finalize_parent_result_llm(state, streaming_callback=None)` in `chat_graph.py`.

### 11.1 Modes

1. **Awaiting interrupt** with `plant_result.text`: Concatenate guardrail warning + plant text + optional live/forecast sections (ordered).  
2. **Guardrail warning + agent parts:** Prepend warning; join sections with blank lines (no extra LLM) when pattern matches.  
3. **No agents:** System prompt for greetings, identity, capabilities, summarize; **`get_user` tool** for “what’s my name?”.  
4. **One or more agents:** Build `agent_texts` from `plant_result`, `live_airquality_result`, `forecast_result`; order via `_order_parts_by_user_question`; LLM weaves or returns verbatim for special cases (short “no” ack, “Memory updated”, allergy-only list when no other intents).  
5. **Streaming:** `_stream_or_invoke_llm` when `streaming_callback` is set.

### 11.2 Tools

- `_create_get_user_tool()` → LangChain `get_user` calling `_api_get("/users/{user_id}")`.

### 11.3 Final agent diagram

```mermaid
flowchart TB
    subgraph in["Inputs"]
        GW[guardrail_warning]
        PR[plant_result]
        LR[live_airquality_result]
        FR[forecast_result]
        UM[latest_user_message]
    end
    FA[Finalize LLM / rules]
    GW --> FA
    PR --> FA
    LR --> FA
    FR --> FA
    UM --> FA
    FA --> T[get_user tool optional]
    T --> FA
    FA --> OUT[final_result.text]
```

---

## 12. `Chatbot/core.py`: APIs, auth, and helpers

### 12.1 HTTP and auth

- **`_api_get` / `_api_post` / `_api_patch`:** Base URL `AIRAWARE_API_URL` (default `http://127.0.0.1:8000`), Bearer token from `_AUTH_TOKEN`, refresh on 401 via `_auth_refresh`.  
- **Session:** `_AUTH_TOKEN`, `_REFRESH_TOKEN`, `_CURRENT_USER`; `_set_auth_session`, `_clear_auth_session`, `get_current_auth`.  
- **Auth endpoints:** `_auth_login`, `_auth_register`, `_auth_refresh`.

### 12.2 User and session helpers

- `_get_user_data`, `_list_sessions`, `_get_session`, `_create_session`, `_append_session_message`, `_update_session_title`.

### 12.3 Allergy and plant

- `_get_allergy_records`, `_save_allergy_record`, `_save_health_condition`, `_merge_allergy_records`.  
- `_search_plant_knowledge_via_api`, `_search_plant_knowledge_azure`, `_llm_generate_plant_knowledge`, `_get_plant_knowledge`, `_add_plant_knowledge_via_api`, `_add_plant_to_cosmos`.  
- **`POST /plant-knowledge`:** upserts LLM-generated plant knowledge to **Cosmos DB** through the API (normal path). **`POST /plant-knowledge/search`:** RAG reads from the search index; the index is populated from Cosmos via an indexer, typically **daily** in documented deployments. `_add_plant_to_cosmos` is a **direct Cosmos SDK** helper and is **not** used on the LLM-fallback path in `_get_plant_knowledge` (that path uses the API only).  
- Matching: `_llm_find_allergy_match`, `_llm_find_allergy_matches_batch`, `_plant_canonical_batch_llm`, `_resolve_plant_to_official_name`, `_llm_is_real_plant`.

### 12.4 LLM

- **`_get_vision_llm`:** Azure OpenAI / Foundry-style configuration from environment (see `.env` / `RUNNING_GUIDE`).  
- **`_RetryingLLM`:** Wrapper with retry/backoff for rate limits.  
- **`_is_direct_answer_to_interrupt`:** Classifies user reply vs interrupt question (used by router and guardrails).

### 12.5 Misc

- `_parse_input`, `_mime_from_path`, `save_picture`, `_log`, `_env_int`, `_env_float`, `_should_retry_llm_error`, `_retry_after_seconds`.

---

## 13. Helper and utility function catalog

### 13.1 `chat_graph.py` (selected)

| Function | Purpose |
|----------|---------|
| `_dedupe_user_message` | Collapse duplicated user string |
| `_get_langfuse_config` | Optional Langfuse callbacks |
| `_is_jailbreak_or_prompt_exfiltration` | Regex-based security gate |
| `_guardrails_check` | LLM guardrails JSON parse + recovery rules |
| `_router_llm_audit_selection` | Second-pass router correction |
| `_router_llm_select_agents_and_inputs` | Main routing + safeguards + audit |
| `_is_reporting_allergy_to_different_plant` | Interrupt vs new plant report |
| `_order_parts_by_user_question` | Order agent sections by user message |
| `_compact_section_text` | Normalize whitespace for multi-section replies |
| `_finalize_parent_result_llm` | Final synthesis |
| `_create_get_user_tool` | User profile tool |
| `_stream_or_invoke_llm` | Stream or invoke LLM with tools |
| `run_graph_with_status` | `stream` updates + `NODE_STATUS_LABELS` for UI |

### 13.2 `agents/plant_allergy.py` (selected — full list in [Section 9](#9-plant--allergy-agent-deep-dive))

Includes: `_load_allergy_records`, `_is_image_a_plant`, `_is_allergy_related_text`, `_create_identify_plant_tool`, `_create_tools`, `_log_tool_call`, `analyze`, `_classify_plant_request`, `_classify_plant_request_types`, formatting and LLM finalizers, all branch functions, symptom classifiers, multi-plant resume handlers, `plant_allergy_agent_node`.

### 13.3 `airaware_chat` agents

- `live_airquality_agent`: `_dispatch`, `run`, `run_with_timing`  
- `forecast_agent`: `_dispatch`, `_last_user_message`, `_mentions_supported_city`, `_is_forecast_data_question`, `run`, `run_with_timing`

---

## 14. Configuration and entry points

| Variable / artifact | Role |
|---------------------|------|
| `AIRAWARE_API_URL` | Backend base URL in **`core.py`**: users, allergies, health conditions, sessions, plant-knowledge API, `get_user` in finalize. |
| `API_BASE_URL` | Backend base URL in **`airaware_chat/config.py`** for live/forecast **tool** HTTP (default `http://localhost:8000`). Align with `AIRAWARE_API_URL` when both point at the same service. |
| Azure / Foundry env vars | Vision/chat model for `core` and optionally `airaware_chat.config`. |
| `LANGFUSE_SECRET_KEY` | Optional tracing in `chat_graph`. |
| `chat_graph.py` `if __name__ == "__main__"` | CLI-style prototype runner. |
| Streamlit `frontend-UI/airaware_ui.py` | Typical UI entry; invokes graph with session state. |

---

## 15. Optional observability

- **Langfuse:** `_get_langfuse_config()` enables callbacks when **`LANGFUSE_SECRET_KEY`** is set (`CallbackHandler` from `langfuse.langchain`). Other `LANGFUSE_*` vars may be read by that SDK for host/project; graph code only gates on the secret key.  
- **Logging:** `_log` writes to stderr when `AIRAWARE_VERBOSE` is truthy.  
- **Timing:** Live and forecast agents append `timing` arrays to their results for UI or debugging.

---

## 16. Related documentation

| Document | Location |
|----------|----------|
| Capabilities (non-technical) | `Official documentation/Chatbot_Capabilities_Overview.md` |
| Stress tests / expected behaviour | `Chatbot/Documentation/STRESS_TEST_QUESTIONS.md` |
| Presentation talking points | `Chatbot/Documentation/presentation_notes.md` |
| Plant workflow (diagrams) | `Chatbot/Documentation/plant_agent_workflow_draft.md` |
| API / running guides | `Chatbot/Documentation/api_documentation.md`, `Chatbot/Documentation/RUNNING_GUIDE.md` |

---

*End of document. Update version and sections when the graph or agents change materially.*
