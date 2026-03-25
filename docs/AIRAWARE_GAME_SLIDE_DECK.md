# AirAware “Beat the Clock” — Slide Deck & Presentation Notes

**Audience:** Engineers and consultants  
**Purpose:** Backstory, problem, solution, and technical overview of the AQI quiz game.

---

# Updated Slide Deck (6 slides) — What appears on slides

**Max 6 slides to keep the presentation focused.**

---

## Slide 1 — Title

**Title:** Beat the Clock: Making Air Quality Metrics Stick  
**Subtitle:** Reinforcing AQI literacy with a bounded LLM design  
**Graphic suggestion:** AQI color scale + timer icon. Minimal design.

**Technical notes for engineers:**  
Frame the talk as “bounded LLM design”: one narrow use case (batch question generation), no agents, no chat, no LLM in the critical path of gameplay. Good example of constraining model scope to avoid latency, cost, and failure modes in the loop.

---

## Slide 2 — The problem

**Title:** Problem: metrics were visible, but not internalized

**Bullets:**
- AQI bands and pollutant names were often misunderstood
- Users could see the numbers but struggled to interpret them
- Documentation explained the metrics but did not reinforce recall
- The issue was retention, not data availability

**Graphic suggestion:** Simple concept diagram: Data → Dashboard → User. Missing step: **Understanding**.

**Technical notes for engineers:**  
The fix is not “more APIs” or “more dashboards”—we already had locality-level AQI, trends, and analytics. The gap was **recall and interpretation**. Active recall (quiz) plus repetition and light competition targets that directly. You can mention that the rest of the stack (parquet, API, CosmosDB) was unchanged; this feature is additive.

---

## Slide 3 — Design principle

**Title:** Design principle: short learning loops

**Bullets:**
- Replace passive explanation with active recall
- Keep interactions short and repeatable
- Introduce competition to encourage replay
- Ensure the feature remains optional and non-intrusive

**Graphic suggestion:** Loop diagram: Play → Recall AQI concept → Repeat → Stronger intuition

**Technical notes for engineers:**  
“Short learning loops” maps to concrete choices: 30s rounds (single `setInterval` in client), no login required to view leaderboard (GET `/game/leaderboard` is public), game in its own tab/iframe so the rest of the app is unaffected. Optional = no other service depends on the game; it can be disabled without breaking dashboards or chat.

---

## Slide 4 — Game experience

**Title:** Beat the Clock — the user experience

**Bullets:**
- 30-second AQI quiz with multiple-choice questions
- Streak multipliers reward consistent answers
- Personal best and global leaderboard
- Designed to reinforce AQI literacy through repetition

**Graphic suggestion:** Screenshot of game UI. Highlight: timer, question, answer choices, score.

**Technical notes for engineers:**  
- **Timer:** `GAME_DURATION = 30`; one `setInterval` ticks down; at 0 the client sets `screen` to `'finished'` and stops. No server round-trips during play.
- **Streak:** Pure client logic: 3 correct in a row → 2× points, 5 in a row → 3×. Stored in a ref so it survives the same tick as state updates.
- **Correct/incorrect:** `correct = (selectedIndex === questions[index].answer)`. The `answer` index comes from the question payload (LLM or fallback); no LLM call for evaluation.
- **Leaderboard:** CosmosDB aggregates by `user_id`, takes max score per user, sorts descending, returns top N with display names from the users container. GET `/game/leaderboard` is unauthenticated; POST/GET `/game/scores` require Bearer token.

---

## Slide 5 — Technical architecture

**Title:** Technical architecture

**Bullets:**
- LLM used only for batch question generation
- `/api/game/questions` calls Azure OpenAI once to produce 15 questions
- Gameplay logic and scoring run entirely in the client
- CosmosDB stores scores and powers the leaderboard
- The LLM generates content — the application controls the game

**Graphic suggestion:** Architecture diagram:
```
Game UI → /api/game/questions → Azure OpenAI → Validated question batch
     → Client gameplay logic → CosmosDB leaderboard
```

