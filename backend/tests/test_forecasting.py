"""ML tests from specification section 14: leakage, chronological split, non-negativity, metrics."""
import numpy as np
import pandas as pd

from app.forecasting import evaluate
from app.forecasting.features import FEATURES, build_training_frame, features_for_next_day
from app.forecasting.inventory_math import eoq, reorder_point, round_to_pack, safety_stock, suggested_order_quantity, z_score
from app.forecasting.models import MovingAverage, SeasonalNaive, make_models
from app.forecasting.train import chronological_split, evaluate_models, select_best


def _series(n=120, products=(1, 2), seed=0):
    rng = np.random.default_rng(seed)
    days = pd.date_range("2025-01-01", periods=n)
    return pd.concat([pd.DataFrame({"product_id": p, "day": days, "units": np.round(rng.gamma(4, 5 * p, n))}) for p in products], ignore_index=True)


def test_lag_and_rolling_features_never_include_the_target_day():
    s = _series(60, (1,))
    s.loc[s.index[40], "units"] = 1000.0            # spike on day 40
    f = build_training_frame(s)
    row = f[f.day == s.day.iloc[40]].iloc[0]
    assert row["lag_1"] != 1000 and row["roll_mean_7"] < 1000  # the spike must not appear in its own features
    nxt = f[f.day == s.day.iloc[41]].iloc[0]
    assert nxt["lag_1"] == 1000                                  # ...but shows up as lag 1 the next day


def test_next_day_feature_row_matches_training_features():
    s = _series(60, (1,))
    hist = s.set_index("day").units
    f = build_training_frame(s)
    last = f.iloc[-1]
    row = features_for_next_day(hist.iloc[:-1], hist.index[-1], 1, hist.index[0])
    for k in ("lag_1", "lag_7", "roll_mean_7", "roll_mean_28", "dow", "month"):
        assert abs(row[k] - last[k]) < 1e-9, k
    assert set(FEATURES) == set(row)


def test_chronological_split_respected():
    s = _series(100)
    train, test = chronological_split(s, 28)
    assert train.day.max() < test.day.min() and test.day.nunique() == 28


def test_predictions_finite_non_negative_and_correct_length():
    s = _series(150)
    results, fitted, end = evaluate_models(s, holdout_days=14, seed=1)
    hist = s[s.product_id == 1].set_index("day").units
    for mdl in fitted.values():
        pred = mdl.predict_series(hist, 30, pid=1, day0=hist.index.min())
        assert len(pred) == 30 and np.all(np.isfinite(pred)) and np.all(pred >= 0)
    assert set(results) == {m.name for m in make_models()}
    assert select_best(results) in results


def test_baselines():
    hist = pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14], index=pd.date_range("2025-01-01", periods=14))
    assert list(SeasonalNaive().predict_series(hist, 9)) == [8, 9, 10, 11, 12, 13, 14, 8, 9]
    assert MovingAverage(7).predict_series(hist, 3).tolist() == [11.0] * 3


def test_metrics_handle_zero_actuals():
    assert evaluate.wape([0, 0, 0], [1, 2, 3]) is None
    assert evaluate.all_metrics([0, 0], [1, 1])["wape"] is None
    assert evaluate.mae([1, 2, 3], [1, 2, 3]) == 0 and abs(evaluate.wape([10, 10], [8, 12]) - 20.0) < 1e-9
    assert abs(evaluate.rmse([0, 0], [3, 4]) - np.sqrt(12.5)) < 1e-9


def test_inventory_math():
    assert abs(z_score(0.95) - 1.6449) < 1e-3
    ss = safety_stock(demand_std=4.0, lead_time_days=9, service_level=0.95)
    assert abs(ss - 1.6449 * 4 * 3) < 1e-2
    assert reorder_point(10, 5, ss) == 50 + ss
    assert abs(eoq(3650, 150, 2.0) - np.sqrt(2 * 3650 * 150 / 2)) < 1e-9 and eoq(0, 150, 2) is None
    assert round_to_pack(25, 12) == 36 and round_to_pack(0, 12) == 0 and round_to_pack(7.2, 1) == 8
    target, q = suggested_order_quantity(forecast_demand_cover=120, ss=20, inventory_position=50, pack_size=24)
    assert target == 140 and q == 96                                             # ceil(90/24)*24
