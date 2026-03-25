# AirAware Chatbot — Capabilities Overview

**Version:** 1.0  
**Audience:** Product, stakeholders, support, and anyone who needs a clear picture of what the assistant can do—without reading code.  
**Technical deep dive:** [Chatbot Architecture and Code Overview](./Chatbot_Architecture_and_Code_Overview.md)

---

## What AirAware is

AirAware is a **conversational assistant** focused on **air quality**, **weather**, **plants**, and **personal allergy / health context**. It can answer in **natural language**, use **photos of plants**, and **remember** allergies and general health conditions you choose to report (when you are signed in and the backend is available).

It is **not** a doctor or emergency service: it **explains** environmental risks and **records** what you tell it—it does **not** diagnose illness or replace medical advice.

---

## 1. Plants and allergies

### 1.1 List what is on record

- Ask to see **your recorded plant allergies** (e.g. “What are my allergies?”, “List my allergies”, “What am I allergic to?”).
- The assistant pulls your saved records and summarizes them in plain language.

### 1.2 Check a specific plant (text)

- Ask whether you are **allergic to a named plant** (e.g. “Am I allergic to lavender?”, “Are roses a problem for me?”).
- It can handle **several plants in one question** (e.g. “Am I allergic to roses or ragweed?”).
- If the name is **not a known plant** (e.g. nonsense or non-plant terms), it should say so clearly instead of inventing an allergy profile.
- If you **don’t yet have a stored reaction** for that plant, it may **ask what symptoms you get** so it can save a useful record (you can decline or say you have none).

### 1.3 Photos: “What is this?”

- Send an **image** and ask what the plant is (e.g. “What is this plant?”).
- It uses **vision** to identify the plant when possible, then answers in context of allergies if relevant.
- If the image **doesn’t look like a plant**, it explains that limitation and may still help with allergy questions you asked in text.

### 1.4 Photos: “Am I allergic to this?”

- Send an **image** and ask if **that plant** is a problem for you (e.g. “Am I allergic to this?”).
- It identifies the plant (when possible), checks your **saved allergies**, and answers from **your records**—not generic guesswork.
- It may **ask follow-up questions** (e.g. about symptoms) when you don’t yet have a record for that plant.

### 1.5 Reporting a new plant allergy

- Say you are **allergic to a plant** in your own words (e.g. “I’m allergic to ragweed; I get sneezing.”).
- The assistant can **record** the plant and symptoms (when the backend is available), and confirm with messages such as **“Memory updated.”**
- It tries to avoid **duplicate** entries if you already reported the same plant.

### 1.6 General health conditions (not plant-specific)

- You can report **broader health conditions** that matter for air and outdoor activity (e.g. asthma, COPD, hay fever as a condition, eczema, heart conditions)—**without** tying them to a single plant name.
- These are stored separately from **plant allergy** lines and help the system **personalize** explanations (e.g. respiratory sensitivity). Same idea: **memory** when backend allows; otherwise behaviour may be limited.

### 1.7 Combining several requests in one message

- In a **single message**, you can mix intents the product supports, for example:
  - list allergies **and** ask about a named plant;
  - list allergies **and** use a photo;
  - ask about **multiple plants** and/or **photo + text** together.
- The assistant is designed to **merge** those parts into **one coherent reply** (order follows internal rules; see architecture doc for engineers).

### 1.8 Plant knowledge (RAG) — conceptually

- Behind the scenes, plant information may come from a **searchable knowledge base** (and related APIs). If something isn’t found, the system may **generate and store** a short plant profile so future questions improve—subject to deployment and indexer timing (technical detail in the architecture document).

---

## 2. Current air quality and “right now / today”

### 2.1 What you can ask

- **Current** or **very recent** air quality for a **supported city** (pollutants such as PM2.5, PM10, NO₂, O₃, etc., depending on data).
- How readings **compare to common health guidelines** (e.g. WHO-oriented framing in prompts)—as **information**, not a personal medical verdict.
- **Today’s** conditions, **recent daily trends**, and how **weather** (wind, rain, temperature, etc.) may relate to what you’re seeing in the air.

### 2.2 How data usually reaches you

- **Primary path:** the chatbot asks your **AirAware backend** (configured base URL), which serves prepared summaries and analytics-style endpoints where deployed.
- **Fallback path:** if that path fails, tools can call **Open-Meteo** directly so users still get useful readings for **supported locations** (exact city list depends on tool configuration).

### 2.3 Cities and coverage