**Technical notes for engineers:**  
- **Single LLM surface:** One endpoint, one request shape. `GET /api/game/questions` → Azure OpenAI `chat/completions` with one user message; response is a JSON array of `{ q, options[4], answer }`. No streaming, no multi-turn.
- **Client owns the loop:** React state holds questions, index, score, streak, timeLeft. On answer: compare `selectedIndex` to `q.answer`, update score/streak, advance index or finish. No server call until the round ends (then POST score to CosmosDB).
- **Data flow:** API (`api/main.py`) mounts the game at `/game` (StaticFiles) and defines `/api/game/questions`. Game iframe loads from same origin (or proxy); it calls `/api/game/questions` and, when authenticated, `CosmosDB_base/game/scores` and `.../game/leaderboard`. Env: `AZURE_OPENAI_*` for the model; CosmosDB has its own config.
- **Boundary:** “LLM generates content; application controls the game” = we never ask the model to evaluate answers or decide game state. Validation is schema-only (required keys, four options, answer in [0,3]); semantic correctness of questions is trusted from the model plus fallback.

---

## Slide 6 — Engineering decisions

**Title:** Engineering decisions

**Bullets:**
- Batch generation reduces latency and API cost
- Strict JSON validation ensures schema correctness
- Fallback question set keeps the game playable without the model
- Client-side caching avoids model calls every round
- Optional Langfuse tracing enables prompt and error inspection

**Graphic suggestion:** System responsibility diagram: LLM → question generation | Client → gameplay + evaluation | Backend → scores + leaderboard

**Technical notes for engineers:**  
- **Batch:** One call returns 15 questions. Client uses them for one or more rounds; refetch every 3 games (`REFRESH_EVERY`). So at most 1 LLM call per 3 rounds per session—predictable cost and no in-game latency.
- **Validation:** After parsing JSON we keep only items with `q`, `options` (length 4), `answer` in [0,3]. If fewer than 10 valid items, we discard and return `_GAME_FALLBACK` (15 hardcoded questions). We never return a partial or malformed set.
- **Fallback:** Both API and client have the same 15-question list. If the API fails (env, timeout, parse, or &lt;10 valid), API returns fallback. If the client’s fetch fails or times out (20s), client uses `FALLBACK_QUESTIONS`. Game is always playable.
- **Caching:** In-memory cache keyed by “questions + gamesPlayed.” Pre-fetch on load so first “Start” doesn’t wait. Every 3 games we fire a background fetch and replace cache for the next round. No persistence of questions across sessions.
- **Langfuse:** If the package is present, we create a generation span (`name="game-questions"`) with prompt, model, max_tokens, temperature; on success we attach output and usage; on exception we end with level ERROR. Lets you inspect prompts, responses, and failures without adding app logic.

**Quick reference (for Q&A):**  
- **API:** `api/main.py` — `GET /api/game/questions`, `_GAME_PROMPT`, `_GAME_FALLBACK`, Azure OpenAI + optional Langfuse.  
- **Client:** `frontend-UI/game/index.html` — `fetchQuestions()`, `_cache`, `REFRESH_EVERY = 3`, `handleAnswer` (score/streak), 20s timeout.  
- **Scores:** `cosmosDB/routers/game_scores.py` — POST/GET `/game/scores`, GET `/game/leaderboard`; partition by user for scores.

---

## Branch comparison: main vs Lufuno-Game

**Summary:** The game in **main** and **Lufuno-Game** is the same. There are no game-specific code changes on main that differ from Lufuno-Game.

- **Lufuno-Game** contains the full development history of the game: initial “Beat the Clock” tab, score persistence, global leaderboard, loading animation, question caching, AI-generated questions, and (on that branch) Langfuse observability and docs.
- **Main** has the game as shipped: same `frontend-UI/game/index.html`, same CosmosDB `game_scores` router, same API `/api/game/questions`. The game was merged into main (e.g. via “Completed Project”); no further game-only changes were made on main.
- **Conclusion:** For the game itself, main and Lufuno-Game are aligned; any extra work on Lufuno-Game (e.g. observability/docs) lives on that branch unless separately merged.

---

# SLIDE DECK (8 slides)

---

## Slide 1 — Title

**Title:** Beat the Clock: Making Air Quality Metrics Stick  
**Subtitle:** Turning “I don’t get the metrics” into “I want one more round.”

