## Project Title
AirAware: Air Quality Monitoring and Forecasting Platform

## Project Description

AirAware is a platform designed to monitor, analyze, and forecast air quality levels using publicly available environmental data. The system collects air quality measurements from external sources, processes and stores the data in a cloud-based architecture, and transforms it into meaningful insights through analytics and visualization.

The platform enables users to explore historical air quality trends, monitor current pollution levels, and view short-term forecasts through an interactive dashboard. Additionally, the system uses AI-generated explanations to translate technical air quality metrics into simple, human-readable insights that help users better understand environmental conditions and potential health impacts.

AirAware demonstrates an end-to-end data pipeline including data ingestion, storage, processing, analytics, forecasting, and visualization within a scalable cloud environment.

## AirAware – System Architecture

        +-------------+
        |  OpenAQ API |
        | Air Quality |
        |  Data Source|
        +------+------+ 
                |
                v
    +----------------------+
    |   Data Ingestion     |
    |  Azure Function /    |
    |   Scheduled Job      |
    +----------+-----------+
                |
                v
    +----------------------+
    |     Raw Storage      |
    |   Azure Blob Store   |
    |   (JSON / Parquet)   |
    +----------+-----------+
                |
                v
    +----------------------+
    |    Data Processing   |
    | Cleaning, Validation |
    |   Aggregation        |
    +----------+-----------+
                |
                v
+------------------------------+
|   Curated Analytics Layer    |
|  Daily Metrics & Trends      |
+----------+-----------+-------+
           |           |
           |           |
           v           v
+----------------+  +------------------+
| Forecast Model |  | Azure OpenAI     |
| 7-Day AQI      |  | Explanations     |
+--------+-------+  +---------+--------+
         |                    |
         +---------+----------+
                   |
                   v
          +-------------------+
          | Streamlit         |
          | Dashboard         |
          | Visualization     |
          +-------------------+

- **OpenAQ API** supplies pollutant measurements, timestamps, and location data.
- **Data Ingestion** runs on a schedule to pull the latest air quality data.
- **Raw Storage** keeps source data for reproducibility and reprocessing.
- **Data Processing** standardizes schema, checks coverage, and builds analytics tables.
- **Curated Analytics Layer** stores cleaned outputs for dashboard use.
- **Forecasting Models** generate short-term air quality predictions.
- **Azure OpenAI** converts analytics outputs into user-friendly explanations.
- **Streamlit Dashboard** presents current air quality, trends, forecasts, and explanations.

## Key uses of Airaware
**1. Environmental Awareness**
AirAware helps people understand the current air quality in their area. Many individuals do not have easy access to clear environmental data. The platform provides simple visualizations and explanations so users can quickly see whether the air quality is good or harmful.

**2. Health and Safety Decisions**
Poor air quality can affect people with asthma, respiratory illnesses, children, and the elderly. AirAware helps users make health-related decisions, such as:

-whether it is safe to exercise outdoors
-whether to limit outdoor exposure
-when pollution levels may become harmful

**3. Data-Driven Insights for Researchers or Analysts**
The platform processes historical air quality data, enabling trend analysis and forecasting. Researchers or analysts can use these insights to understand pollution patterns and environmental changes over time.

**4. Future Air Quality Forecasting**
AirAware provides short-term predictions of air quality levels. This allows users and organizations to prepare in advance for periods of high pollution.

**5. Public Awareness and Education**
By translating technical air quality data into plain language explanations, the system increases environmental literacy and helps people better understand pollution and its impacts.

## Technology Stack
| Software             | What it is Used For                                      | How it Features in the System                                                                              | Where it Appears                    | When it is Used                                             |
|----------------------|----------------------------------------------------------|------------------------------------------------------------------------------------------------------------|-------------------------------------|-------------------------------------------------------------|
| **OpenAQ API**        | Provides public air quality data                         | The system sends requests to retrieve measurements such as PM2.5 and PM10                                  | Data source layer                   | At the start of the pipeline during data ingestion          |
| **Azure Functions**   | Automates ingestion and processing tasks                 | Scheduled functions collect data and trigger processing workflows                                          | Data ingestion and automation layer | When scheduled jobs run to collect or update data           |
| **Azure Blob Storage**| Stores raw and processed datasets                      | Raw API responses and processed datasets are saved for analysis                                            | Data storage layer                  | After data ingestion and during processing                  |
| **Python**            | Data processing and analytics                            | Python scripts clean, transform, and analyze air quality data                                              | Data processing layer               | After data is retrieved from the API                        |
| **FastAPI**           | Backend API framework                                    | Creates endpoints that allow the dashboard and other services to request processed data and AI explanations | Backend application layer           | When the dashboard or users request data                    |
| **ChromaDB**          | Vector database for storing user information and history | Stores user queries, conversation history, and embeddings for AI explanations                              | Data storage for AI interactions    | When users interact with the system or request explanations |
| **Streamlit**         | Interactive dashboard                                    | Displays air quality trends, forecasts, and insights                                                       | Presentation layer                  | When users access the dashboard                             |
| **Azure OpenAI**      | AI-powered explanations                                  | Generates natural language explanations of air quality data                                                 | AI interpretation layer             | When users request explanations or insights                 |

## How to run

## 
