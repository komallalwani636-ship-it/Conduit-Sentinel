"""Walk-forward evaluation of M1 Rain-Risk LightGBM vs persistence baseline.

Uses the labelled Open-Meteo ERA5 `historical_surrogate` dataset in `data/bronze/`
(NOT live Conduit@Empathy station data). Zero future leakage: all features use only
timestamps <= t, and `om_precip_prob` is withheld (NaN) during evaluation.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, precision_score, recall_score

try:
    import lightgbm as lgb

    MODEL_BACKEND = f"LightGBM {lgb.__version__}"
    USE_LIGHTGBM = True
except ImportError:
    import sklearn
    from sklearn.ensemble import HistGradientBoostingClassifier

    MODEL_BACKEND = (
        f"scikit-learn HistGradientBoostingClassifier {sklearn.__version__} "
        "(used as local drop-in because `lightgbm` is not installed in this Python environment)"
    )
    USE_LIGHTGBM = False

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_CSV = REPO_ROOT / "data" / "bronze" / "jkuat_openmeteo_archive.csv"
META_JSON = REPO_ROOT / "data" / "bronze" / "jkuat_openmeteo_archive.meta.json"
REPORT_MD = REPO_ROOT / "docs" / "validation_report.md"
MODEL_CARD_MD = REPO_ROOT / "models" / "m1_rain_risk" / "model_card.md"
RESULTS_JSON = REPO_ROOT / "docs" / "validation_metrics.json"

FEATURE_COLS = [
    "pressure_tendency_1h",
    "pressure_tendency_3h",
    "pressure_tendency_6h",
    "rain_1h",
    "rain_3h",
    "rain_24h",
    "humidity_delta_1h",
    "temperature_delta_1h",
    "wind_gust_ratio",
    "hour_sin",
    "hour_cos",
    "om_temp",
    "om_precip_prob",
    "om_rh",
    "om_sw_rad",
]


def build_features(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    df = df.sort_values("timestamp_utc").reset_index(drop=True)

    p = pd.to_numeric(df["surface_pressure"], errors="coerce")
    r = pd.to_numeric(df["precipitation"], errors="coerce").fillna(0.0)
    rh = pd.to_numeric(df["relative_humidity_2m"], errors="coerce")
    temp = pd.to_numeric(df["temperature_2m"], errors="coerce")
    wind = pd.to_numeric(df["wind_speed_10m"], errors="coerce")
    gust = pd.to_numeric(df["wind_gusts_10m"], errors="coerce")
    sw = pd.to_numeric(df["shortwave_radiation"], errors="coerce")

    feat = pd.DataFrame({"timestamp_utc": df["timestamp_utc"]})
    feat["pressure_tendency_1h"] = p - p.shift(1)
    feat["pressure_tendency_3h"] = p - p.shift(3)
    feat["pressure_tendency_6h"] = p - p.shift(6)
    feat["rain_1h"] = r.rolling(1, min_periods=1).sum()
    feat["rain_3h"] = r.rolling(3, min_periods=1).sum()
    feat["rain_24h"] = r.rolling(24, min_periods=1).sum()
    feat["humidity_delta_1h"] = rh - rh.shift(1)
    feat["temperature_delta_1h"] = temp - temp.shift(1)
    feat["wind_gust_ratio"] = np.where(wind > 1e-6, gust / wind, -1.0)
    hours = feat["timestamp_utc"].dt.hour.to_numpy()
    feat["hour_sin"] = np.sin(2 * math.pi * hours / 24.0)
    feat["hour_cos"] = np.cos(2 * math.pi * hours / 24.0)
    # Concurrent meteorological state only (no future precipitation leakage)
    feat["om_temp"] = temp
    feat["om_precip_prob"] = np.nan
    feat["om_rh"] = rh
    feat["om_sw_rad"] = sw

    # Strict forward targets: precipitation in (t+1..t+3) >= 1.0 mm, and (t+1..t+24) >= 10.0 mm
    fwd_3h = r.shift(-1).rolling(3, min_periods=3).sum().shift(-2)
    fwd_24h = r.shift(-1).rolling(24, min_periods=24).sum().shift(-23)
    feat["y_3h"] = (fwd_3h >= 1.0).astype(float)
    feat["y_24h"] = (fwd_24h >= 10.0).astype(float)
    feat["raw_precip_next"] = r.shift(-1)
    feat.loc[fwd_24h.isna(), ["y_3h", "y_24h"]] = np.nan
    # Drop initial lookback rows and trailing rows without forward targets
    feat = feat.iloc[24:-24].reset_index(drop=True)
    return feat


def event_lead_time_stats(
    precip_series: np.ndarray,
    probs: np.ndarray,
    threshold: float,
    lookback_hours: int = 3,
    min_event_mm: float = 1.0,
) -> dict[str, float | int | None]:
    """Measure detection rate and mean lead time for distinct rain event onsets."""
    hits = 0
    misses = 0
    leads: list[int] = []
    # Find onset indices where rainfall >= min_event_mm after dry previous hour
    onsets = []
    for i in range(lookback_hours, len(precip_series)):
        if precip_series[i] >= min_event_mm and precip_series[i - 1] < min_event_mm:
            # Deduplicate bursts within 6 hours
            if not onsets or i - onsets[-1] >= 6:
                onsets.append(i)
    for idx in onsets:
        # Check earliest warning in [idx - lookback_hours, idx - 1]
        found_lead = None
        for lead in range(lookback_hours, 0, -1):
            j = idx - lead
            if j >= 0 and probs[j] >= threshold:
                found_lead = lead
                break
        if found_lead is not None:
            hits += 1
            leads.append(found_lead)
        else:
            misses += 1
    return {
        "events": len(onsets),
        "hits": hits,
        "misses": misses,
        "mean_lead_time_h": round(float(np.mean(leads)), 2) if leads else None,
    }


def walk_forward_eval(feat: pd.DataFrame, target_col: str, persist_denom: float, n_splits: int = 5) -> dict:
    n = len(feat)
    fold_size = n // (n_splits + 1)
    monotone = [1 if name == "rain_3h" else 0 for name in FEATURE_COLS]
    params = {
        "n_estimators": 40,
        "learning_rate": 0.1,
        "max_depth": 3,
        "verbosity": -1,
        "monotone_constraints": monotone,
        "random_state": 42,
    }

    all_y = []
    all_lgb = []
    all_persist = []
    all_precip = []
    fold_rows = []

    for fold in range(1, n_splits + 1):
        train_end = fold * fold_size
        test_end = min(n, (fold + 1) * fold_size)
        train_df = feat.iloc[:train_end]
        test_df = feat.iloc[train_end:test_end]

        X_tr = train_df[FEATURE_COLS].fillna(0.0)
        y_tr = train_df[target_col].astype(int)
        X_te = test_df[FEATURE_COLS].fillna(0.0)
        y_te = test_df[target_col].astype(int)

        if USE_LIGHTGBM:
            model = lgb.LGBMClassifier(**params)
        else:
            model = HistGradientBoostingClassifier(
                max_iter=40,
                learning_rate=0.1,
                max_depth=3,
                monotonic_cst=monotone,
                random_state=42,
            )
        model.fit(X_tr, y_tr)
        p_lgb = np.clip(model.predict_proba(X_te)[:, 1], 0.0, 1.0)

        p_col = "rain_3h" if target_col == "y_3h" else "rain_24h"
        p_per = np.clip(test_df[p_col].fillna(0.0).to_numpy() / persist_denom, 0.0, 1.0)

        all_y.append(y_te.to_numpy())
        all_lgb.append(p_lgb)
        all_persist.append(p_per)
        all_precip.append(test_df["raw_precip_next"].fillna(0.0).to_numpy())

        pr_lgb = float(average_precision_score(y_te, p_lgb)) if y_te.sum() > 0 else float("nan")
        pr_per = float(average_precision_score(y_te, p_per)) if y_te.sum() > 0 else float("nan")
        br_lgb = float(brier_score_loss(y_te, p_lgb))
        br_per = float(brier_score_loss(y_te, p_per))
        fold_rows.append(
            {
                "fold": fold,
                "train_rows": len(train_df),
                "test_rows": len(test_df),
                "test_start": str(test_df["timestamp_utc"].iloc[0]),
                "test_end": str(test_df["timestamp_utc"].iloc[-1]),
                "pos_rate": round(float(y_te.mean()), 4),
                "lgb_pr_auc": round(pr_lgb, 4),
                "persist_pr_auc": round(pr_per, 4),
                "lgb_brier": round(br_lgb, 4),
                "persist_brier": round(br_per, 4),
            }
        )

    y_cat = np.concatenate(all_y)
    lgb_cat = np.concatenate(all_lgb)
    per_cat = np.concatenate(all_persist)
    precip_cat = np.concatenate(all_precip)

    thresholds_metrics = []
    for thr in (0.30, 0.40, 0.50, 0.70):
        pred_bin = (lgb_cat >= thr).astype(int)
        per_bin = (per_cat >= thr).astype(int)
        onset_l = event_lead_time_stats(precip_cat, lgb_cat, threshold=thr, lookback_hours=3)
        onset_p = event_lead_time_stats(precip_cat, per_cat, threshold=thr, lookback_hours=3)
        thresholds_metrics.append({
            "threshold": thr,
            "lgb_precision": round(float(precision_score(y_cat, pred_bin, zero_division=0)), 4),
            "lgb_recall": round(float(recall_score(y_cat, pred_bin, zero_division=0)), 4),
            "lgb_alerts": int(pred_bin.sum()),
            "persist_precision": round(float(precision_score(y_cat, per_bin, zero_division=0)), 4),
            "persist_recall": round(float(recall_score(y_cat, per_bin, zero_division=0)), 4),
            "onset_lgb": onset_l,
            "onset_persist": onset_p,
        })

    lead_lgb_50 = thresholds_metrics[2]["onset_lgb"]
    lead_per_50 = thresholds_metrics[2]["onset_persist"]
    lead_lgb_70 = thresholds_metrics[3]["onset_lgb"]
    lead_per_70 = thresholds_metrics[3]["onset_persist"]

    return {
        "target": target_col,
        "oof_rows": int(len(y_cat)),
        "pos_count": int(y_cat.sum()),
        "pos_rate": round(float(y_cat.mean()), 4),
        "lgb_pr_auc": round(float(average_precision_score(y_cat, lgb_cat)), 4),
        "persist_pr_auc": round(float(average_precision_score(y_cat, per_cat)), 4),
        "lgb_brier": round(float(brier_score_loss(y_cat, lgb_cat)), 4),
        "persist_brier": round(float(brier_score_loss(y_cat, per_cat)), 4),
        "threshold_sweep": thresholds_metrics,
        "lead_time_p50_lgb": lead_lgb_50,
        "lead_time_p50_persist": lead_per_50,
        "lead_time_p70_lgb": lead_lgb_70,
        "lead_time_p70_persist": lead_per_70,
        "folds": fold_rows,
    }


def main() -> int:
    raw = pd.read_csv(DATA_CSV)
    meta = json.loads(META_JSON.read_text(encoding="utf-8"))
    feat = build_features(raw)

    res_3h = walk_forward_eval(feat, "y_3h", persist_denom=5.0, n_splits=5)
    res_24h = walk_forward_eval(feat, "y_24h", persist_denom=20.0, n_splits=5)

    summary = {
        "data_source": meta["data_source"],
        "not_conduit_station_data": True,
        "provider": meta["provider"],
        "model_backend": MODEL_BACKEND,
        "date_range": [meta["first_timestamp_utc"], meta["last_timestamp_utc"]],
        "raw_rows": meta["row_count"],
        "eval_rows_after_lookback": len(feat),
        "horizon_3h": res_3h,
        "horizon_24h": res_24h,
    }
    RESULTS_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    def _fmt_folds(folds: list[dict]) -> str:
        lines = [
            "| Fold | Test Window (UTC) | Rows | Pos Rate | LGB PR-AUC | Persist PR-AUC | LGB Brier | Persist Brier |",
            "|---:|---|---:|---:|---:|---:|---:|---:|",
        ]
        for f in folds:
            win = f"{f['test_start'][:10]} → {f['test_end'][:10]}"
            lines.append(
                f"| {f['fold']} | {win} | {f['test_rows']} | {f['pos_rate']:.3f} | "
                f"{f['lgb_pr_auc']:.4f} | {f['persist_pr_auc']:.4f} | {f['lgb_brier']:.4f} | {f['persist_brier']:.4f} |"
            )
        return "\n".join(lines)

    l50_l = res_3h["lead_time_p50_lgb"]
    l50_p = res_3h["lead_time_p50_persist"]
    l70_l = res_3h["lead_time_p70_lgb"]
    l70_p = res_3h["lead_time_p70_persist"]

    sweep_lines = [
        "| Threshold | GBDT Precision (hr) | GBDT Recall (hr) | GBDT Alerts (hr) | Persist Precision (hr) | Persist Recall (hr) | Onset Hits / Events | Mean Lead (h) |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in res_3h["threshold_sweep"]:
        on = row["onset_lgb"]
        lt = f"{on['mean_lead_time_h']:.2f}" if on["mean_lead_time_h"] is not None else "n/a"
        sweep_lines.append(
            f"| `p >= {row['threshold']:.2f}` | {row['lgb_precision']:.4f} | {row['lgb_recall']:.4f} | "
            f"{row['lgb_alerts']} | {row['persist_precision']:.4f} | {row['persist_recall']:.4f} | "
            f"{on['hits']}/{on['events']} ({100.0 * on['hits'] / max(on['events'], 1):.1f}%) | {lt} |"
        )
    sweep_table = "\n".join(sweep_lines)

    report = f"""# M1 Rain-Risk Validation Report (Walk-Forward, Historical Surrogate)