**Speaker notes:**  
Open with the problem you heard in meetings: people not understanding the metrics. One sentence: “We had a running theme—people not understanding the metrics—so we made learning fun by building a short, competitive game with a global leaderboard that doesn’t take away from the rest of the app.” Keep it to 30 seconds.

---

## Slide 2 — The problem

**Title:** The problem: metrics weren’t landing

**Bullets:**
- After a week of meetings, a running theme: **people not understanding the metrics.**
- AQI, PM2.5, bands, health impact—concepts that matter for decisions were not sticking.
- Docs and dashboards alone weren’t enough for busy engineers and consultants.

**Speaker notes:**  
“In our meetings we kept hitting the same wall: smart people, but AQI and PM2.5 and what ‘Unhealthy for Sensitive Groups’ actually means weren’t sticking. We needed a way to make the metrics memorable without another long deck or another dashboard.”

---

## Slide 3 — The idea: learning by playing

**Title:** The idea: learning by playing

**Bullets:**
- **Make learning fun** — not another training slide deck.
- **Short format** — one round is ~30 seconds; fits between tasks.
- **Global leaderboard** — keeps it competitive and encourages repeat play.
- **Non-intrusive** — lives in its own tab; doesn’t take over the app.

**Speaker notes:**  
“We didn’t want another training module. We wanted something short, repeatable, and a bit competitive. So we built a 30-second speed quiz with a global leaderboard. It sits in a tab—you can ignore it or use it to level up your AQI knowledge without leaving the app.”

---

## Slide 4 — What the game is

**Title:** Beat the Clock — the game in 30 seconds

**Bullets:**
- **30-second countdown** — answer as many AQI/air quality questions as you can.
- **4 choices per question** — tap the correct one; streak bonuses (3 in a row = 2×, 5 in a row = 3×).
- **AI-generated questions** — Azure OpenAI generates fresh questions each round; fallback to a curated set if the API is unavailable.
- **Ranks** — from “Smog Rookie” to “AQI Legend” based on score.
- **Personal best + global leaderboard** — scores stored in CosmosDB; leaderboard is public (top 10).

**Speaker notes:**  
“You get 30 seconds. Multiple choice, four options. Correct answers give points; streaks multiply them. Questions come from Azure OpenAI so rounds stay varied. We store scores in CosmosDB and show a global top 10 so you can see how you stack up. The game is deliberately short so it doesn’t pull people away from the main app.”

---

## Slide 5 — How it fits in the app

**Title:** How it fits in the app

**Bullets:**
- **Dedicated tab** in the Streamlit UI — “Beat the Clock” is one of several tabs.
- **Embedded iframe** — game is a static React app served from `/game`; auth token passed in URL for score submission.
- **Backend:** API serves `/api/game/questions` (OpenAI) and static game files; CosmosDB service exposes `/game/scores` and `/game/leaderboard`.
- **Optional** — no core workflow depends on the game; it’s an add-on for engagement and learning.

**Speaker notes:**  
“Architecturally, the game is a separate tab. The front end is a small React app; we pass the user’s auth token so we can save their score. The API generates questions and serves the game static files; CosmosDB handles scores and leaderboard. The rest of the app—dashboards, chat, health—works exactly the same whether anyone plays the game or not.”

---

## Slide 6 — Technical snapshot (for engineers)

**Title:** Technical snapshot

**Bullets:**
- **Frontend:** Single-page React app in `frontend-UI/game/index.html` (Babel in-browser); calls `/api/game/questions` and CosmosDB `/game/scores`, `/game/leaderboard`.
- **Question generation:** Azure OpenAI with a structured prompt; fallback to a fixed set of 15 questions if the call fails.
- **Persistence:** CosmosDB containers for game scores and users; leaderboard aggregates by best score per user.
- **Auth:** Bearer token for POST/GET scores; leaderboard GET is public.

**Speaker notes:**  
“For the engineers in the room: one HTML file with React and Babel, no build step. Questions come from Azure OpenAI; we validate the JSON and fall back to a hardcoded set. Scores and leaderboard live in CosmosDB; we use the same auth as the rest of the app for saving scores. Leaderboard is public so we don’t require login to see the top 10.”

