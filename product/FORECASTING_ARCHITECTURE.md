# AirAware — Forecasting Layer Architecture

## Overview

The forecasting layer predicts air pollution levels for the next 7 days using ARIMA time-series models. It is implemented in `03_airaware_forecasting.ipynb` and designed to integrate cleanly with the analytics layer (`02_airaware_analytics.ipynb`).

The core design principle: **output clear signals for the UI, not model internals.** A user sees *"PM2.5 tomorrow: 21 µg/m³ — Moderate"*, never ARIMA coefficients.

---

## Architecture Diagram

```
┌──────────────────────────────────────────────────────────────────────┐
│                        Azure Blob Storage                            │
└──────────────────┬───────────────────────────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                     1. DATA INGESTION                                │
│  load_historical()  — yearly partitioned Parquet (2016–present)      │
│  load_daily()       — recent daily Parquet snapshots                 │
│                                                                      │
│  Output: historical_data[param], daily_data[param]                   │
└──────────────────┬───────────────────────────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                  2. TIME SERIES PREPARATION                          │
│  prepare_daily_series()                                              │
│    • Combines historical + daily records (maximises depth)           │
│    • Groups by calendar date → daily average                         │
│    • Reindexes to gap-free daily frequency                           │
│    • Interpolates small gaps linearly                                │
│                                                                      │
│  Output: ts_data[param]  (pd.Series, index=DatetimeIndex)            │
└──────────────────┬───────────────────────────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                 3. MODEL SELECTION (auto_arima)                       │
│  For each pollutant:                                                 │
│    • auto_arima selects the best (p, d, q) order automatically       │
│    • Uses ADF/KPSS tests to determine differencing order (d)         │
│    • Stepwise search over p and q to minimise AIC                    │
│    • Non-seasonal (seasonal=False)                                   │
│                                                                      │
│  Output: models[param]  (fitted pmdarima ARIMA object)               │
│          model_info_df   (parameter, order, AIC, data_points)        │
└──────────────────┬───────────────────────────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                 4. MODEL EVALUATION (hold-out test)                   │
│  For each pollutant:                                                 │
│    • Holds out the last 7 days from the series                       │
│    • Trains a fresh auto_arima on the remaining data                 │
│    • Forecasts 7 days ahead and compares to actuals                  │
│    • Computes MAE, RMSE, MAPE (zero-safe)                            │
│                                                                      │
│  Output: eval_df  (label, order, mae, rmse, mape, test_days)         │
└──────────────────┬───────────────────────────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                 5. FORECAST GENERATION                                │
│  For each pollutant:                                                 │
│    • Uses the full-dataset model to predict 7 days ahead             │
│    • Returns point forecast + 95% confidence interval                │
│    • Clips negative values to zero (pollution can't be negative)     │
│                                                                      │
│  Output: all_forecasts[param]  (DataFrame: date, forecast, CI)       │
└──────────────────┬───────────────────────────────────────────────────┘
                   │
          ┌────────┴────────┐
          ▼                 ▼
┌──────────────────┐ ┌─────────────────────────────────────────────────┐
│  6. CHARTS       │ │  7. USER-FACING OUTPUTS                         │
│  Per pollutant:  │ │                                                  │
│  • 21-day recent │ │  UI Forecast Table (tomorrow's snapshot)         │
│    history       │ │    pollutant | today | tomorrow | status | msg   │
│  • 7-day forecast│ │                                                  │
│  • 95% CI band   │ │  AI Explanation Layer                            │
│  • Guideline line│ │    build_forecast_summary() → plain-language     │
│  • Status label  │ │    paragraph for the chatbot                     │
│                  │ │                                                  │
│  Saved as PNG    │ │  Full 7-Day Table (all days, all pollutants)     │
│  forecast_*.png  │ │    date | pollutant | forecast | CI | status     │
└──────────────────┘ └────────────────────┬────────────────────────────┘
                                          │
                                          ▼
                   ┌──────────────────────────────────────────────────┐
                   │              8. EXPORT (to /output)              │
                   │                                                  │
                   │  forecast_results.parquet     (7-day full table) │
                   │  forecast_ui.parquet          (tomorrow table)   │
                   │  forecast_evaluation.parquet  (MAE/RMSE/MAPE)   │
                   │  forecast_model_info.parquet  (orders + AIC)    │
                   │  forecast_summary.txt         (AI text)         │
                   │  forecast_pm25.png            (chart)           │
                   │  forecast_pm10.png            (chart)           │
                   │  forecast_no2.png             (chart)           │
                   │  forecast_o3.png              (chart)           │
                   └──────────────────────────────────────────────────┘
```

