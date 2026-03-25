╔══════════════════════════════════════════════════════════════════════════════╗
║                    AIRAWARE INTELLIGENCE SYSTEM                              ║
║         Chatbot w. Prediction + Plant Allergy Integration  Layer             ║
╚══════════════════════════════════════════════════════════════════════════════╝

  USER INTERACTION LAYER
  ────────────────────────────────────────────────────────────────────────────
   User query / image upload / symptom input
                                      │
                                      ▼
              ┌──────────────────────────────────────────────┐
              │              Streamlit Frontend (UI)         │
              │         Tech: Streamlit, Python : LEA        │
              │                                              │
              │ • chat input                                 │
              │ • image upload                               │
              │ • other                                      │
              └──────────────────────┬───────────────────────┘
                                     │
                                     ▼

  INPUT SAFETY LAYER
  ────────────────────────────────────────────────────────────────────────────
              ┌──────────────────────────────────────────────┐
              │           Input Guardrails Layer             │
              │   Tech: Python, Pydantic, Azure Content      │
              │                Safety                        │
              │                                              │
              │ • content filtering                          │
              │ • image validation                           │
              │ • prompt injection checks                    │
              │ • scope restrictions                         │
              └──────────────────────┬───────────────────────┘
                                     │
                                     ▼

  AGENT LAYER
  ────────────────────────────────────────────────────────────────────────────
              ┌──────────────────────────────────────────────┐
              │         Orchestrator Agent / Router          │
              │   Tech: LangGraph, LangChain, Python,        │
              │             Azure OpenAI GPT-4o              |
              | -ochestrator, and multimodal (text + images) │
              │                                              │
              │ LangGraph manages:                           │
              │ • workflow state                             │
              │ • routing logic                              │
              │ • conditional paths                          │
              │ • multi-step execution                       │
              │ • merging outputs into one response          │
              └───────┬──────────────┬──────────────┬────────┘
                      │              │              │
                      ▼              ▼              ▼

      ┌──────────────────────┐ ┌──────────────────────┐ ┌──────────────────────┐
      │ Air Quality Agent    │ │ Forecast Agent       │ │ Plant Allergy Agent  │
      │                      │ │                      │ │                      │
      │ explains current air │ │ handles future /     │ │ handles image-based  │
      │ quality, trends,     │ │ short-term forecast  │ │ plant identification │
      │ comparisons          │ │ questions            │ │ + allergy logic      │
      └──────────┬───────────┘ └──────────┬───────────┘ └──────────┬───────────┘
                 │                        │                        │
                 └──────────────┬─────────┴──────────────┬─────────┘
                                │                        │
                                ▼                        ▼

                       ┌──────────────────────────────┐
                       │ Personal Advice Agent        │
                       │                              │
                       │ combines outputs from other  │
                       │ agents + user history to     │
                       │ give personalised guidance   │
                       └──────────────┬───────────────┘
                                      │
                                      ▼

  TOOL LAYER
  ────────────────────────────────────────────────────────────────────────────
     These are callable functions/services used by agents.
     Agents do reasoning. Tools fetch or compute.

   ┌────────────────────┐ ┌────────────────────┐ ┌────────────────────┐
   │ Air Data Tool      │ │ Forecast Tool      │ │ Plant Vision Tool  │
   │                    │ │                    │ │                    │
   │ fetches curated    │ │ returns predicted  │ │ identifies plant   │
   │ PM2.5 / PM10 / NO2 │ │ pollutant values   │ │ from uploaded      │
   │ metrics, summaries │ │ and forecast stats │ │ image              │
   └──────────┬─────────┘ └──────────┬─────────┘ └──────────┬─────────┘
              │                      │                      │

   ┌──────────▼─────────┐ ┌──────────▼─────────┐ ┌──────────▼─────────┐
   │ User Memory Tool   │ │ Retrieval Tool     │ │ Weather/Context    │
   │                    │ │                    │ │ Tool               │
   │ reads/writes       │ │ queries knowledge  │ │ optional external  │
   │ symptom history,   │ │ base for grounded  │ │ context like wind, │
   │ triggers, prefs    │ │ supporting facts   │ │ humidity, pollen   │
   └──────────┬─────────┘ └──────────┬─────────┘ └────────────────────┘
              │                      │
              │                      ▼

  RAG LAYER (embeddings: text-embedding-3-large), GPT-4o (intepretating retrieved docs)
  ────────────────────────────────────────────────────────────────────────────
     RAG sits under the Retrieval Tool.
     The Retrieval Tool is what agents call.

              ┌──────────────────────────────────────────────┐
              │              RAG Knowledge Base              │
              │   Tech: Azure AI Search + Azure OpenAI       │
              │            embeddings                        │
              │                                              │
              │ • WHO air quality guidance                   │
              │ • pollutant health references                │
              │ • pollen / allergen knowledge                │
              │ • plant allergy references                   │
              │ • regional environmental knowledge           │
              │                                              │
              │ retrieval modes:                             │
              │ • keyword search                             │
              │ • vector search                              │
              │ • hybrid search                              │
              │ • semantic reranking                         │
              └──────────────────────┬───────────────────────┘
                                     │
                                     ▼

  DATA / STORAGE LAYER
  ────────────────────────────────────────────────────────────────────────────
   ┌──────────────────────────┐   ┌──────────────────────────┐
   │ Curated Air Data Store   │   │ User Memory Store        │
   │ Tech: Azure Blob,        │   │ Tech: BRYCE              │
   │                          │   │                          │
   │ • processed air metrics  │   │ • symptom logs           │
   │ • summaries              │   │ • known triggers         │
   │ • thresholds             │   │ • preferences            │
   └──────────────────────────┘   └──────────────────────────┘

                                     │
                                     ▼

  RESPONSE GENERATION LAYER
  ────────────────────────────────────────────────────────────────────────────
              ┌──────────────────────────────────────────────┐
              │       Final Response Generation              │
              │   Tech: Azure OpenAI GPT-4o                  │
              │                                              │
              │ combines:                                    │
              │ • tool outputs                               │
              │ • retrieved RAG context                      │
              │ • agent reasoning results                    │
              │ • personal context                           │
              │                                              │
              │ produces:                                    │
              │ • grounded explanation                       │
              │ • forecast interpretation                    │
              │ • plant/allergy context                      │
              │ • personalised recommendation                │
              │ • confidence / freshness note                │
              └──────────────────────┬───────────────────────┘
                                     │
                                     ▼

  OUTPUT CONTROL LAYER
  ────────────────────────────────────────────────────────────────────────────
              ┌──────────────────────────────────────────────┐
              │            Output Guardrails                 │
              │                                              │
              │ • no diagnosis                               │
              │ • facts vs interpretation separated          │
              │ • cite metrics used                          │
              │ • attach disclaimer                          │
              └──────────────────────┬───────────────────────┘
                                     │
                                     ▼
                            Final answer to user