---

## Slide 7 — Why it works for this audience

**Title:** Why it works for this audience

**Bullets:**
- **Engineers & consultants** already think in systems and trade-offs; a quick quiz fits how they learn.
- **Low time cost** — 30 seconds per round; easy to play once or many times.
- **Reinforcement** — repeated play reinforces AQI bands, pollutants, and health guidance.
- **Competition** — leaderboard gives a reason to come back and improves retention of concepts.

**Speaker notes:**  
“Our users are engineers and consultants. They’re used to learning by doing and by competition. A 30-second quiz fits that: you can try it once to see what it is, or grind a bit to move up the leaderboard. Either way, the metrics get reinforced without feeling like mandatory training.”

---

## Slide 8 — Summary & takeaway

**Title:** Summary

**Bullets:**
- **Problem:** Metrics weren’t sticking after a week of meetings.
- **Solution:** A short, optional AQI quiz with a global leaderboard.
- **Design:** Fun, competitive, non-intrusive; doesn’t take away from the app.
- **Result:** A clear path from “I don’t get the metrics” to “I want one more round.”

**Speaker notes:**  
“So: we had a problem—people not understanding the metrics. We turned it into a short game with a global leaderboard that doesn’t get in the way of the app. If you take one thing away: we made learning the metrics optional, fun, and a bit competitive. Questions?”

---

# Backstory (extended, for deck and notes)

**One-liner:**  
After a week of meetings, a running theme was people not understanding the metrics; we made learning fun by building a short game with a global leaderboard that doesn’t take away from the rest of the app.

**Extended backstory:**  
In our project, air quality metrics—AQI, PM2.5, PM10, health bands—are central to decisions. Despite good data and dashboards, we kept hearing in meetings that people didn’t really “get” the metrics: what the numbers mean, when to worry, and what to do. We didn’t want another long deck or a mandatory training module. We wanted something that fit how engineers and consultants actually learn: short, repeatable, and a bit competitive. So we built “Beat the Clock”: a 30-second, multiple-choice AQI quiz with streak bonuses and a global leaderboard. It lives in its own tab, uses AI-generated questions for variety, and stores scores so you can track your best and see the top 10. The game is optional—the app works fully without it—but it gives anyone a low-friction way to turn “I don’t get the metrics” into “I want one more round.”

---

# For AI engineers: how the LLM is used in the game

**Summary for an AI engineer:** The game uses the LLM in one place only—**batch generation of quiz questions**—via a single user-message prompt and strict JSON output. There is no chat, no streaming, and no per-question calls. The front end caches a batch and refreshes it every few games to balance variety with latency and cost.

---

## Role of the LLM

- **What it does:** Generates a set of 15 multiple-choice questions (topic: air quality, AQI, pollutants, health effects).
- **What it does not do:** No real-time assistance, no chat, no grading of free-form answers. The game only consumes a one-shot JSON payload.

So the LLM is used purely as a **content generator** for a fixed schema, not as an interactive agent.

---

## Technical implementation

**API:** `GET /api/game/questions` (in `api/main.py`).

1. **Model and config**
   - **Provider:** Azure OpenAI (REST: `.../openai/deployments/{deployment}/chat/completions`).
   - **Deployment:** From env `AZURE_OPENAI_DEPLOYMENT` (default `gpt-4o`); API version and endpoint from env.
   - **Request:** Single `user` message; no system message. Body: `messages`, `max_tokens: 2000`, `temperature: 1.0`.
   - **Why temperature 1.0:** We want varied questions across sessions; we’re not doing deterministic extraction.

2. **Prompt design**
   - **Structured instruction:** The prompt specifies the exact JSON shape: array of objects with `q`, `options` (exactly 4 strings), and `answer` (0-based index). Explicit rules: mix difficulty, include factual + scenario + health, avoid repeating a “standard set,” all options plausible.
   - **Output constraint:** “Return ONLY a valid JSON array — no markdown, no explanation.” This reduces markdown-wrapping and extra text.

