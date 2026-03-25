# ARIMA
--Statistical model
--uses historical data to predict upcoming outcomes
--does not take into account sudden changes in historical data
--requires stable data

# Prophet
--Statistical model
--Takes into unstable historical data and sudden changes in trends
-- Takes into account:
    -seasonality
    -missing data
    -irregular time series
--It automatically models structural breaks.

--Prophet works well for air pollution forecasting:

--Air pollution changes due to:
    -weather
    -traffic
    -policy changes
    -fires

# Thoughts
ARIMA with auto_arima can be used as the baseline statistical forecasting model, because ARIMA assumes stable historical patterns, Prophet will be tested since it is more robust to sudden structural changes and shifting trends.