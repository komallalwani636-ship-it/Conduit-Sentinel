# M1 RainRisk Model Card

- **Model backend evaluated:** `scikit-learn HistGradientBoostingClassifier 1.8.0 (used as local drop-in because `lightgbm` is not installed in this Python environment)` (`n_estimators/max_iter=40`, `max_depth=3`, `learning_rate=0.1`, monotone `+1` on `rain_3h`)
- **Geographic scope:** JKUAT Conduit station coordinates (`-1.096`, `37.014` surrogate; `-1.0982`, `37.0144` station constant)
- **Evaluation data:** `historical_surrogate` — Open-Meteo ERA5 reanalysis (`2024-12-01` to `2026-11-30`, 17520 hourly rows). **NOT live Conduit station data.**
- **3h walk-forward metrics (vs persistence):** PR-AUC = **0.4146** (vs 0.3147), Brier = **0.0544** (vs 0.0638)
- **24h walk-forward metrics (vs persistence):** PR-AUC = **0.2702** (vs 0.3494), Brier = **0.0585** (vs 0.0697)
- **Fallback:** Rolling rainfall persistence combined with NWP probability when LightGBM is untrained or data is sparse.
- **Full report:** See [`docs/validation_report.md`](../../docs/validation_report.md).