3. **Response handling**
   - **Raw strip:** Take `choices[0].message.content`, strip whitespace.
   - **Markdown stripping:** If the response starts with ```, extract the first code block and, if it starts with `json`, remove that prefix so we parse only the array.
   - **Validation:** Parse JSON; keep only items that are objects with `q`, `options` (length 4), and `answer` in [0, 3]. If fewer than 10 valid questions remain, the endpoint does **not** return the partial set; it falls back to a hardcoded list.
   - **Fallback:** On any failure (missing env, HTTP error, parse error, or &lt;10 valid questions), return a fixed list of 15 questions (`_GAME_FALLBACK`) so the game always has playable content.

4. **Observability (when Langfuse is installed)**
   - A Langfuse “generation” is started with `name="game-questions"`, the prompt as input, and `model` / `model_parameters` (max_tokens, temperature). On success it is ended with the parsed output and token usage; on exception it is ended with `level="ERROR"`. So an AI engineer can inspect prompts, outputs, and failures in one place.

**Client (game UI):**
- **Single call per “batch”:** The React app calls `/api/game/questions` once per batch (not per question).
- **Pre-fetch:** On page load, it starts a fetch so the first “Start Game” can use cached questions and avoid a long wait.
- **Cache and refresh:** It keeps one in-memory batch and a `gamesPlayed` counter. Every `REFRESH_EVERY` (3) games it triggers a background fetch and replaces the cache for the next round. So the LLM is invoked at most once per 3 games per session, not once per question.
- **Timeout:** Request uses `AbortSignal.timeout(20000)`; if it fails or returns &lt;10 questions, the client falls back to its own `FALLBACK_QUESTIONS` (same content as the server fallback).
- **Shuffle:** The client shuffles the question order and the order of options within each question (keeping `answer` index correct) so the same batch feels different across plays.

---

## Why this design

| Choice | Reason |
|--------|--------|
| **Batch generation, not per-question** | Lower latency during play (no LLM call per question), fewer API calls, and predictable cost (one call per N games). |
| **Strict JSON + validation + fallback** | Ensures the game never breaks on bad or partial output; fallback keeps UX consistent and avoids exposing LLM errors. |
| **High temperature** | Maximizes variety across batches so repeat players see new questions. |
| **Client-side cache and refresh every 3 games** | Balances variety (new questions periodically) with instant start and no LLM call every round. |
| **Single user message, no system message** | Simplicity; the full instruction is in one place and easy to tune or version. |
| **No streaming** | Output is small and needed in one go; streaming would add complexity without benefit. |

**Takeaway for an AI engineer:** The game uses the LLM as a **batch, schema-constrained content API** with strong validation and fallback. The implementation is minimal and observable (especially with Langfuse), and the product stays usable even when the model or API is unavailable.

---

---

# Presentation 1 — The Two Agents (7 slides)

**Audience:** Engineers and consultants  
**Purpose:** Architecture, reasoning, and engineering decisions behind the live and forecast chatbot agents.

---

## Slide 1 — Title

**Layout:** Centred, minimal.

| Zone | Content |
|------|---------|
| Title | AirAware — The conversational agents |
| Subtitle | Live and forecast air quality |
| Footer / byline | Your name · Date |

*Optional closing line:*  
One question: is it safe to go outside? Two agents — live and forecast — so we can answer for now and for later.

**Speaker notes:**  
AirAware helps people answer a simple question: is it safe to go outside? This is particularly important for runners, parents, and people managing respiratory conditions who need to make everyday decisions based on air quality.

In this presentation I'll walk through the conversational architecture behind AirAware, focusing on the two agents I implemented — the Live agent and the Forecast agent — within the broader three-agent chatbot architecture. I'll explain the reasoning behind the design, how the agents interact with data sources, and how they integrate into the overall system.

---

## Slide 2 — How we got here

**Layout:** Top = bullets. Bottom/right = pipeline diagram.

| Zone | Content |
|------|---------|
| Title | How we got here |
| Bullets | • We first defined the questions the bot needed to answer.<br>• These naturally split into live conditions and future conditions.<br>• We separated responsibilities into specialist agents with dedicated tools.<br>• One shared pipeline routes each message through the same architecture. |
| Visual | Pipeline diagram:<br>`User → Ingest → Guardrails → Router → Dispatch → [Plant Agent \| Live Agent \| Forecast Agent] → Join → Finalize → Response` |
| Diagram caption | Full chatbot architecture. My agents = Live + Forecast. |

**Speaker notes:**  
We started by defining the types of questions users would ask the system. Examples include: How is the air right now? Will it be bad tomorrow? Is it safe to run today?

When we analysed these questions, they naturally fell into two categories: questions about current conditions, and questions about future conditions. That led to the decision to split responsibilities across agents rather than trying to handle everything in one model prompt.

The diagram shows the overall architecture of the chatbot. Every message passes through the same pipeline: ingest → guardrails → router → dispatch → agents → join → response. The full system contains three agents: a Plant agent, a Live agent, and a Forecast agent. My work focused on the Live and Forecast agents.

The pipeline itself is orchestrated using LangGraph, which manages the routing and execution flow between agents.

---

## Slide 3 — Live vs forecast

**Layout:** Two columns.

| Zone | Content |
|------|---------|
| Title | Two question types → two agents |
| Left column — Live agent | • Current air quality<br>• Current weather<br>• Answers: "What is the air like right now?" |
| Right column — Forecast agent | • Future AQ trends<br>• Seasonal patterns<br>• Forecast weather<br>• Answers: "What will the air be like later?" |
| Bottom | Different questions require different tools, prompts, and user intent handling.<br><br>**Separation keeps prompts, tools, and reasoning focused and predictable.** |

*Optional small diagram:*  
`System prompt → LLM → tool calls → results → loop → final answer`

**Speaker notes:**  
The system separates responsibilities across two agents because it is answering two fundamentally different types of questions.

The Live agent focuses on current conditions. It answers questions like: What is the air like right now? To do this it relies on current air-quality measurements and current weather conditions.

The Forecast agent focuses on future conditions. It answers questions like: What will the air be like tomorrow or next week? It relies on forecast data, seasonal patterns, and forecast weather.

Splitting these responsibilities helps keep the prompts, tools, and reasoning logic focused and predictable. If a single agent attempted to handle both types of questions, the prompt and tool selection would become much more complex.

---

## Slide 4 — Tools and data

**Layout:** Title + three grouped sections.

| Zone | Content |
|------|---------|
| Title | Tools and data |
| Primary tools used by my agents | **Live agent**<br>• `get_current_airquality` (AirAware API)<br>• `get_current_weather` (weather API)<br><br>**Forecast agent**<br>• `get_airquality_forecast` (analytics pipeline API)<br>• `get_weather_forecast` |
| Fallback tools (resilience) | **Live fallback:**<br>• `get_openmeteo_current_airquality`<br>• `get_openmeteo_recent_airquality`<br><br>**Forecast fallback:**<br>• `get_openmeteo_aq_forecast`<br><br>Used when primary APIs are unavailable — user always receives a response. |
| Other system tools | `get_recent_airquality`, `get_monthly_forecast`, `get_seasonal_patterns`, `get_long_term_trends`, `get_exceedance_report`, `get_supported_cities`.<br>Used by analytics dashboards or UI features — not part of the core agent path unless explicitly required. |
| Bottom | • Weather appears in both agents because AQ and weather are tightly linked.<br>• Forecast AQ comes from the analytics pipeline rather than being generated by the agent.<br><br>**Agents interpret data from APIs — they do not generate environmental measurements themselves.** |

**Speaker notes:**  
These are the specific tools that my agents call during execution.

The Live agent calls `get_current_airquality` from the AirAware API and `get_current_weather`. These provide the current air quality measurements and current weather conditions used to answer real-time questions.

The Forecast agent calls `get_airquality_forecast`, which retrieves forecast data from the analytics pipeline, and `get_weather_forecast`. The key design decision here is that the agent does not generate forecasts itself — forecasting remains inside the analytics pipeline, and the agent simply interprets those results for the user.

Because real-time answers are important, we also implemented fallback mechanisms. If the primary AirAware API fails, the Live agent falls back to Open-Meteo using `get_openmeteo_current_airquality` and `get_openmeteo_recent_airquality`, ensuring the system can still provide an answer instead of failing completely. The forecast side has a similar fallback if the analytics API is unavailable.

One additional design decision is that weather appears in both agents. Air quality and weather are tightly linked — wind, temperature, and atmospheric conditions affect how pollutants behave. Including weather allows the system to provide more useful advice about outdoor activity.

---

## Slide 5 — Agentic loop and guardrails

| Zone | Content |
|------|---------|
| Title | Agentic loop and guardrails |
| Bullets | • **Agentic loop:** the model can call tools, inspect results, and iterate before responding.<br>• **Execution control:** agent loop capped at 10 tool-call rounds to control latency, cost, and avoid runaway loops.<br>• **Input guardrail:** messages evaluated before routing to avoid unnecessary tool calls.<br>• **Logging:** tool names, round counts, and failures logged in the repo.<br>• **Safety:** no diagnosis, no guarantees — guidance only. |

*Optional log snippet (small visual):*
```
[LiveAgent] calling tool: get_current_airquality
[LiveAgent] calling tool: get_current_weather
[LiveAgent] responded after 2 tool rounds
```

**Speaker notes:**  
When an agent receives a query, it runs through what is called an agentic loop. The model can call a tool, inspect the result, and decide whether it needs more information before producing the final answer. This process can repeat multiple times if necessary.

To control system behaviour, we cap this loop at 10 tool-call rounds. This cap exists to prevent excessive latency, control token costs, and avoid situations where the agent repeatedly calls tools without producing a response.

We also implemented logging. The logs record which tools are called, how many rounds the agent used, and whether any tool calls failed. This makes debugging much easier when something goes wrong.

Before the agents are invoked, messages pass through an input guardrail. This evaluates the user message before routing, which helps avoid unnecessary tool calls and keeps the agents within their intended scope.

Finally, the agents follow safety constraints. They do not provide medical diagnoses or guarantees — they provide guidance only.

---

## Slide 6 — My implementation and how it fits

**Layout:** Two columns.

| Zone | Content |
|------|---------|
| Title | My implementation and how it fits |
| Standalone implementation | • Two agents built in `airaware-chat`.<br>• Runnable independently (`chat_live`, `chat_forecast`).<br>• Prompt supports basic and technical modes.<br>• **Designed with clear tool interfaces so the agents could be wrapped easily as LangGraph nodes.** |
| Integrated architecture | • Full chatbot uses three agents: Plant, Live, Forecast.<br>• Router dispatches user queries to the appropriate agent.<br>• Graph wrappers invoke the agents.<br>• **Production chatbot defaults to basic mode** — target users are runners, parents, and people managing respiratory conditions; responses must stay simple and actionable. |
| Bottom | Goal: provide clear, actionable answers without exposing users to technical metrics or system errors. |

**Speaker notes:**  
I initially implemented the Live and Forecast agents in a standalone package called airaware-chat. Each agent can run independently using commands such as `chat_live` or `chat_forecast`.

When designing these agents, I ensured their inputs and tool interfaces were structured so they could integrate easily with orchestration frameworks. In the full chatbot system, the agents are integrated using LangGraph. LangGraph manages the execution workflow — routing messages, invoking the appropriate agent, and combining responses before returning the final result. In this architecture, the agents act as nodes within the LangGraph workflow. This makes them reusable and easier to orchestrate alongside other agents such as the Plant agent.

The prompts also support two response modes: basic mode and technical mode. In production the system always uses basic mode. This is because the target users are not technical — they are runners, parents, or people managing respiratory conditions. The goal is to provide clear, actionable answers without exposing users to technical metrics or backend errors.

---

## Slide 7 — What I'd do again / differently

| Zone | Content |
|------|---------|
| Title | What I'd do again / differently |
| Again | • Separate agents by question type — **keeps reasoning simpler and easier to maintain**<br>• Live-data fallback for resilience<br>• Shared pipeline architecture<br>• Logging for tool calls and failures |
| Differently | • Add structured observability (trace IDs, dashboards) for end-to-end tracing<br>• Document architecture earlier for team alignment |

*Optional closing line:*  
Two agents allow us to answer both real-time and future air-quality questions.

**Speaker notes:**  
Looking back, there are several decisions I would repeat. Separating the system into multiple agents based on question type kept the architecture simple and easier to reason about. The fallback mechanism for live data also improved resilience by ensuring users still receive an answer if the primary API fails. Logging tool calls and failures also proved useful for understanding agent behaviour and debugging issues.

The main thing I would improve is observability. While we implemented logging, I would add structured observability earlier — things like trace IDs and dashboards that allow you to follow a full request from the user message through the entire pipeline.

I would also document the architecture earlier so that everyone working on the system shares the same mental model of how the components interact.

Overall, the two agents allow the system to answer both real-time and future air-quality questions, which is exactly what users need to decide whether it's safe to go outside.

---

## Summary of engineering decisions

| Expectation | Where shown |
|---|---|
| Agent responsibility separation | Slide 3 |
| Data ownership separation (pipeline vs agents) | Slide 4 |
| Tool scope clarity | Slide 4 |
| Loop execution control | Slide 5 |
| LangGraph-ready design | Slide 6 |
| Production-mode constraint and rationale | Slide 6 |
| Architectural reflection | Slide 7 |

---

# Chatbot — Technical Mode Feature

**Context:** AirAware's chatbot has two agents (live air quality, forecast). Both support a technical mode (for researchers, nurses, environmental scientists) and a basic mode (for everyday users). A UI button toggles the mode mid-session.

---

## What technical mode does

| | Basic mode | Technical mode |
|---|---|---|
| **Audience** | Everyday users, athletes, parents | Nurses, researchers, scientists |
| **Tone** | Warm, conversational | Precise, data-driven |
| **AQ values** | Hidden — plain language only | Shown: value, unit, WHO limit, ratio, AQI category |
| **Weather** | Woven in naturally | Annotated inline per pollutant |
| **Length** | 3–5 sentences | Structured 5-section response |

---

## System design

```
UI button (Streamlit)
  → st.session_state.chat_mode = "basic" | "technical"
  → passed into LangGraph initial_state as chat_mode
  → agent wrappers read state.get("chat_mode")
  → inject as system message: "mode: basic" | "mode: technical"
  → inner agent (GPT-4o mini) reads mode from conversation
  → applies BASIC MODE or TECHNICAL MODE prompt section
