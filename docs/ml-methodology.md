# ML methodology

## Problem
For each product estimate daily units sold for the next h days (h = 7, 15, 30). Sales history is used as
the demand signal; during stockouts recorded sales understate true demand, which is a documented limitation
(the demo data contains four deliberate stockout episodes).

## Data preparation
`services/inventory.daily_demand_frame` aggregates `sale_items` to one row per product per day and
zero-fills missing days so every series is contiguous.

## Features (`forecasting/features.py`)
Calendar: day of week, ISO week, month, weekend flag, day index.
Lags 1, 7, 14, 28. Rolling mean and standard deviation over 7, 14, 28 days computed on the series
**shifted by one day**, so the window never contains the target day. Trend = mean7 - mean28.
Product code and the product's trailing 28-day mean let one global model serve all SKUs.

## Models (`forecasting/models.py`)
| Model | Type |
|---|---|
| naive_last | last observed value |
| seasonal_naive_7 | same weekday last week |
| moving_average_7 | 7-day mean |
| hist_gradient_boosting | scikit-learn HistGradientBoostingRegressor, recursive multi-step |
| random_forest | scikit-learn RandomForestRegressor, recursive multi-step |

Negative predictions are clipped to zero (documented non-negative constraint).

## Validation (`forecasting/train.py`)
Chronological split: the last 28 days of every series are the holdout window; models are fitted on the
earlier days only and must forecast the full 28-day window from the training end (true multi-step error,
no re-fitting inside the window, rows never shuffled). Metrics: MAE, RMSE and WAPE
(sum|y - yhat| / sum|y| x 100; "not available" when the denominator is zero), overall and per product.
The lowest overall WAPE is selected and persisted with joblib; every run is stored in `model_runs`
with its metrics and feature list.

Demo-data result of `python scripts/train_models.py` (28-day holdout, 16 products):

| model | MAE | RMSE | WAPE % |
|---|---|---|---|
| naive_last | 8.41 | 14.64 | 26.1 |
| seasonal_naive_7 | 8.63 | 15.04 | 26.7 |
| moving_average_7 | 6.80 | 12.46 | 21.1 |
| **hist_gradient_boosting** | **6.43** | **11.98** | **19.9** |
| random_forest | 6.68 | 12.05 | 20.7 |

These numbers describe the synthetic demo data only.

## Fallbacks
Products with fewer than 60 days of history, or any product when no model run exists, receive a
seasonal-naive forecast that is explicitly labelled as a baseline fallback with a warning. No
confidence intervals are shown because none are implemented.

## Inventory optimisation (`forecasting/inventory_math.py`)
* Safety stock SS = Z x sigma_d x sqrt(L)
* Reorder point ROP = D_daily x L + SS
* EOQ = sqrt(2 D S / H), planning estimate only
* Target stock = forecast demand over (L + review period) + SS; Q = max(0, Target - inventory position), rounded up to the pack size
* Inventory position = on hand + confirmed incoming purchase quantity

Every recommendation carries the formulas with the actual numbers substituted. The system recommends;
a person confirms. No supplier order is ever placed automatically.
