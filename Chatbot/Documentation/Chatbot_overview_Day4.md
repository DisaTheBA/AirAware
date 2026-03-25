# AirAware Chatbot — Architecture Overview (Day 4)

This document describes the structure, flow, and architecture of the AirAware Chatbot — a terminal-based multi-agent system for plant identification, allergy consultation, air quality, and weather.

---

## Table of Contents

1. [Directory Structure](#directory-structure)
2. [High-Level Architecture](#high-level-architecture)
3. [Application Flow](#application-flow)
4. [Graph Flow (Mermaid)](#graph-flow-mermaid)
5. [Agent Descriptions](#agent-descriptions)
6. [State Management](#state-management)
7. [External Dependencies](#external-dependencies)

---

## Directory Structure

```
Chatbot/
├── chat_graph.py                 # Main entry point; LangGraph orchestration
├── core.py                       # Shared state, API helpers, plant knowledge, auth
├── agents/                       # LangGraph agent nodes
│   ├── plant_allergy.py         # Plant ID, allergies, image analysis
│   ├── live_airquality.py       # Wrapper for airaware_chat live_airquality_agent
│   └── forecast.py              # Placeholder (not yet implemented)
├── airaware_chat/                # Reusable agent implementations & tools
│   ├── __init__.py
│   ├── config.py                # Azure OpenAI, API_BASE_URL
│   ├── agents/
│   │   └── live_airquality_agent.py   # LLM + tool-calling for AQ & weather
│   ├── tools/
│   │   ├── live_airquality_tool.py   # Air quality API calls
│   │   └── weather_forecast_tool.py  # Weather API calls
│   └── prompts/
│       └── live_airquality_prompt.py # System prompt for AQ agent
├── test_pictures/                # Sample images for testing
│   
├── Documentation/
│   
└── (requirements in project root)
```

### Key Files

| File | Purpose |
|------|---------|
| `chat_graph.py` | Entry point; builds LangGraph (ingest → guardrails → router → agents → join → finalize); main loop with login, session handling, input parsing |
| `core.py` | Shared helpers: `_api_get`, `_api_post`, `_auth_login`, `_get_plant_knowledge`, `_get_vision_llm`, `save_picture`, state types |
| `agents/plant_allergy.py` | Plant identification (vision), allergy lookup, symptom reporting, RAG plant knowledge |
| `agents/live_airquality.py` | Wraps `airaware_chat.agents.live_airquality_agent`; returns `live_airquality_result` |
| `agents/forecast.py` | Placeholder; returns "Forecast agent not yet implemented." |
| `airaware_chat/agents/live_airquality_agent.py` | LLM with tool-calling; uses `live_airquality_tool` + `weather_forecast_tool` |

---

## High-Level Architecture

The Chatbot uses **LangGraph** with a parent graph that:

1. **Ingests** user input (text and/or image path)
2. **Guardrails** filter off-topic content (e.g. politics, sports)
3. **Router** (LLM) selects which specialist agents to invoke
4. **Dispatch** sends state to selected agents in parallel
5. **Join** waits for all agents to complete
6. **Finalize** combines agent outputs into one coherent response

![High-Level Architecture](diagrams/day4-1.png)

---

## Application Flow

1. **Startup** → Load `.env` from project root → Login prompt
2. **Login** → `register` | `skip` | email+password → JWT stored in memory
3. **Main loop** → Read user input → Parse (image path + text) → Build `initial_state`
4. **Graph invoke** → `ingest_turn` → `guardrails` → `router` → dispatch → agents → `join` → `finalize_parent_result`
5. **Output** → Print `final_result.text` → Optionally save to session API
6. **Interrupt handling** → Plant agent may ask "Did this plant cause symptoms?" → User reply resumes graph

---

## Graph Flow (Mermaid)

### Parent Graph

![Parent Graph](diagrams/day4-2.png)

### Router → Agent Mapping

![Router → Agent Mapping](diagrams/day4-3.png)

### Plant Allergy Agent

![Plant Allergy Agent](diagrams/day4-4.png)

### Live Air Quality Agent

![Live Air Quality Agent](diagrams/day4-5.png)

---

## Agent Descriptions

### plant_allergy_agent

- **Input:** `agent_inputs["plant_allergy_agent"]` → `{message, use_image}`
- **Branches:** A (list allergies), B (named plant check), C (identify image), D (image + allergy), E (report allergy)
- **Tools:** Vision LLM for plant ID, `get_allergy_records`, `classify_allergy_feedback`, Azure AI Search RAG for plant knowledge
- **Output:** `plant_result: {status, text}`; may set `awaiting_interrupt` for symptom confirmation

### live_airquality_agent

- **Input:** `agent_inputs["live_airquality_agent"]` → `{message}`
- **Implementation:** Wraps `airaware_chat.agents.live_airquality_agent.run(messages)`
- **Tools:** `get_recent_airquality`, `get_airquality_monthly`, `get_current_weather`, `get_weather_forecast`, `get_supported_cities`
- **Output:** `live_airquality_result: {status, text}`

### forecast_agent

- **Status:** Placeholder
- **Output:** `forecast_result: {status: "placeholder", text: "Forecast agent not yet implemented."}`
- **Implementation needed:** Similar to `live_airquality_agent` but using only weather tools (see [RUNNING_GUIDE.md](RUNNING_GUIDE.md#forecast-agent-implementation)).

---

## State Management

### ParentState (LangGraph)

| Field | Description |
|-------|-------------|
| `user_id` | Current user ID |
| `latest_user_message` | User text input |
| `image_present` | Whether an image was provided |
| `image_refs`, `image_path`, `image_bytes`, `image_mime` | Image data |
| `selected_agents` | List of agents chosen by router |
| `agent_inputs` | Per-agent input `{message, use_image}` |
| `plant_result`, `live_airquality_result`, `forecast_result` | Agent outputs |
| `final_result` | Combined response `{text, ...}` |
| `blocked`, `blocked_message`, `guardrail_warning` | Guardrails |
| `awaiting_interrupt`, `pending_plant_context` | Interrupt state |
| `recent_messages` | Chat history for context |

### Auth Session (in-memory)

- `_AUTH_TOKEN`, `_REFRESH_TOKEN`, `_CURRENT_USER` in `core.py`
- Used for `Authorization: Bearer <token>` on CosmosDB API calls

---

## External Dependencies

| Dependency | Purpose |
|------------|---------|
| **CosmosDB API** (port 8001) | Auth, users, sessions, conditions, allergies, images |
| **Air Quality API** (port 8000) | Air quality, weather endpoints |
| **Azure OpenAI** | Vision (plant ID), LLM (router, finalize, guardrails) |
| **Azure AI Search** | Plant knowledge RAG |
| **Azure Cosmos DB** | Plant knowledge container, user data |
| **Azure Blob Storage** | Plant image uploads |

---

## Environment Variables

Loaded from project root `.env`:

- `AIRAWARE_API_URL` — CosmosDB API base (default `http://127.0.0.1:8001`)
- `FOUNDRY_EMBEDDINGS_ENDPOINT`, `FOUNDRY_EMBEDDINGS_KEY` — Azure OpenAI
- `AZURE_OPENAI_DEPLOYMENT`, `AZURE_OPENAI_API_VERSION`
- `COSMOS_ENDPOINT`, `COSMOS_KEY`, `COSMOS_DATABASE`
- `AZURE_SEARCH_ENDPOINT`, `AZURE_SEARCH_KEY`, `AZURE_SEARCH_INDEX`
- `API_BASE_URL` — Air Quality API (default `http://localhost:8000`)