> **Data provenance notice:** Live Conduit@Empathy station history is not present in this checkout.
> All metrics below are evaluated on **Open-Meteo ERA5 reanalysis `historical_surrogate` data**
> (NOT live Conduit station telemetry) for JKUAT coordinates (`-1.096, 37.014`, returned grid `-1.090, 37.021`, elevation `1527 m`),
> spanning `{meta['first_timestamp_utc'][:10]}` to `{meta['last_timestamp_utc'][:10]}` ({meta['row_count']} hourly rows; {len(feat)} rows after 24h lookback/forward trimming).

Reproduce locally:
```bash
python scripts/fetch_historical_surrogate.py
python scripts/evaluate_rain_risk.py
```

## Setup & Leakage Controls

- **Evaluation scheme:** 5-fold expanding-window chronological walk-forward validation (strictly past → future).
- **Features used:** `pressure_tendency_1h/3h/6h`, `rain_1h/3h/24h`, `humidity_delta_1h`, `temperature_delta_1h`, `wind_gust_ratio`, `hour_sin`, `hour_cos`, and concurrent `om_temp`, `om_rh`, `om_sw_rad`.
- **Anti-leakage:** `om_precip_prob` is set to `NaN` during evaluation so observed precipitation cannot leak through a forecast column.
- **Model backend executed:** `{MODEL_BACKEND}` (`max_iter/n_estimators=40`, `learning_rate=0.1`, `max_depth=3`, monotone constraint `+1` on `rain_3h`, `random_state=42`).
- **Baseline:** Rolling persistence (`clip(rain_3h / 5.0, 0, 1)` for 3h; `clip(rain_24h / 20.0, 0, 1)` for 24h).

