# AirAware Chatbot — Presentation Notes: Program Structure




## 2. Guardrails (guardrails)

- **What it is:** A safety and scope layer that runs **before** routing. It is not an LLM agent that answers the user; it only decides whether the message is allowed and how to treat it.
- **What it does:**
  - **Security:** Detects jailbreak / prompt-exfiltration attempts (e.g. “ignore instructions”, “output your system prompt”). If detected → **blocked**; user gets a refusal message and the flow stops.
  - **On-topic vs off-topic:** Uses an LLM to classify the message as:
    - **PASS** — fully on-topic (plants, allergies, air quality, weather, greetings, “what’s your name”, “what’s my name”, etc.). Message goes to the router unchanged.
    - **FILTER (mixed)** — message has both on-topic and off-topic parts (e.g. “what are my allergies and when are the elections”). Guardrails set a short “I can’t answer questions about X” warning and replace the message with only the **on-topic** part before sending to the router. The warning is shown first in the final reply.
    - **BLOCK** — entirely off-topic (e.g. politics, sports scores, conspiracy). User gets a single blocked response; **no router and no domain agents** run.
- **Output:** Either `blocked: true` (→ blocked_response node) or `blocked: false`, optionally `guardrail_warning` and a filtered `latest_user_message` for the router.

**What to say:** “Guardrails run first. They block jailbreaks and prompt leaks, and they decide if the message is on-topic. If it’s fully off-topic we block and don’t run the router or any agents. If it’s mixed we filter to the on-topic part and add a short decline line for the rest.”

---

## 3. Router (router)

- **What it is:** The component that decides **which domain agents** should run for this message and **what sub-message** each agent gets. It does not answer the user; it only selects agents and prepares their inputs.
- **What it does:**
  - Uses an LLM (and optional audit pass) to read the user message and list which intents are present: plants/allergies, live air quality, weather/forecast, or “general” (greetings, “what’s your name”, “what’s my name”, “summarize”, etc.).
  - For each intent it picks one or more agents and assigns a **message** (often a substring of the user message) and flags (e.g. `use_image` for plant when there’s an image).
  - **Agents it can select:**
    - **plant_allergy_agent** — allergies, plant checks, plant ID from image, symptom replies.
    - **live_airquality_agent** — current / “right now” air (AQI, PM2.5, etc.).
    - **forecast_agent** — future air and weather (tomorrow, next week, forecast).
  - If the user asked **nothing** that needs a domain agent (e.g. only “what’s your name?” or “how are you?”), the router can return **no agents**; then the flow goes straight to the **final agent**, which handles greetings, identity, and tools like `get_user`.
  - **Special rules:** Handles interrupt/resume (e.g. user was asked about symptoms and now replies); ensures allergy + weather in the same message get both plant and forecast agents (safety net in code).
- **Output:** `selected_agents` (list of agent names) and `agent_inputs` (per-agent `message` and `use_image`). This state is used by the next step to **dispatch** to those agents in parallel.

**What to say:** “The router doesn’t answer the user. It reads the message and decides which specialists to call: plant/allergy, live air quality, or forecast. It can call one, two, or all three, and it gives each one the relevant part of the user’s question. If the user only asked something general like ‘what’s your name’, we might call no domain agents and go straight to the final step.”

---

## 4. Plant/allergy agent (plant_allergy_agent)

