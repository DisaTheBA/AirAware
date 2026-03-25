# AirAware Chatbot — Running Guide

This guide explains how to run the AirAware Chatbot, authenticate, use slash commands, and test all capabilities. It is intended for developers and testers from other branches who need to run and validate the system.

---

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Starting the APIs](#starting-the-apis)
3. [Starting the Chatbot](#starting-the-chatbot)
4. [Authentication](#authentication)
5. [Slash Commands](#slash-commands)
6. [Input Format](#input-format)
7. [Test Questions by Agent](#test-questions-by-agent)
8. [Forecast Agent Implementation](#forecast-agent-implementation)
9. [Troubleshooting](#troubleshooting)

---

## Prerequisites

- **Python 3.10+**
- **Project root `.env`** configured (see [Environment Variables](#environment-variables))
- **Both APIs running** (Air Quality on 8000, CosmosDB on 8001)

### Environment Variables

The Chatbot loads configuration from the **project root** `.env` file. Ensure the following are set:

| Variable | Description | Example |
|----------|-------------|---------|
| `AIRAWARE_API_URL` | CosmosDB API base URL | `http://127.0.0.1:8001` |
| `FOUNDRY_EMBEDDINGS_ENDPOINT` | Azure OpenAI endpoint | `https://your-resource.cognitiveservices.azure.com` |
| `FOUNDRY_EMBEDDINGS_KEY` | Azure OpenAI API key | `your-key` |
| `AZURE_OPENAI_DEPLOYMENT` | Model deployment name | `gpt-4o` |
| `AZURE_OPENAI_API_VERSION` | API version | `2024-12-01-preview` |
| `COSMOS_ENDPOINT`, `COSMOS_KEY`, `COSMOS_DATABASE` | Cosmos DB (plant knowledge) | — |
| `AZURE_SEARCH_ENDPOINT`, `AZURE_SEARCH_KEY`, `AZURE_SEARCH_INDEX` | Azure AI Search (plant RAG) | — |

`API_BASE_URL` (Air Quality API) defaults to `http://localhost:8000` and is used by the live air quality and weather tools.

---

## Starting the APIs

From the **project root**:

```bash
python run.py
```

This starts:

- **Air Quality API** → http://localhost:8000  
- **CosmosDB API** → http://localhost:8001  

Keep this terminal open. Press `Ctrl+C` to stop both.

---

## Starting the Chatbot

In a **separate terminal**, from the project root:

```bash
cd Chatbot
pip install -r ../requirements.txt
python chat_graph.py
```

Or from the project root:

```bash
python Chatbot/chat_graph.py
```

---

## Authentication

On startup, the Chatbot prompts for authentication:

```
--- AirAware Login ---
Enter email and password to login, or type 'register' to create an account.
Type 'skip' to use demo mode (no auth).

Email:
```

### Login

1. Enter your email address.
2. Enter your password (input is hidden).
3. On success: `Logged in as <name> (<email>).`

### Register

1. Type `register` at the Email prompt.
2. Enter email for the new account.
3. Enter name (optional).
4. Enter password (min 8 characters).
5. On success: `Registered! Welcome, <name>.`

### Demo Mode (No Auth)

1. Type `skip` at the Email prompt.
2. Uses dummy user data; no session persistence.
3. Sessions (`/sessions`, `/load`) are not available.

---

## Slash Commands

| Command | Description | Auth Required |
|---------|-------------|---------------|
| `/sessions` | List all chat sessions | Yes |
| `/load <session_id>` | Load a session and display its history | Yes |
| `/new` | Start a new session (clear current) | No |

### Examples

```
/sessions
```
Lists all sessions with IDs, titles, and last updated dates.

```
/load session_abc123
```
Loads the session and prints its message history. The current session continues from that point.

```
/new
```
Clears the current session and starts a fresh one.

---

## Input Format

### Text Only

```
What are my allergies?
What is the air quality in London?
Am I allergic to roses?
```

### Image Only

```
test_pictures/flower_01.jpg
```

### Image + Text

```
test_pictures/flower_01.jpg
test_pictures/flower_01.jpg could this cause allergies?
test_pictures/flower_02.jpg what is this plant?
```

### Exiting

Type `quit`, `q`, or `exit` to end the program.

---

## Test Questions by Agent

### Plant & Allergy Agent (`plant_allergy_agent`)

| Question | Expected Behavior |
|----------|-------------------|
| `What are my allergies?` | Lists user's recorded allergies |
| `Am I allergic to roses?` | Checks user's allergy records for roses |
| `What can you tell me about Roses?` | Plant knowledge + allergy check |
| `test_pictures/flower_01.jpg` | Identifies plant from image |
| `test_pictures/flower_01.jpg could this cause allergies?` | Identifies plant + checks allergy records |
| `test_pictures/flower_01.jpg what is this?` | Plant identification only |

### Live Air Quality Agent (`live_airquality_agent`)

| Question | Expected Behavior |
|----------|-------------------|
| `What is the air quality in London?` | Current PM2.5, pollutants, AQI |
| `What are the pollutants in London?` | Pollutant levels and WHO comparison |
| `What is PM2.5?` | Explains PM2.5 and current levels |
| `How is the air quality in Cape Town?` | Air quality for Cape Town |

### Forecast Agent (`forecast_agent`)

| Question | Expected Behavior |
|----------|-------------------|
| `What's the weather forecast?` | **Placeholder:** "Forecast agent not yet implemented." |
| `Pollen forecast for London?` | **Placeholder:** Same |
| `Forecast for next week?` | **Placeholder:** Same |

### Multi-Agent (Combined)

| Question | Expected Behavior |
|----------|-------------------|
| `What are my allergies and the air quality in London?` | Both plant_allergy and live_airquality agents run |
| `test_pictures/flower_01.jpg what is this and what are the pollutants?` | Plant ID + air quality |

### General / No Agent

| Question | Expected Behavior |
|----------|-------------------|
| `What can you do?` | Describes capabilities (plants, air quality, weather) |
| `What's your name?` | "I'm AirAware" |
| `Hello` | General greeting; may use `get_user` for personalization |

---

## Troubleshooting

### "Login failed"

- Ensure CosmosDB API is running on port 8001.
- Check `AIRAWARE_API_URL` in `.env`.
- Verify credentials are correct.

### "API is not reachable"

- Ensure Air Quality API is running on port 8000.
- Check `API_BASE_URL` (default `http://localhost:8000`).

### "Forecast agent not yet implemented"

- Expected; this agent is a placeholder. See [Forecast Agent Implementation](#forecast-agent-implementation).

### "Error: LLM not configured"

- Set `FOUNDRY_EMBEDDINGS_ENDPOINT` and `FOUNDRY_EMBEDDINGS_KEY` (or `AZURE_OPENAI_*`) in `.env`.

### "I can't load that image"

- Use a valid path relative to the Chatbot directory: `test_pictures/flower_01.jpg`
- Supported formats: `.jpg`, `.jpeg`, `.png`, `.webp`, `.gif`

### Verbose Logging

Set `AIRAWARE_VERBOSE=0` to disable internal `[AirAware]` logs:

```bash
set AIRAWARE_VERBOSE=0
python chat_graph.py
```

---

## Quick Reference

| Action | Command |
|--------|---------|
| Start APIs | `python run.py` (from project root) |
| Start Chatbot | `cd Chatbot && python chat_graph.py` |
| Demo mode | Type `skip` at login |
| Exit | `quit` or `q` |