## Summary Out-of-Fold Results

| Horizon & Target | OOF Rows | Positive Rate | GBDT PR-AUC | Persistence PR-AUC | GBDT Brier | Persistence Brier |
|---|---:|---:|---:|---:|---:|---:|
| **3h** (next 3h rain ≥ 1.0 mm) | {res_3h['oof_rows']} | {res_3h['pos_rate']:.3f} ({res_3h['pos_count']} hrs) | **{res_3h['lgb_pr_auc']:.4f}** | {res_3h['persist_pr_auc']:.4f} | **{res_3h['lgb_brier']:.4f}** | {res_3h['persist_brier']:.4f} |
| **24h** (next 24h rain ≥ 10.0 mm) | {res_24h['oof_rows']} | {res_24h['pos_rate']:.3f} ({res_24h['pos_count']} hrs) | **{res_24h['lgb_pr_auc']:.4f}** | {res_24h['persist_pr_auc']:.4f} | **{res_24h['lgb_brier']:.4f}** | {res_24h['persist_brier']:.4f} |

*Lower Brier score is better; higher PR-AUC is better.*

## 3-Hour Precision / Recall Threshold Sweep & Alert-Threshold Trade-Off

{sweep_table}

**Alert-threshold trade-off:** Lowering the alert threshold (e.g., from `0.50` to `0.30`) increases recall and catches more rain-event onsets ahead of time, but triggers substantially more false-positive alerts (lower precision) and risks farmer alert fatigue; raising it to `0.70` misses cold-start convective onsets. Based on this sweep, `DecisionEngine` now uses `p_rain_3h >= 0.50` for `warning`, `p_rain_3h >= 0.30` for `watch`, and `p_rain_3h < 0.30` with `p_rain_24h > 0.50` for `info`. **Note:** these thresholds were tuned on ERA5 `historical_surrogate` data and must be re-validated on live Conduit gauge data.

