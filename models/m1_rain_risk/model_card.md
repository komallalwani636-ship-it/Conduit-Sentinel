# M1 RainRisk Model Card

- **Offline evaluation (not live-served in demo):** `LightGBM 4.3.0` (`n_estimators/max_iter=40`, `max_depth=3`, `learning_rate=0.1`, monotone `+1` on `rain_3h`) evaluated walk-forward on Open-Meteo ERA5 `historical_surrogate` (`2024-12-01` to `2026-11-30`, 17520 hourly rows; **NOT live Conduit station data**).
- **Geographic scope:** JKUAT Conduit station coordinates (`-1.096`, `37.014` surrogate; `-1.0982`, `37.0144` station constant)
- **3h walk-forward metrics (vs persistence):** PR-AUC = **0.4127** (vs 0.3147), Brier = **0.0544** (vs 0.0638)
- **24h walk-forward metrics (vs persistence):** PR-AUC = **0.2603** (vs 0.3494), Brier = **0.0590** (vs 0.0697)
- **Serving behavior:**
  - When real `data/gold/features.parquet` exists and `lightgbm` is installed: trains and serves `LightGBM`.
  - Without `data/gold/features.parquet` (all fresh-clone / demo deployments): serves deterministic **`demo mode: persistence baseline`** (`max(clip(rain_3h / 5.0, 0, 1), om_precip_prob)`), never training on synthetic demo data.
- **Full report:** See [`docs/validation_report.md`](../../docs/validation_report.md).