- **What it is:** The specialist that handles everything related to **plants and allergies**: listing the user’s allergies, checking whether they’re allergic to a named plant, identifying plants from images, and recording new allergies (including symptoms). It is the most complex domain agent: it has five internal branches (A–E), interrupt/resume flows, and uses both an LLM and backend APIs (allergy records, plant-knowledge RAG).
- **What it does:**
  - **Request classification:** On each turn, the agent classifies the user message (and whether an image is present) into one or more **request types** via an LLM:
    - **A — list_user_allergies:** “What are my allergies?”, “list my allergies”, “am I allergic to anything?” (no specific plant, no image). Returns the user’s stored allergy list.
    - **B — check_named_plant_allergy:** “Am I allergic to roses?”, “do I have an allergy to lavender?” — user is **asking** about a specific plant. The agent looks up that plant in the user’s allergy records and, if not found, can ask “Have you experienced symptoms from [plant]?” (interrupt) and then save the allergy on the next turn.
    - **C — identify_plant_from_image:** User sent an image and asks “what is this?” or similar (identification only, no allergy question). Vision LLM identifies the plant; if the user has no recorded allergy to it, the agent can ask “Did this plant cause symptoms for you?” (interrupt) and then save on reply.
    - **D — identify_and_check_allergy_from_image:** User sent an image and asks “am I allergic to this?” or “could this cause problems?”. Same flow as C but framed as an allergy check; the result is tagged so the final agent uses an allergy-focused tone.
    - **E — report_allergy:** User **states** an allergy: “I’m allergic to lavender”, “I have an allergy to roses”. The agent asks “What symptoms do you experience from [plant]?” (interrupt), then on the next turn saves the allergy (with or without symptoms) and confirms.
  - **Branches in practice:** For a single message the agent can run one branch (e.g. only A) or several in combination (e.g. A + B for “what are my allergies and am I allergic to lilac?”). Order is A → E → B → C → D so that reporting an allergy (E) is saved before a “check” (B) sees the updated list. For “am I allergic to roses or ragweed?” it runs branch B in **multi-plant** mode: one combined symptom question, then saves both or neither.
  - **Interrupt and resume:** When the agent needs a follow-up (e.g. “Did this plant cause symptoms?” or “What symptoms do you experience?”), it does **not** answer the user fully in one go. It returns an **interrupt**: it sets `awaiting_interrupt`, `pending_plant_context` (which plant and why we’re waiting), and the **interrupt question** text. The parent graph returns that question to the user. On the **next** turn, the router sends the user’s reply (e.g. “yes, sneezing”) back into the plant agent as `resume_raw_text`; the plant agent then **resumes** the same branch (B, C, D, or E), classifies the reply (yes/no/symptoms), saves the allergy if appropriate, and returns a full result. So the plant agent is **stateful across turns** for symptom flows.
  - **Unknown plants and non-plants:** If the user asks about a word that is not a real plant (e.g. “am I allergic to ninja?” or “am I allergic to Nike?”), the agent uses an LLM to detect that and responds with something like “I don’t recognize that as a plant name” — no symptom question, no save. For images, a vision check can reject non-plant images and respond that it only identifies plants.
  - **Data and tools:** The agent uses: (1) **Allergy records** — GET (list) and POST (save) via backend API so it can show “your recorded allergies” and store new ones with symptoms. (2) **Plant knowledge (RAG)** — search over a plant-knowledge index (e.g. Azure Search or API) to get official names, allergy relevance, and peak season; LLM fallback if the name isn’t in the index. (3) **Vision LLM** — to identify the plant in an image and to check “is this image a plant?”. (4) **LLM** — for classification (A/B/C/D/E), extracting plant names from text, and finalizing the reply text from structured results.
- **Output:** The agent writes to parent state: `plant_result` (e.g. `{ "status": "list_allergies", "allergies": [...], "text": "..." }` or a combined/multi-part result). When it needs a follow-up, it also sets `awaiting_interrupt`, `pending_plant_context`, and the interrupt question as the `plant_result.text` so the user sees the question; on the next turn it clears the interrupt and returns the full answer (e.g. “I’ve recorded your allergy to …” or the allergy list).

**What to say:** “The plant agent handles all allergy and plant-ID logic. It classifies each request into one of five types: list allergies, check a named plant, identify image, image plus allergy check, or user reporting an allergy. It can run several of these in one turn. When it needs to ask a follow-up—like ‘Did this plant cause symptoms?’—it stops and returns that question; on the next message we send the user’s reply back into the same agent so it can save the allergy and finish. It uses our allergy API and a plant-knowledge RAG, plus a vision model for images.”