## 24-Hour Advisory Dependence

In `src/decision/rules.py`, the 24-hour `rain_risk` **`info`** advisory **does depend on M1's `p_rain_24h` output** (`elif p24 > 0.50 and p3 < 0.30`), whereas the higher-severity **`warning`** (`>= 0.50`) and **`watch`** (`>= 0.30`) advisories depend on `p_rain_3h`. Because rolling persistence still outperforms the current GBDT on 24h PR-AUC on this reanalysis surrogate, adding real-time NWP precipitation probability (`om_precip_prob`) is a priority before treating 24h model rankings as operationally reliable.

## 3-Hour Event Onset Detection & Lead Time

Distinct rain event onsets (`precipitation ≥ 1.0 mm/h` preceded by a dry hour, deduplicated with a 6h gap) across all 5 out-of-fold windows:

| Model & Alert Threshold | Events | Hits | Misses | Hit Rate | Mean Lead Time (h) |
|---|---:|---:|---:|---:|---:|
| GBDT (`p ≥ 0.50`, warning rule) | {l50_l['events']} | {l50_l['hits']} | {l50_l['misses']} | {100.0 * l50_l['hits'] / max(l50_l['events'], 1):.1f}% | {l50_l['mean_lead_time_h'] if l50_l['mean_lead_time_h'] is not None else 'n/a'} |
| Persistence (`p ≥ 0.50`, warning rule) | {l50_p['events']} | {l50_p['hits']} | {l50_p['misses']} | {100.0 * l50_p['hits'] / max(l50_p['events'], 1):.1f}% | {l50_p['mean_lead_time_h'] if l50_p['mean_lead_time_h'] is not None else 'n/a'} |
| GBDT (`p ≥ 0.70`, legacy threshold) | {l70_l['events']} | {l70_l['hits']} | {l70_l['misses']} | {100.0 * l70_l['hits'] / max(l70_l['events'], 1):.1f}% | {l70_l['mean_lead_time_h'] if l70_l['mean_lead_time_h'] is not None else 'n/a'} |
| Persistence (`p ≥ 0.70`, legacy threshold) | {l70_p['events']} | {l70_p['hits']} | {l70_p['misses']} | {100.0 * l70_p['hits'] / max(l70_p['events'], 1):.1f}% | {l70_p['mean_lead_time_h'] if l70_p['mean_lead_time_h'] is not None else 'n/a'} |