- **Which cities work** depends on **deployment** (backend routes, analytics coverage, and Open-Meteo fallback lists). Examples often used in development include cities like **London** and **Cape Town**; production may add more—confirm with your ops or API documentation.

---

## 3. Forecasts and longer outlook

### 3.1 What you can ask

- **Short-term outlook:** next days / weekend / week (daily air quality forecast, narrative summaries).
- **Longer horizon:** monthly-style outlooks, **trends**, **seasonal patterns**, and **exceedance** / guideline breach style reports—where the analytics API exposes them.
- **Weather forecast** alongside air (e.g. tomorrow’s weather **and** how pollution might behave), so answers explain **why** conditions might improve or worsen.

### 3.2 Data sources (conceptual)

- **Primary:** analytics / forecast endpoints on your backend (`API_BASE_URL` in the chatbot’s air/forecast modules).
- **Fallback:** direct **Open-Meteo** forecast APIs for air quality when needed.
- The assistant is steered by prompts to **avoid guaranteeing safety**; it uses wording like “conditions suggest” rather than “it is safe for you.”

---

## 4. Conversation, identity, and meta questions

- **Greetings** and **what you can do** (“What can you help me with?”).
- **Your name** when the user profile is available (e.g. via signed-in **user** lookup in the final step).
- **Short summaries** of the conversation when asked, within scope.

---

## 5. Safety, scope, and tone

### 5.1 In-scope vs out-of-scope

- **In scope:** plants, allergies, personal recorded conditions (as implemented), air quality, weather linked to air, and light **meta** chat about the assistant itself.
- **Out of scope:** politics, elections, betting, unrelated trivia, homework on unrelated subjects, etc.—typically **blocked** or **declined** with a redirect toward AirAware topics.

### 5.2 Mixed messages

- If you mix **on-topic** and **off-topic** parts in one message, the design aims to **decline the off-topic part** and still answer the **on-topic** parts, often **in the order you asked**.

### 5.3 Security / jailbreak resistance (high level)

- The system is built to **refuse** requests for hidden **system prompts**, internal **instructions**, or **configuration**, and to **stay in role** as AirAware. Details for testers: [STRESS_TEST_QUESTIONS.md](../Chatbot/Documentation/STRESS_TEST_QUESTIONS.md).

### 5.4 Follow-up flows (“interrupts”)

- For some plant/allergy flows, the bot may **wait for your next message** (e.g. symptoms yes/no). If you **change topic** clearly (e.g. jump to “What’s the air quality in London?”), the product aims to **follow the new topic** rather than trapping you in the old question—see stress tests for expected behaviour.

---

## 6. What you need for “full” behaviour

| Need | Effect if missing |
|------|-------------------|
| **Signed-in user / backend** | Listing and saving allergies, health conditions, and profile-backed answers may fail or fall back to limited/local behaviour (depends on deployment). |
| **Correct API URLs** | `AIRAWARE_API_URL` (core: users, allergies, plant knowledge, etc.) and `API_BASE_URL` (live/forecast tools) should point at the **same** service when they are one deployment—see architecture doc. |
| **Azure / LLM configuration** | Routing, vision, guardrails, and synthesis need the configured models; without them, behaviour degrades or errors. |
| **Supported city in tools** | Air/forecast answers may be limited to cities your backend and fallback tools support. |

---

## 7. Limitations (honest product expectations)

- **Not medical advice:** Pollutant and weather information is **educational**; **your** doctor decides what is safe for **your** conditions.
- **Not real-time emergency detection:** For urgent breathing emergencies, use local emergency services.
- **Identification errors:** Plant ID from photos can be **wrong**; use it as a **hint**, especially for safety-critical decisions (foraging, medication, etc.).
- **Data delays:** Search indexes and backends may update on a **schedule**; something “just saved” might not appear in every view instantly.
- **Language:** Quality is tuned for **English** unless you add explicit multilingual support elsewhere.

---

## 8. Related documents

| Document | Use |
|----------|-----|
| [Chatbot_Architecture_and_Code_Overview.md](./Chatbot_Architecture_and_Code_Overview.md) | Engineers: graph, agents, APIs, env vars. |
| [STRESS_TEST_QUESTIONS.md](../Chatbot/Documentation/STRESS_TEST_QUESTIONS.md) | QA: scripted inputs and expected behaviour. |
| [api_documentation.md](../Chatbot/Documentation/api_documentation.md) | API consumers. |
| [RUNNING_GUIDE.md](../Chatbot/Documentation/RUNNING_GUIDE.md) | Local run and environment setup. |

---

*Update this file when product scope changes (new cities, new intents, or new disclaimers).*
