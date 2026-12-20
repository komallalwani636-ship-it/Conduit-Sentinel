# M1 Rain-Risk Validation Report (Walk-Forward, Historical Surrogate)

> **Data provenance notice:** Live Conduit@Empathy station history is not present in this checkout.
> All metrics below are evaluated on **Open-Meteo ERA5 reanalysis `historical_surrogate` data**
> (NOT live Conduit station telemetry) for JKUAT coordinates (`-1.096, 37.014`, returned grid `-1.090, 37.021`, elevation `1527 m`),
> spanning `2024-12-01` to `2026-11-30` (17520 hourly rows; 17472 rows after 24h lookback/forward trimming).

Reproduce locally:
```bash
python scripts/fetch_historical_surrogate.py
python scripts/evaluate_rain_risk.py
```

## Setup & Leakage Controls

- **Evaluation scheme:** 5-fold expanding-window chronological walk-forward validation (strictly past → future).
- **Features used:** `pressure_tendency_1h/3h/6h`, `rain_1h/3h/24h`, `humidity_delta_1h`, `temperature_delta_1h`, `wind_gust_ratio`, `hour_sin`, `hour_cos`, and concurrent `om_temp`, `om_rh`, `om_sw_rad`.
- **Anti-leakage:** `om_precip_prob` is set to `NaN` during evaluation so observed precipitation cannot leak through a forecast column.
- **Model backend executed:** `LightGBM 4.3.0` (`max_iter/n_estimators=40`, `learning_rate=0.1`, `max_depth=3`, monotone constraint `+1` on `rain_3h`, `random_state=42`).
- **Baseline:** Rolling persistence (`clip(rain_3h / 5.0, 0, 1)` for 3h; `clip(rain_24h / 20.0, 0, 1)` for 24h).

## Summary Out-of-Fold Results

| Horizon & Target | OOF Rows | Positive Rate | GBDT PR-AUC | Persistence PR-AUC | GBDT Brier | Persistence Brier |
|---|---:|---:|---:|---:|---:|---:|
| **3h** (next 3h rain ≥ 1.0 mm) | 14560 | 0.075 (1093 hrs) | **0.4127** | 0.3147 | **0.0544** | 0.0638 |
| **24h** (next 24h rain ≥ 10.0 mm) | 14560 | 0.071 (1031 hrs) | **0.2603** | 0.3494 | **0.0590** | 0.0697 |

*Lower Brier score is better; higher PR-AUC is better.*

## 3-Hour Precision / Recall Threshold Sweep & Alert-Threshold Trade-Off

| Threshold | GBDT Precision (hr) | GBDT Recall (hr) | GBDT Alerts (hr) | Persist Precision (hr) | Persist Recall (hr) | Onset Hits / Events | Mean Lead (h) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| `p >= 0.30` | 0.5134 | 0.3513 | 748 | 0.4382 | 0.2983 | 44/172 (25.6%) | 2.05 |
| `p >= 0.40` | 0.5962 | 0.2324 | 426 | 0.4655 | 0.2470 | 14/172 (8.1%) | 2.00 |
| `p >= 0.50` | 0.6680 | 0.1583 | 259 | 0.4853 | 0.2113 | 9/172 (5.2%) | 2.22 |
| `p >= 0.70` | 0.8333 | 0.0091 | 12 | 0.5277 | 0.1482 | 0/172 (0.0%) | n/a |

**Alert-threshold trade-off:** Lowering the alert threshold (e.g., from `0.50` to `0.30`) increases recall and catches more rain-event onsets ahead of time, but triggers substantially more false-positive alerts (lower precision) and risks farmer alert fatigue; raising it to `0.70` misses cold-start convective onsets (0/172). Based on this sweep, `DecisionEngine` now uses `p_rain_3h >= 0.50` for `warning`, `p_rain_3h >= 0.30` for `watch`, and `p_rain_3h < 0.30` with `p_rain_24h > 0.50` for `info`. **Note:** these thresholds were tuned on ERA5 `historical_surrogate` data and must be re-validated on live Conduit gauge data.

## 24-Hour Advisory Dependence