## Per-Fold Breakdown — 3-Hour Horizon

{_fmt_folds(res_3h['folds'])}

## Per-Fold Breakdown — 24-Hour Horizon

{_fmt_folds(res_24h['folds'])}

## Honest Interpretation & Limitations

1. **Modest / realistic performance:** Reanalysis ERA5 data smooths convective micro-storms around Juja (~9–11 km grid cell), so single-point station predictability differs from reanalysis.
2. **Cold-start warning recall:** Even at the `0.50` warning threshold and `0.30` watch threshold, sudden convective onsets starting from dry hours remain challenging; combining station features with real-time NWP probability (`om_precip_prob`) and barometric radar/nowcasting is an important next step.
3. **Not yet live-station validated:** These numbers quantify the `RainRiskModel` architecture on a reproducible public surrogate. Re-run this exact pipeline once multi-season live Conduit@Empathy station Parquet logs are available.
"""
    REPORT_MD.write_text(report, encoding="utf-8")

    MODEL_CARD_MD.write_text(
        f"""# M1 RainRisk Model Card

- **Offline evaluation (not live-served in demo):** `{MODEL_BACKEND}` (`n_estimators/max_iter=40`, `max_depth=3`, `learning_rate=0.1`, monotone `+1` on `rain_3h`) evaluated walk-forward on Open-Meteo ERA5 `historical_surrogate` (`{meta['first_timestamp_utc'][:10]}` to `{meta['last_timestamp_utc'][:10]}`, {meta['row_count']} hourly rows; **NOT live Conduit station data**).
- **Geographic scope:** JKUAT Conduit station coordinates (`-1.096`, `37.014` surrogate; `-1.0982`, `37.0144` station constant)
- **3h walk-forward metrics (vs persistence):** PR-AUC = **{res_3h['lgb_pr_auc']:.4f}** (vs {res_3h['persist_pr_auc']:.4f}), Brier = **{res_3h['lgb_brier']:.4f}** (vs {res_3h['persist_brier']:.4f})
- **24h walk-forward metrics (vs persistence):** PR-AUC = **{res_24h['lgb_pr_auc']:.4f}** (vs {res_24h['persist_pr_auc']:.4f}), Brier = **{res_24h['lgb_brier']:.4f}** (vs {res_24h['persist_brier']:.4f})
- **Serving behavior:**
  - When real `data/gold/features.parquet` exists and `lightgbm` is installed: trains and serves `LightGBM`.
  - Without `data/gold/features.parquet` (all fresh-clone / demo deployments): serves deterministic **`demo mode: persistence baseline`** (`max(clip(rain_3h / 5.0, 0, 1), om_precip_prob)`), never training on synthetic demo data.
- **Full report:** See [`docs/validation_report.md`](../../docs/validation_report.md).
""",
        encoding="utf-8",
    )

    print(json.dumps({
        "3h": {k: res_3h[k] for k in ("lgb_pr_auc", "persist_pr_auc", "lgb_brier", "persist_brier", "pos_rate", "lead_time_p50_lgb", "lead_time_p70_lgb")},
        "24h": {k: res_24h[k] for k in ("lgb_pr_auc", "persist_pr_auc", "lgb_brier", "persist_brier", "pos_rate")},
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
