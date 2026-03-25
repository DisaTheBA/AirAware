## 1. The Fundamental Goal (The “Why”)

The real mission of the system:

Turn raw environmental sensor data into actionable health guidance.
Raw pollution numbers are meaningless to most people.

**Example:**

PM2.5 = 27.4 µg/m³
That number means nothing to a parent deciding whether their kid with asthma should play outside.

*Your system translates it into:*
“Air quality is moderate today. Sensitive individuals may experience mild symptoms. Outdoor exercise should be limited.”

*So the core philosophical goal is:*
Translate environmental measurements into human decisions.
This is actually a classic data-to-decision pipeline, which is the beating heart of modern data systems.

## 2. The Technical Goal (The “What”)

Your system should prove you can build a complete data pipeline.

A serious one. Not a toy.

*The pipeline looks like this:*

External Data
↓
Ingestion
↓
Storage
↓
Transformation
↓
Analytics
↓
API
↓
User Interface
↓
AI Interpretation


## 3. The MVP Objectives (What Must Actually Work)

If we strip away the fluff, your MVP must accomplish five concrete things.

*1. Data Ingestion*

Pull air-quality data from OpenAQ API regularly.

Goal:

The system automatically collects measurements for selected cities.

Example cities: New York, Zagreb, London

The system must run automatically (scheduler).

*2. Data Storage*

Store raw API responses.

[Goal:] Reliable historical dataset.

Implementation:

Raw JSON → Blob storage

Processed data → Parquet tables

*3. Data Transformation*

Convert messy sensor data into tidy analytics.

Key metrics:

PM2.5 current value, 24-hour average, 7-day average, WHO threshold flags

Example:

**Metric	Value**
PM2.5 Current	22.4
24h Avg	        18.1
7d Avg	        20.2
Status	        Moderate

*4. Internal API*

Your frontend must not talk to OpenAQ directly.

Instead:

Frontend → Your API → Your Data

Example endpoints:

GET /air/latest?city=CapeTown
GET /air/history?city=CapeTown&days=7
GET /air/compare?city1=CapeTown&city2=Zagreb

This proves you can design a service layer, which is a real production architecture.

*5. Decision Interface*

The user should be able to:

choose a location

choose pollutant (PM2.5, PM10, NO₂)

see charts

get warnings

Then the AI layer interprets the data.

*4. The AI Objective (The “Cool Factor”)*

The AI is not supposed to hallucinate environmental science.

Its job:

Explain the numbers.

Example output:

PM2.5 in Cape Town today is 22 µg/m³, slightly above the WHO recommended safe level. The 7-day trend shows stable pollution levels. Sensitive individuals should reduce prolonged outdoor activity.

**Key principle from your spec:**
Measured facts must be separate from AI interpretation. 

Otherwise you end up with an AI confidently inventing air pollution.

*5. The Strategic Objective (What This Project Shows About You)*

This is where things get interesting.

This project demonstrates four real industry skills:

**Data Engineering**

You build a full ingestion pipeline.

**API Design**

You expose clean endpoints.

**Analytics**

You compute rolling environmental statistics.

**Applied AI**

You use **Microsoft Azure AI to interpret real data.
That combination is rare in junior candidates.

*6. The Hidden Scientific Angle*

Air pollution analysis is not trivial.

PM2.5 particles are smaller than 2.5 micrometers.

For scale:

A human hair is roughly 70 micrometers.

Meaning PM2.5 particles are ~30× smaller than a hair.

These particles penetrate deep into the lungs and even enter the bloodstream. Environmental epidemiology is still discovering their full effects.

*7. The Success Criteria (What Makes the Project Legit)*

If I were evaluating this project, I would check three things:

**1. Reliability**
Does the pipeline automatically update?

**2. Analytical clarity**
Are the metrics correct?

**3. Interpretability**
Does the system explain conditions clearly?

**Your document already sets a practical constraint:**
It only needs to work well for 3–5 locations. 

What is the primary product of AirAware?

Is it:

A) an air-quality dashboard
B) an environmental data API
C) an AI health advisor
D) a data engineering demonstration

The honest answer might be all four, but deciding which one is primary will shape how you design the system.