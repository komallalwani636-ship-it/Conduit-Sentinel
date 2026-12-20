# Conduit Sentinel — Devpost Submission (SLAY HACKS 2026)

> **Capabilities & Honesty Note:** All metrics below are measured directly from repository code and evaluation scripts. The live zero-key demo serves a labelled persistence baseline (`demo mode: persistence baseline`), USSD/SMS are in-browser simulators, and ML evaluation metrics use Open-Meteo ERA5 `historical_surrogate` data (not Conduit station telemetry).

---

## Tagline (2 Sentences)
Conduit Sentinel turns hyper-local weather station telemetry at JKUAT (Juja, Kenya) into actionable irrigation, spray-window, and heat-stress decisions in English and Kiswahili. It pairs a physics-first agronomic engine (FAO-56 ET₀ and dual rain-gauge QC) with a numerically grounded AI assistant and zero-key offline fallback.

---

## 150-Word Summary
Smallholder farmers around Juja and Kiambu County rely on broad regional forecasts that miss localized storms, windy spray windows, and daytime heat stress. Conduit Sentinel bridges raw station telemetry and daily farm decisions through a Medallion pipeline (Bronze → Silver → Gold). Before any machine learning or LLM runs, deterministic physics computes FAO-56 Penman-Monteith evapotranspiration (ET₀), WBGT heat stress, and dual tipping-bucket rain-gauge quality control (`CROSS_FAIL` on >2.0 mm divergence). An interactive Simulation Studio lets judges trigger Storm, Heatwave, Drought, or Sensor Fault scenarios (`simulated: true`), watch advisories update, ask our bilingual **Ask Sentinel** assistant why (backed by a numeric grounding gate and deterministic offline engine), and preview the same Kiswahili advice on an in-browser `*384*96#` USSD/SMS simulator. All 123 tests pass with zero API keys required.

---

## (1) Project Name and Overview
**Project Name:** Conduit Sentinel

Conduit Sentinel is a FastAPI + React/Vite agro-meteorological decision-support platform built for the JKUAT Conduit@Empathy station coordinates (`-1.0982°, 37.0144°`, Juja, Kenya). It transforms weather telemetry into structured advisories (`rain_risk`, `irrigation`, `heat_stress`) in East Africa Time (`Africa/Nairobi`), delivered via a web dashboard, Telegram warning alerts, a tool-grounded bilingual assistant (**Ask Sentinel**), and an in-browser 2G USSD/SMS simulator.

**What is real vs. simulated:**
- **Implemented:** Medallion pipeline, dual-gauge QC, FAO-56 ET₀, WBGT heat classification, `DecisionEngine`, FastAPI REST API, Telegram alert dispatcher, numeric grounding gate, deterministic EN/Kiswahili offline engine, optional Groq/Gemini cloud tier.
- **Demo / Simulated:** Without `data/gold/features.parquet`, the live demo serves **`demo mode: persistence baseline`** (rolling rainfall persistence + Open-Meteo probability) on labelled `demo_climatology` data. Simulation Studio presets are labelled `simulated: true`. USSD (`*384*96#`) and SMS dispatch are **in-browser simulators**; Africa's Talking / Safaricom integration is on the roadmap.

---

## (2) Problem and Solution
### Problem
Smallholders cultivating maize, beans, vegetables, and coffee in Juja face localized convective storms, gusty winds, and heat stress that coarse regional forecasts miss:
- Irrigating before localized rain wastes pumping energy/water and risks root-zone waterlogging.
- Spraying pesticides in high wind or ahead of rain causes chemical wash-off and off-target drift.
- Most climate dashboards require smartphones and English fluency, excluding 2G feature-phone users.

### Solution
Conduit Sentinel puts **physics-first agronomy and transparent QC** ahead of AI:
1. **Flag, never drop:** Dual rain gauges (`> 2.0 mm` mismatch) and multi-sensor temperature checks emit `CROSS_FAIL` / `RANGE_FAIL` flags instead of silently dropping bad readings.
2. **FAO-56 ET₀ & WBGT:** Computes crop- and stage-specific water balance (`Kc`), 7-day irrigation schedules, and worker heat-stress levels.
3. **Structured advisories:** `DecisionEngine` emits EAT-timestamped advisories (`p_rain_3h >= 0.50` warning, `>= 0.30` watch, `< 0.30 & p_rain_24h > 0.50` info, soil deficit `< -20 mm`; rain thresholds tuned on ERA5 surrogate data and requiring re-validation on Conduit gauge data).
4. **Last-mile preview:** Bilingual **Ask Sentinel** explanations and an in-browser Kiswahili `*384*96#` USSD/SMS simulator with Web Speech API audio readout.

---

## (3) AI Implementation
- **Physics-First Pipeline (`src/models/`):**
  - **M4 FAO-56 ET₀ & Water Balance:** Physical evapotranspiration and 7-day crop schedule.
  - **M2 Anomaly & Dual-Gauge QC:** Rolling z-score + `IsolationForest` + dual-gauge cross-check.
  - **M5 WBGT Heat Stress** & **M3 Solar Calibration**.
  - **M1 Rain-Risk Model (`src/models/rain_risk.py`):** Monotone-constrained `LightGBM` architecture.
