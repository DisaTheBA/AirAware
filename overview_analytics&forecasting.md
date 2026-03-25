## AirAware Analytics & Forecasting Overview ## 
1. Purpose of the Analytics Layer

The analytics layer acts as the brain of the AirAware system.

Raw air-quality measurements from sensors are just numbers.
The analytics layer transforms those numbers into meaningful signals that help users quickly understand the air quality in their city.

Instead of showing raw measurements, the system provides:

air quality status

pollution trends

threshold exceedances

volatility indicators

user-friendly insights

The goal is to help users answer:

“Is the air safe today, and is it getting better or worse?”

2. Data Source

AirAware uses air-quality measurements from the OpenAQ monitoring network.

The pollutants analyzed include:

PM2.5 (fine particulate matter)

PM10 (coarse particulate matter)

NO₂ (nitrogen dioxide)

O₃ (ground-level ozone)

SO₂ (sulfur dioxide)

CO (carbon monoxide)

However, not all cities measure every pollutant.
The system automatically detects which pollutants are available for a city and analyzes only those.

3. Data Preparation

The first step is to convert raw sensor readings into clean daily time series.

This process includes:

combining historical and recent measurements

removing duplicates and invalid values

converting timestamps

aggregating readings into daily averages

filling missing dates

interpolating small gaps in the data

The result is a continuous daily dataset suitable for statistical analysis and forecasting.

4. Air Quality Classification

Air quality values are classified into three categories using WHO guideline-based thresholds.

Category	Meaning
Good	within recommended health limits
Moderate	above recommended levels but not severe
Poor	significantly above health guidelines

Example:

PM2.5 value = 22 µg/m³

Status:

Moderate

This classification allows the dashboard to display simple color-coded signals instead of raw numbers.

5. Trend Analytics

The analytics layer calculates short-term trends to show whether air quality is improving or worsening.

Metrics include:

daily pollutant averages

7-day rolling averages

change compared to yesterday

change compared to last week

These metrics allow the dashboard to show signals such as:

increasing pollution

stable air quality

improving conditions

6. Pollution Threshold Analysis

The system also measures how often safety limits are exceeded.

Key metrics include:

number of exceedance days

percentage of time above WHO guidelines

longest pollution streak

This helps reveal long-term pollution patterns in a city.

7. Volatility and Stability

AirAware also evaluates how stable pollution levels are over time.

Using rolling statistics, the system measures:

pollution volatility

coefficient of variation

stability classification

Cities can therefore be described as:

stable

moderately variable

unstable

This helps users understand whether air quality changes gradually or fluctuates dramatically.

8. Forecasting Layer

In addition to analyzing historical data, AirAware also predicts short-term future pollution levels.

Forecasting answers the question:

“What will air quality look like tomorrow or next week?”

9. Forecasting Model

The system uses the ARIMA (AutoRegressive Integrated Moving Average) model, a widely used statistical method for time-series forecasting.

The process includes:

preparing the pollutant time series

selecting the best ARIMA parameters using auto_arima

fitting the model to historical data

predicting future pollutant levels

Each pollutant is forecast independently.

10. Model Validation

To ensure reliable forecasts, the system performs hold-out validation.

This means:

the last 7 days of data are withheld

the model predicts those days

predictions are compared with the actual values

Forecast accuracy is measured using:

MAE (Mean Absolute Error)

RMSE (Root Mean Squared Error)

MAPE (Mean Absolute Percentage Error)

This evaluation ensures the model produces reasonable predictions before generating future forecasts.

11. Forecast Generation

Once validated, the model generates 7-day forecasts for each pollutant.

Each forecast includes:

predicted pollutant level

lower confidence interval

upper confidence interval

Example output:

Date	Pollutant	Predicted Value	Status
Tomorrow	PM2.5	21 µg/m³	Moderate
12. Forecast Classification

Predicted values are converted into the same Good / Moderate / Poor categories used in the analytics layer.

This ensures consistency between:

current air quality

historical analytics

future forecasts

13. User-Friendly Insights

The system generates plain-language summaries that appear in the dashboard.

Example insight:

Air quality in London tomorrow is expected to remain moderate. PM2.5 levels are slightly above WHO guidelines but stable compared to today.

This ensures the system remains accessible to non-technical users.

14. Outputs for the Dashboard

The forecasting pipeline produces structured outputs used by the dashboard and chatbot.

These include:

forecast results

forecast evaluation metrics

model metadata

user-friendly summaries

These outputs allow the UI to display:

forecast charts

pollution alerts

simple health guidance

15. Final Outcome

By combining analytics and forecasting, AirAware transforms large volumes of sensor data into actionable environmental intelligence.

The system helps users quickly understand:

current air quality

pollution trends

future pollution forecasts

potential health risks

Ultimately, AirAware enables people to make better daily decisions about outdoor activities and exposure to pollution.