In `src/decision/rules.py`, the 24-hour `rain_risk` **`info`** advisory **does depend on M1's `p_rain_24h` output** (`elif p24 > 0.50 and p3 < 0.30`), whereas the higher-severity **`warning`** (`>= 0.50`) and **`watch`** (`>= 0.30`) advisories depend on `p_rain_3h`. Because rolling persistence still outperforms the current GBDT on 24h PR-AUC on this reanalysis surrogate, adding real-time NWP precipitation probability (`om_precip_prob`) is a priority before treating 24h model rankings as operationally reliable.

## 3-Hour Event Onset Detection & Lead Time

Distinct rain event onsets (`precipitation ≥ 1.0 mm/h` preceded by a dry hour, deduplicated with a 6h gap) across all 5 out-of-fold windows:

| Model & Alert Threshold | Events | Hits | Misses | Hit Rate | Mean Lead Time (h) |
|---|---:|---:|---:|---:|---:|
| GBDT (`p ≥ 0.50`, warning rule) | 172 | 9 | 163 | 5.2% | 2.22 |
| Persistence (`p ≥ 0.50`, warning rule) | 172 | 9 | 163 | 5.2% | 2.56 |
| GBDT (`p ≥ 0.70`, legacy threshold) | 172 | 0 | 172 | 0.0% | n/a |
| Persistence (`p ≥ 0.70`, legacy threshold) | 172 | 5 | 167 | 2.9% | 2.6 |

## Per-Fold Breakdown — 3-Hour Horizon

| Fold | Test Window (UTC) | Rows | Pos Rate | LGB PR-AUC | Persist PR-AUC | LGB Brier | Persist Brier |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | 2025-04-02 → 2025-08-01 | 2912 | 0.079 | 0.3473 | 0.2545 | 0.0608 | 0.0738 |
| 2 | 2025-08-01 → 2025-11-30 | 2912 | 0.051 | 0.3208 | 0.2187 | 0.0410 | 0.0496 |
| 3 | 2025-12-01 → 2026-04-01 | 2912 | 0.108 | 0.5535 | 0.3934 | 0.0699 | 0.0858 |
| 4 | 2026-04-01 → 2026-07-31 | 2912 | 0.072 | 0.4372 | 0.4171 | 0.0508 | 0.0535 |
| 5 | 2026-07-31 → 2026-11-29 | 2912 | 0.065 | 0.3754 | 0.2666 | 0.0496 | 0.0563 |

## Per-Fold Breakdown — 24-Hour Horizon

| Fold | Test Window (UTC) | Rows | Pos Rate | LGB PR-AUC | Persist PR-AUC | LGB Brier | Persist Brier |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | 2025-04-02 → 2025-08-01 | 2912 | 0.077 | 0.2302 | 0.2297 | 0.0684 | 0.0866 |
| 2 | 2025-08-01 → 2025-11-30 | 2912 | 0.055 | 0.1149 | 0.2323 | 0.0533 | 0.0678 |
| 3 | 2025-12-01 → 2026-04-01 | 2912 | 0.129 | 0.3684 | 0.5010 | 0.0988 | 0.0957 |
| 4 | 2026-04-01 → 2026-07-31 | 2912 | 0.067 | 0.5744 | 0.5757 | 0.0441 | 0.0528 |
| 5 | 2026-07-31 → 2026-11-29 | 2912 | 0.026 | 0.0535 | 0.0737 | 0.0304 | 0.0456 |

## Honest Interpretation & Limitations

1. **Modest / realistic performance:** Reanalysis ERA5 data smooths convective micro-storms around Juja (~9–11 km grid cell), so single-point station predictability differs from reanalysis.
2. **Cold-start warning recall:** Even at the `0.50` warning threshold (9/172 onsets) and `0.30` watch threshold (44/172 onsets), sudden convective onsets starting from dry hours remain challenging; combining station features with real-time NWP probability (`om_precip_prob`) and barometric radar/nowcasting is an important next step.
3. **Not yet live-station validated:** These numbers quantify the `RainRiskModel` architecture on a reproducible public surrogate. Re-run this exact pipeline once multi-season live Conduit@Empathy station Parquet logs are available.