- **Offline Evaluation vs. Live Serving (`docs/validation_report.md`):**
  - Evaluated offline with `LightGBM 4.3.0` via 5-fold chronological walk-forward validation on **17,520 hourly Open-Meteo ERA5 `historical_surrogate` rows** for JKUAT (NOT live Conduit station data):
    - **3h rain risk (`>= 1.0 mm`):** LightGBM PR-AUC **0.41** (`0.4127`) vs persistence **0.31** (`0.3147`); Brier **0.0544** vs **0.0638**. Cold-start onset hits: **9/172** at `p >= 0.50` (mean lead `2.22 h`), **44/172** at `p >= 0.30` (mean lead `2.05 h`).
    - **24h rain risk (`>= 10.0 mm`):** LightGBM PR-AUC **0.2603** vs persistence **0.3494** (**24h does not beat persistence** on this surrogate without NWP probability inputs).
  - **Live serving:** Fresh-clone / demo deployments without `data/gold/features.parquet` serve the deterministic **`demo mode: persistence baseline`** and label it in `/risk/rain` and the dashboard.
- **Ask Sentinel & Responsible AI (`src/llm/explainer.py`, `docs/responsible_ai.md`):**
  - Calls live backend tools first, supports optional server-side Groq (`openai/gpt-oss-20b`, `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `llama-3.1-8b-instant`) or Gemini (`gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.1-flash-lite`), and runs a **numeric grounding gate** (`verify_numeric_grounding()`) that falls back to the deterministic EN/Kiswahili rule engine if any ungrounded number appears.
  - Self-authored **36-prompt EN/Kiswahili guardrail suite** (+ adversarial stubs): **100%** grounded (28/28), **0%** false refusal, **100%** out-of-scope refusal (8/8), **100%** Kiswahili match (14/14), **100%** conservative spray wording (label + PPE), and **100%** hallucinated-number catch rate (3/3).
  - **123 pytest tests** passing with zero API keys.

---

## (4) Working Demo Link / Demo Video
- **Local Zero-Key Demo:** `docker compose up --build` (or `./scripts/start_demo.ps1` / `bash scripts/start_demo.sh`), then open `http://localhost:5173/?demo=1`.
- **Hosted Demo / Video URL:** *(Paste your live URL or demo video URL here before submitting on Devpost.)*

---

## (5) Screenshots
Captured at `1920x1080` in `docs/screenshots/`:
1. `01-dashboard-live-station.png` — Live Station dashboard showing `DEMO DATA` and `demo mode: persistence baseline` labels.
2. `02-simulation-storm.png` — Simulation Studio executing Torrential Downpour (`simulated: true`).
3. `03-simulation-sensor-fault.png` — Dual-gauge `CROSS_FAIL` anomaly on the dashboard.
4. `04-ask-sentinel-swahili-evidence.png` — Ask Sentinel Kiswahili storm answer with `Simulated scenario` badge and expanded tool evidence.
5. `05-ussd-simulator-swahili.png` — In-browser `*384*96#` USSD & SMS simulator showing the same storm warning in Kiswahili.
6. `06-irrigation-planner.png` — 7-day FAO-56 Irrigation Planner.
7. `07-catchment-map.png` — JKUAT / Juja Leaflet Catchment Map.

---

## (6) Source Code, Docs & Setup
- **Repository:** *(Paste your GitHub repository URL here)*
- **Architecture Diagram:** `docs/architecture.svg`
- **Quick Start (0 API keys):**
  ```bash
  git clone <your-repo-url>
  cd Conduit-Sentinel
  docker compose up --build
  # Open http://localhost:5173/?demo=1
  ```
- **Documentation:** `README.md`, `docs/validation_report.md`, `docs/responsible_ai.md`, `docs/impact.md`, `docs/deploy.md`, `docs/submission_checklist.md`.

---

## (7) Demo Video (2–4 Minutes)
- Script & shot list: `docs/demo-script.md`
- Timestamped narration (~140 wpm): `docs/narration.txt`
- Subtitles: `docs/captions.srt`
- *(Paste your 3-minute YouTube/Vimeo/Loom link here before submitting on Devpost.)*

---

## Built With
`Python 3.13` · `FastAPI` · `Pydantic v2` · `Pandas` · `NumPy` · `PyArrow` · `scikit-learn` · `LightGBM` · `pvlib` · `React 18` · `TypeScript` · `Vite` · `Tailwind CSS` · `Three.js` · `Leaflet` · `Recharts` · `Docker` · `pytest` · `Hypothesis`

---

## What's Next
1. Ingest multi-season live **Conduit@Empathy** station Parquet logs and re-validate rain-alert thresholds on real gauge data.
2. Fuse real-time NWP precipitation probabilities into M1 to improve 24-hour ranking and cold-start onset recall.
3. Conduct native-speaker Kiswahili review and pilot **Africa's Talking** USSD (`*384*...#`) & SMS delivery.
4. Expand spatial coverage beyond a single point station with low-cost LoRaWAN soil-moisture nodes across Kiambu.