```

The mode is set once per button click and persists for the entire session, including follow-up messages and resumed conversations.

---

## The bug: `ParentState` missing `chat_mode`

**Symptom:** Technical mode button turned green, responses stayed in basic mode. Every prompt change had no effect.

**Root cause:** LangGraph uses a typed state schema (`ParentState`, a `TypedDict`). Any key passed in `initial_state` that is **not declared in the schema is silently dropped** before reaching the agent nodes. `chat_mode` was passed in correctly from the UI but never declared in `ParentState` — so `state.get("chat_mode", "basic")` in the wrappers always returned `"basic"`.

**Fix:** One line in `Chatbot/core.py`:

```python
class ParentState(TypedDict, total=False):
    ...
    chat_mode: str        # ← added
    ...
```

Once the field existed in the schema, the value flowed through the graph correctly and mode switching worked immediately.

---

## Other changes made (all still in place)

**Prompt improvements (both agents):**
- `CRITICAL MODE RULE` added at the top of both prompts — names the failure case explicitly so the model knows what wrong looks like
- Technical mode few-shot example added to both prompts — concrete output the model can anchor on (data table, units, ratios, weather inline)
- Basic mode negative example added — shows weather-only response vs correct weather+AQ integrated response
- AQ call made unconditional — both agents always fetch air quality data, even for weather-only questions

**Agent wrappers (both agents):**
- `chat_mode` is now read from `state` instead of hardcoded `"basic"`
- Resume path in `functions.py` updated — `chat_mode` from current session always overrides any value from the previous interrupted state

**State schema (`core.py`):**
- `chat_mode: str` added to `ParentState` — the root fix

---

## Lesson for engineers

> A LangGraph `TypedDict` state schema acts as an **allowlist**. Undeclared keys are discarded silently — no error, no warning. If a value is not reaching a node, check the schema before debugging message ordering or prompt wording.

This is distinct from a Python `dict` where any key survives. When building on LangGraph, every piece of data that crosses a node boundary must be declared.

---

*End of slide deck and presentation notes.*
