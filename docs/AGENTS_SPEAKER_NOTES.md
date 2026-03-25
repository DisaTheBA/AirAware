AirAware — The Conversational Agents
Full Speaker Notes
Presentation 1 of 2


========================================
Slide 1 — Title
========================================

AirAware helps people answer a simple question: is it safe to go outside? This is particularly important for runners, parents, and people managing respiratory conditions who need to make everyday decisions based on air quality.

In this presentation I'll walk through the conversational architecture behind AirAware, focusing on the two agents I implemented — the Live agent and the Forecast agent — within the broader three-agent chatbot architecture. I'll explain the reasoning behind the design, how the agents interact with data sources, and how they integrate into the overall system.


========================================
Slide 2 — How we got here
========================================

We started by defining the types of questions users would ask the system. Examples include:

    - How is the air right now?
    - Will it be bad tomorrow?
    - Is it safe to run today?

When we analysed these questions, they naturally fell into two categories: questions about current conditions, and questions about future conditions. That led to the decision to split responsibilities across agents rather than trying to handle everything in one model prompt.

The diagram shows the overall architecture of the chatbot. Every message passes through the same pipeline: ingest, guardrails, router, dispatch, agents, join, response. The full system contains three agents: a Plant agent, a Live agent, and a Forecast agent. My work focused on the Live and Forecast agents.

The pipeline itself is orchestrated using LangGraph, which manages the routing and execution flow between agents.


========================================
Slide 3 — Live vs forecast
========================================

The system separates responsibilities across two agents because it is answering two fundamentally different types of questions.

The Live agent focuses on current conditions. It answers questions like: What is the air like right now? To do this it relies on current air-quality measurements and current weather conditions.

The Forecast agent focuses on future conditions. It answers questions like: What will the air be like tomorrow or next week? It relies on forecast data, seasonal patterns, and forecast weather.

Splitting these responsibilities helps keep the prompts, tools, and reasoning logic focused and predictable. If a single agent attempted to handle both types of questions, the prompt and tool selection would become much more complex.


========================================
Slide 4 — Tools and data
========================================

These are the specific tools that my agents call during execution.

The Live agent calls get_current_airquality from the AirAware API and get_current_weather. These provide the current air quality measurements and current weather conditions used to answer real-time questions.

The Forecast agent calls get_airquality_forecast, which retrieves forecast data from the analytics pipeline, and get_weather_forecast. The key design decision here is that the agent does not generate forecasts itself. Forecasting remains inside the analytics pipeline, and the agent simply interprets those results for the user.

Because real-time answers are important, we also implemented fallback mechanisms. If the primary AirAware API fails, the Live agent falls back to Open-Meteo using get_openmeteo_current_airquality and get_openmeteo_recent_airquality, ensuring the system can still provide an answer instead of failing completely. The forecast side has a similar fallback if the analytics API is unavailable.

One additional design decision is that weather appears in both agents. Air quality and weather are tightly linked — wind, temperature, and atmospheric conditions affect how pollutants behave. Including weather allows the system to provide more useful advice about outdoor activity.


========================================
Slide 5 — Agentic loop and guardrails
========================================

When an agent receives a query, it runs through what is called an agentic loop. The model can call a tool, inspect the result, and decide whether it needs more information before producing the final answer. This process can repeat multiple times if necessary.

To control system behaviour, we cap this loop at 10 tool-call rounds. This cap exists to prevent excessive latency, control token costs, and avoid situations where the agent repeatedly calls tools without producing a response.

We also implemented logging. The logs record which tools are called, how many rounds the agent used, and whether any tool calls failed. This makes debugging much easier when something goes wrong.

Before the agents are invoked, messages pass through an input guardrail. This evaluates the user message before routing, which helps avoid unnecessary tool calls and keeps the agents within their intended scope.

Finally, the agents follow safety constraints. They do not provide medical diagnoses or guarantees — they provide guidance only.


========================================
Slide 6 — My implementation and how it fits
========================================

I initially implemented the Live and Forecast agents in a standalone package called airaware-chat. Each agent can run independently using commands such as chat_live or chat_forecast.

When designing these agents, I ensured their inputs and tool interfaces were structured so they could integrate easily with orchestration frameworks. In the full chatbot system, the agents are integrated using LangGraph. LangGraph manages the execution workflow — routing messages, invoking the appropriate agent, and combining responses before returning the final result. In this architecture, the agents act as nodes within the LangGraph workflow. This makes them reusable and easier to orchestrate alongside other agents such as the Plant agent.

The prompts also support two response modes: basic mode and technical mode. In production the system always uses basic mode. This is because the target users are not technical — they are runners, parents, or people managing respiratory conditions. The goal is to provide clear, actionable answers without exposing users to technical metrics or backend errors.


========================================
Slide 7 — What I'd do again / differently
========================================

Looking back, there are several decisions I would repeat. Separating the system into multiple agents based on question type kept the architecture simple and easier to reason about. The fallback mechanism for live data also improved resilience by ensuring users still receive an answer if the primary API fails. Logging tool calls and failures also proved useful for understanding agent behaviour and debugging issues.

The main thing I would improve is observability. While we implemented logging, I would add structured observability earlier — things like trace IDs and dashboards that allow you to follow a full request from the user message through the entire pipeline.

I would also document the architecture earlier so that everyone working on the system shares the same mental model of how the components interact.

Overall, the two agents allow the system to answer both real-time and future air-quality questions, which is exactly what users need to decide whether it's safe to go outside.