---

## Notebook Cell-by-Cell Walkthrough

### Cell 0 — Introduction (Markdown)

Describes the notebook purpose, goals, and the end-to-end pipeline:

```
Daily time series  →  ARIMA forecasting  →  Forecast table  →  UI + AI explanation layer
```

### Cell 1–2 — Setup and Imports

Loads all required libraries:

| Library | Purpose |
|---------|---------|
| `pandas` / `numpy` | Data manipulation and numeric computation |
| `matplotlib` | Chart generation |
| `azure.storage.blob` | Reading Parquet files from Azure Blob Storage |
| `dotenv` | Loading the Azure connection string from `.env` |
| `pmdarima.auto_arima` | Automatic ARIMA model selection |

### Cell 3–4 — Configuration

Defines shared constants that are **identical** to the analytics notebook to ensure consistency:

- **`TARGET_PARAMS`**: The four pollutants — `pm25`, `pm10`, `no2`, `o3`
- **`FORECAST_DAYS`**: 7 (predict one week ahead)
- **`THRESHOLDS`**: A single source of truth for air quality classification, based on WHO guidelines:

| Pollutant | Good (≤) | Moderate (≤) | Above = Poor| Source       |
|-----------|----------|------------- |-------------|--------------|
| PM2.5     | 15 µg/m³ | 25 µg/m³     |>25 µg/m³    | WHO 24h mean |
| PM10      | 45 µg/m³ | 75 µg/m³     |>75 µg/m³    | WHO 24h mean |
| NO₂       | 25 µg/m³ | 50 µg/m³     |>50 µg/m³    | WHO 24h mean |
| O₃        | 100 µg/m³| 140 µg/m³    |>140 µg/m³   | WHO 8h mean  |

- **`get_status_label(parameter, value)`**: Maps any pollutant reading to `Good`, `Moderate`, or `Poor` using these thresholds.

### Cell 5–6 — Azure Blob Connection and Data Loading

loader function retrieve raw data from Azure Blob Storage:
historical and daily data 
| `load_daily()` | Recent daily snapshots |

The results are stored in dictionaries:

- `daily_data[param]` — recent daily measurements

### Cell 7–9 — Prepare Daily Time Series

**`prepare_daily_series(historical_df, daily_df)`** is the key data preparation function.

**What it does:**

1. **Combines** both historical and daily DataFrames. This maximises historical depth for better model training.
2. **Groups** by calendar date and computes the daily average.
3. **Reindexes** to a complete date range (no missing days) — ARIMA requires regular intervals.
4. **Interpolates** any remaining gaps using linear interpolation.

**Output:** A `pd.Series` with a `DatetimeIndex` at daily frequency, one value per day, ready for ARIMA.

Cell 9 shows a preview of the last 10 days for PM2.5 as a sanity check.

### Cell 10–11 — Train ARIMA Models (auto_arima)

For each of the four pollutants, `auto_arima` from `pmdarima` automatically selects the best ARIMA order `(p, d, q)`:

- **p** (autoregressive terms): how many past values influence today
- **d** (differencing order): how many times to difference for stationarity
- **q** (moving average terms): how many past forecast errors influence today

**How auto_arima works:**