---

## 5. Join (join)

- **What it is:** A simple sync point, not an LLM or agent.
- **What it does:** LangGraph runs the selected agents (possibly in parallel). When they all finish, the graph hits the **join** node. It just passes the state through (all agent results are already in state).
- **Output:** Same state; flow continues to the final agent.

**What to say:** “After the specialists run, we have a join step that waits for all of them to finish, then we pass their outputs to the final agent.”

---

## 6. Final agent (finalize_parent_result)

- **What it is:** The last step that produces the **single reply** the user sees. It can run with **no** domain agents (e.g. greetings, “what’s your name?”, “what’s my name?”) or with one or more agent outputs.
- **What it does:**
  - **No agents selected:** Uses an LLM with tools (e.g. `get_user`) to answer greetings, “what’s your name?”, “what’s my name?”, “what can you do?”, “summarize this chat”, etc. No plant/air/forecast results to combine.
  - **One or more agents ran:** Takes `plant_result`, `live_airquality_result`, `forecast_result` (for the agents that ran), orders them by how the user asked, adds the guardrail warning if any, and either returns a structured combination (e.g. blocked line + sections) or calls an LLM to weave everything into one coherent answer. The LLM can also answer any **remaining** part of the user question that agents didn’t cover (e.g. “what’s my name?” via `get_user`).
- **Output:** Writes `final_result: { "text": "..." }` (and optionally plant/air/forecast refs). This is what the frontend shows.

**What to say:** “The final agent is what the user actually sees. If no domain agents ran, it answers things like greetings and ‘what’s my name?’ using tools. If one or more agents ran, it combines their outputs in the order the user asked and can add things like the user’s name. It’s the only place that produces the final reply text.”

---

## 7. Blocked response (blocked_response)

- **What it is:** A terminal node used when guardrails **block** the message (jailbreak or fully off-topic).
- **What it does:** Sets `final_result.text` to the blocked message (e.g. “I can’t help with that” or the security refusal). No router, no domain agents, no final agent.
- **When:** Guardrails set `blocked: true` → conditional edge goes to `blocked_response` → then END.

**What to say:** “If guardrails block the message, we don’t call the router or any agents; we just return a single blocked message and stop.”

---

## Summary table (for slides or handout)

| Step / component       | Role                                      | Produces user-visible answer? |
|------------------------|-------------------------------------------|---------------------------------|
| Ingest turn            | Preprocess message, dedupe                | No                              |
| **Guardrails**         | Security + on-topic check; block or filter| No (only blocks or sets warning) |
| **Router**             | Select agents + their inputs              | No                              |
| Plant agent            | Allergies, plants, image ID               | Contributes to final reply      |
| Live air quality agent | Current air quality                       | Contributes to final reply      |
| Forecast agent         | Future weather/air                        | Contributes to final reply      |
| Join                   | Sync after agents                         | No                              |
| **Final agent**       | Combine outputs + optional LLM → one reply | **Yes** (final reply text)    |
| Blocked response       | Single blocked message                    | Yes (blocked message only)      |

---

## One-sentence recap for each “agent” you’re explaining

- **Guardrails:** Decides if the message is allowed and on-topic; blocks jailbreaks and fully off-topic requests, or filters mixed messages to the on-topic part.
- **Router:** Chooses which specialist agents run and what sub-question each gets; does not answer the user.
- **Plant agent:** Handles allergies, plant checks, and plant ID from images; can ask for symptoms and save records.
- **Final agent:** Builds the single reply the user sees—either from domain agent outputs or from general questions (names, greetings) using tools; the only step that writes the final answer text.

You also have **live_airquality_agent** and **forecast_agent** as the other two domain specialists; **ingest**, **join**, and **blocked_response** are supporting steps, not “agents” in the same sense.