1. Tests stationarity using ADF/KPSS to decide `d`
2. Runs a stepwise search over candidate `(p, q)` values
3. Picks the combination that minimises AIC (Akaike Information Criterion — balances fit quality with model complexity)

**Output:** A `models[param]` dictionary of fitted model objects and a `model_info_df` table showing the chosen order and AIC for each pollutant.

### Cell 12–13 — Model Evaluation (Hold-Out Test)

Tests forecast accuracy by simulating a real prediction scenario:

1. **Hold out** the last 7 days of data
2. **Train** a fresh auto_arima on everything before the hold-out
3. **Forecast** 7 days ahead
4. **Compare** predictions to actual values

**Metrics computed:**

| Metric                                    | What it measures                       | Interpretation                         |
|-------------------------------------------|----------------------------------------|----------------------------------------|
| **MAE** (Mean Absolute Error)             | Average size of errors in µg/m³        | Lower = better. Same units as the data |
| **RMSE**(Root Mean Square Error)          | Average error, penalising large misses | Lower = better. Sensitive to outliers  |
| **MAPE** (Mean Absolute Percentage Error) | Average error as a percentage of actual| Lower = better Zero-safe: actual values of 0 are excluded from the calculation to avoid division errors |

### Cell 14–15 — Generate 7-Day Forecasts

Using the models trained on the **full** dataset (not the hold-out version), generates predictions for the next 7 calendar days:

- **Point forecast**: the model's best estimate for each day
- **95% confidence interval**: the range within which the actual value is expected to fall with 95% probability
- **Negative clipping**: pollution values cannot be negative, so any negative forecast or lower CI bound is set to zero

Output: `all_forecasts[param]` — a DataFrame per pollutant with columns `date`, `forecast`, `lower_95ci`, `upper_95ci`.

### Cell 16–17 — Forecast Charts

Generates one PNG chart per pollutant showing:

- **Blue line**: the last 21 days of actual observations
- **Purple line**: the 7-day forecast
- **Shaded band**: 95% confidence interval
- **Red dashed line**: WHO guideline limit
- **Annotation**: tomorrow's status label in colour (green/amber/red)

Charts are saved to the `output/` directory as `forecast_pm25.png`, `forecast_pm10.png`, etc.

### Cell 18–19 — UI-Ready Forecast Table

Builds a simple table designed for the Streamlit dashboard — one row per pollutant:

| Column | Example | Purpose |
|--------|---------|---------|
| `pollutant` | PM2.5 | Human-readable name |
| `today_value` | 35.0 | Most recent actual reading |
| `tomorrow_forecast` | 31.2 | Predicted value for tomorrow |
| `unit` | µg/m³ | Display unit |
| `tomorrow_status` | Poor | Good / Moderate / Poor |
| `forecast_message` | "PM2.5 levels are expected to decrease slightly. PM2.5 is expected to be above the guideline limit." | Plain-language sentence |

**`get_forecast_message()`** generates the message by:
1. Comparing today's value to tomorrow's forecast
2. Categorising the change direction and magnitude (e.g. "increase slightly", "decrease noticeably")
3. Checking whether the forecast exceeds the guideline limit

### Cell 20–21 — AI Explanation Layer

Generates a multi-line paragraph the AI chatbot can use directly:

```
Air quality forecast for London tomorrow: Moderate.
PM2.5 levels are expected to decrease slightly. PM2.5 is expected to be above the guideline limit.
PM10 levels are expected to decrease noticeably. PM10 is expected to stay within guidelines.
NO₂ levels are expected to increase slightly. NO₂ is expected to stay within guidelines.
O₃ levels are expected to remain about the same. O₃ is expected to stay within guidelines.
```

**`build_overall_status()`** determines the worst status across all pollutants (if any is Poor, the overall is Poor).

**`build_forecast_summary()`** assembles the lines and adds a caution note if any pollutant is rated Poor.

### Cell 22–23 — Full 7-Day Forecast Table

Expands the forecast into a complete table with all 7 days for all pollutants:

| date | parameter | pollutant | forecast | lower_95ci | upper_95ci | status | unit |
|------|-----------|-----------|----------|------------|------------|--------|------|
| 2026-03-10 | pm25 | PM2.5 | 31.2 | 30.5 | 31.8 | Poor | µg/m³ |
| 2026-03-11 | pm25 | PM2.5 | 18.6 | 17.6 | 19.6 | Moderate | µg/m³ |
| ... | ... | ... | ... | ... | ... | ... | ... |

This table is used by the Streamlit dashboard for the weekly forecast view.

### Cell 24–25 — Export

All outputs are saved to the `output/` directory:

| File | Format | Consumer |
|------|--------|----------|
| `forecast_results.parquet` | Parquet | Streamlit weekly forecast view |
| `forecast_ui.parquet` | Parquet | Streamlit dashboard "tomorrow" card |
| `forecast_evaluation.parquet` | Parquet | Technical review / monitoring |
| `forecast_model_info.parquet` | Parquet | Technical review / model registry |
| `forecast_summary.txt` | Plain text | AI chatbot context |
| `forecast_*.png` | PNG image | Dashboard charts / reports |

### Cell 26–27 — View Exported Tables

Reads back all exported forecast files from the output directory and displays their dimensions and contents as a verification step.

---

## How It Integrates with the Analytics Layer

The forecasting notebook shares these elements with `02_airaware_analytics.ipynb`:

| Shared element | Purpose |
|----------------|---------|
| `THRESHOLDS` dict | Same Good/Moderate/Poor boundaries everywhere |
| `PARAMETER_LABELS` | Consistent display names (PM2.5, PM10, NO₂, O₃) |
| `get_status_label()` | Same classification function |
| `OUTPUT_DIR` | Same export directory — Streamlit reads from one place |
| Azure connection | Same blob storage, same path conventions |

The analytics layer answers **"What is happening now?"** while the forecasting layer answers **"What will happen next?"**

---

## Key Design Decisions

### 1. Combining historical + daily data
`prepare_daily_series()` concatenates both sources instead of choosing one. This gives the model maximum historical depth (years of data) while still including the most recent daily observations.

### 2. auto_arima instead of manual grid search
Manual ARIMA order selection requires domain expertise and trial-and-error. `auto_arima` automates this by testing stationarity and searching over (p, q) combinations to minimise AIC. This is more robust and reproducible.

### 3. Unified threshold system
A single `THRESHOLDS` dictionary (based on WHO 2021 guidelines) is used across both notebooks. This prevents contradictions where a value might show "Good" in one view and "Above guideline" in another.

### 4. Zero-safe MAPE
MAPE = `mean(|error / actual|) × 100` can produce infinity or NaN when actual values are zero. The implementation replaces zeros with NaN before division and uses `nanmean`, so zero-valued actuals are simply excluded.

### 5. Non-negative forecasts
Pollution concentrations cannot be physically negative. Any negative point forecast or lower confidence bound is clipped to zero.

### 6. Plain-language outputs
Every technical output is paired with a user-facing equivalent. The AI chatbot and Streamlit dashboard never expose ARIMA orders, AIC values, or raw error metrics to end users.

---

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| `pandas` | ≥1.5 | DataFrames, time series indexing |
| `numpy` | ≥1.24 | Numeric operations |
| `matplotlib` | ≥3.7 | Chart generation |
| `azure-storage-blob` | ≥12.0 | Azure Blob Storage access |
| `python-dotenv` | ≥1.0 | Environment variable loading |
| `pmdarima` | 2.1.1 | Automatic ARIMA model selection |

---

## How to Run

1. Ensure the `.env` file contains a valid `connection_string` for Azure Blob Storage.
2. Install dependencies: `pip install -r requirements.txt`
3. Run `02_airaware_analytics.ipynb` first (creates the analytics outputs).
4. Run `03_airaware_forecasting.ipynb` from top to bottom.
5. All outputs land in the `output/` directory, ready for the Streamlit frontend.
