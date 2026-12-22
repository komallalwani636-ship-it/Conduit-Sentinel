# Conduit Sentinel

Hyper-local agro-meteorology decision support for JKUAT (Juja, Kenya) — turning weather station telemetry into irrigation, rain-risk, spray-window, and heat-stress advisories in English and Kiswahili.

[![Tests](https://img.shields.io/badge/pytest-123%20passed-brightgreen)](#6-source-and-setup)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111.0-009688.svg)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18.3.1-61DAFB.svg)](https://react.dev)
[![Vite](https://img.shields.io/badge/Vite-5.2.13-646CFF.svg)](https://vitejs.dev)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

*Built for **SLAY HACKS 2026** (Devpost).*

![Conduit Sentinel Live Station Dashboard](docs/screenshots/01-live-station-top.png)

### Run It in 3 Commands (Zero API Keys)

```bash
git clone https://github.com/komallalwani636-ship-it/Conduit-Sentinel.git && cd Conduit-Sentinel
pip install -r requirements.txt
bash scripts/start_demo.sh   # Windows PowerShell: .\scripts\start_demo.ps1
```
Then open **`http://localhost:5173/?demo=1`** *(or run `docker compose up --build`)*.

- **Honest Limitations:**
  - **Demo serving:** Without `data/gold/features.parquet`, `/risk/rain` serves **`demo mode: persistence baseline`** on labelled `demo_climatology` data (not live Conduit telemetry).
  - **ML evaluation:** Walk-forward metrics (`3h PR-AUC 0.4127 vs 0.3147 persistence`) were measured offline on Open-Meteo ERA5 `historical_surrogate` data; on 24h (`0.2603 vs 0.3494`), LightGBM does not beat persistence.
  - **Last-mile channels:** `*384*96#` USSD and SMS are **in-browser simulators**; Africa's Talking / Safaricom integration is roadmap.
  - **Advisory scope:** Decision support only, not a guarantee; rain thresholds (`0.50` warning / `0.30` watch) were tuned on ERA5 surrogate data and must be re-validated on Conduit gauge data.

---

## 1. Overview

**Conduit Sentinel** is a FastAPI + React/Vite agro-meteorological intelligence platform built around the **Conduit@Empathy** weather station coordinates at Jomo Kenyatta University of Agriculture and Technology (`-1.0982°, 37.0144°`, Juja, Kiambu County, Kenya).

It processes weather telemetry through a **Medallion data pipeline (Bronze → Silver → Gold)**, runs physics-based agronomic models (**FAO-56 Penman-Monteith ET₀**, **dual rain-gauge QC**, **WBGT heat-stress classification**, **anomaly scoring**, and **rain-risk prediction**), produces structured advisories with evidence objects, and serves them through:

- A responsive React/Vite command dashboard with 3D station visuals and a Leaflet catchment map.
- **Ask Sentinel**, a tool-grounded bilingual (English / Kiswahili) advisory assistant with a deterministic offline fallback.
- An interactive **Simulation Studio** for stress-testing extreme weather and sensor faults.
- A **Telegram** alert dispatcher (when configured with a bot token).
- An **in-browser USSD / SMS simulator** (`*384*96#` preview) and Web Speech API voice readout.

### What Is Real vs. Simulated

| Component | Status in This Repository |
| :--- | :--- |
| Medallion pipeline, QC checks (range, dual-gauge cross-check, spike, flatline) | **Implemented** (`src/processing/qc.py`, `src/processing/features.py`) |
| FAO-56 Penman-Monteith ET₀ & 7-day crop water balance | **Implemented** (`src/models/et0.py`) |
| WBGT heat-stress classification & decision rules | **Implemented** (`src/models/heat.py`, `src/decision/rules.py`) |
| Rain-risk model (`LightGBM` + persistence fallback) | **Implemented** (`src/models/rain_risk.py`); offline ERA5 walk-forward evaluated separately (`docs/validation_report.md`), while fresh-clone/demo deployments without `data/gold/features.parquet` serve **`demo mode: persistence baseline`** (persistence + Open-Meteo probability) |
| FastAPI backend & Telegram alerting | **Implemented** (`src/api/main.py`, `src/alerts/telegram.py`); Telegram requires `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` |
| Ask Sentinel deterministic offline agro-engine | **Implemented** (`src/llm/explainer.py`); runs with zero API keys |
| Ask Sentinel cloud LLM tier (Groq / Gemini) | **Implemented** (optional; requires server-side `GROQ_API_KEY` or `GEMINI_API_KEY`) |
| Live Conduit@Empathy ingestion | **Implemented collector** (`src/ingest/conduit.py`); falls back to clearly labelled demo data without portal credentials |
| USSD (`*384*96#`) & SMS broadcast UI | **In-browser simulator only** (demo profiles, no live GSM/telecom delivery) |
| Africa's Talking / Safaricom gateway integration | **Roadmap** (not yet implemented) |

> **Advisory framing:** Outputs are decision-support aids derived from station telemetry (or labelled demo/simulated inputs), not guaranteed forecasts or substitutes for local agronomist judgment.

---

## 2. Problem and Solution

### Problem
Smallholder horticulture, coffee, maize, and bean farmers around Juja and Kiambu County face localized rainstorms, heat stress, and variable evapotranspiration that broad regional forecasts (tens of kilometres wide) often miss:

- **Mis-timed irrigation:** Pumping water before localized rainfall wastes energy/water and increases root-zone waterlogging and disease risk.
- **Washed-off or drifting sprays:** Applying pesticides ahead of convective rain or in gusty wind wastes inputs and increases off-target drift exposure.
- **Heat-stress exposure:** Field workers lack localized WBGT-based rest and hydration guidance during peak daytime hours.
- **Digital access gap:** Many smallholders rely on basic 2G feature phones and prefer Kiswahili over English-only web dashboards.

### Solution
Conduit Sentinel pairs **physics-first agronomy** with **transparent AI explanations**:

1. **Flag, never silently drop (QC):** Dual tipping-bucket rain gauges (`rain_gauge_1_mm`, `rain_gauge_2_mm`) and redundant temperature sensors are cross-checked. Divergences > `2.0 mm` (rain) or > `5.0 °C` (temp) emit `CROSS_FAIL` flags instead of corrupting downstream advice.
2. **Physical calculations before ML:** FAO-56 Penman-Monteith ET₀, crop-coefficient (`Kc`) water balance, and WBGT heat classification run directly on QC-flagged observations.
3. **Structured, auditable decisions:** `DecisionEngine` maps model outputs to advisories (`rain_risk`, `irrigation`, `heat_stress`) with explicit thresholds (`p_rain_3h >= 0.50` warning, `p_rain_3h >= 0.30` watch, `p_rain_3h < 0.30` and `p_rain_24h > 0.50` info, soil deficit `< -20 mm`; rain thresholds tuned on ERA5 surrogate data and require re-validation on Conduit gauge data), validity windows in EAT (`Africa/Nairobi`), and `evidence` payloads.
4. **Accessible delivery:** A web dashboard for agronomists/extension officers, Telegram warning alerts, Kiswahili/English **Ask Sentinel** explanations, browser speech readout, and a **simulated** 2G USSD/SMS interface demonstrating the planned last-mile experience.

---

## 3. AI Implementation

### Machine Learning & Physical Models
- **M1 — Rain-Risk Model (`src/models/rain_risk.py`):** Monotone-constrained `LightGBM` classifier (`lightgbm==4.3.0`) predicting `p_rain_3h` and `p_rain_24h`. **Offline evaluation vs. live serving:** walk-forward metrics in [`docs/validation_report.md`](docs/validation_report.md) evaluate the `LightGBM` approach offline on 17,520 hourly Open-Meteo ERA5 `historical_surrogate` rows; at runtime, `AppStore` trains `LightGBM` only when real `data/gold/features.parquet` exists, and otherwise serves deterministic **`demo mode: persistence baseline`** (rolling rainfall persistence + `om_precip_prob`) so fresh-clone/demo deployments never train on synthetic demo rows.
- **M2 — Anomaly Detection (`src/models/anomaly.py`):** Rolling z-score anomaly scoring and dual-gauge fault flagging.
- **M3 — Radiation Calibration (`src/models/radiation_cal.py`):** Solar irradiance calibration support using NASA POWER climatology.
- **M4 — FAO-56 ET₀ & Soil Water Balance (`src/models/et0.py`):** Crop- and stage-specific `Kc` coefficients and 7-day irrigation schedule with rain-hold logic.
- **M5 — Heat Stress (`src/models/heat.py`):** WBGT estimation and risk classification (`Low`, `Moderate`, `High`, `Extreme`).

### Ask Sentinel (Dual-Tier Assistant)
Implemented in `src/llm/explainer.py`:

- **Tools-first context:** Every request calls live backend tool functions (`get_observations_latest`, `get_rain_risk`, `get_irrigation`, `get_advisories`, `get_forecast`) before generating a response.
- **Optional Cloud LLM Tier:**
  - **Groq API** (`https://api.groq.com/openai/v1/chat/completions`), tried in order: `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `llama-3.1-8b-instant`.
  - **Google Gemini API** (`generativelanguage.googleapis.com/v1beta`), tried in order: `models/gemini-3.8-flash`, `models/gemini-3.6-flash`, `models/gemini-3.1-flash-lite`.
- **Offline Deterministic Agro-Engine:** When no API key is configured (or cloud calls fail/time out), Sentinel routes queries through a **deterministic, rule-based** engine covering greetings, methodology, hardware/QC, irrigation, spraying, rain risk, heat stress, and general briefings in **English and Kiswahili**. No external calls are required.
- **Language fallback:** If a Kiswahili prompt receives a non-Kiswahili cloud response, Sentinel falls back to its Kiswahili deterministic template/agent and sets `language_fallback: true`.

### Architecture

![Conduit Sentinel Architecture Diagram](docs/architecture.svg)

### Technical Highlights
- **Physics + QC before AI:** Dual-gauge cross-checking (`> 2.0 mm` → `CROSS_FAIL`), FAO-56 ET₀, and WBGT classification feed upstream of ML and LLMs.
- **Honest walk-forward ML evaluation:** Reproduced with `LightGBM 4.3.0` on 17,520 hourly Open-Meteo ERA5 `historical_surrogate` rows for JKUAT (`docs/validation_report.md`) — 3h PR-AUC **0.4127** vs persistence **0.3147** (Brier **0.0544** vs **0.0638**); 24h PR-AUC **0.2603** vs **0.3494** (Brier **0.0590** vs **0.0697**).
- **Guardrailed bilingual AI:** Numeric grounding verification, out-of-scope refusal, conservative pesticide safety wording, and **"Why this advice"** evidence panel — **100% grounded & 100% refusal** on our 36-prompt EN/Kiswahili eval (`docs/responsible_ai.md`).
- **Hardened & zero-key ready:** Strict `FRONTEND_ORIGIN` CORS, server-side env keys only, rate limiting, externalized `config/scenarios.json`, and **123 passing pytest tests**.

### AI Coding Assistance Disclosure
AI pair-programming assistants (Google Antigravity / Gemini) were used during development for prototyping, refactoring, documentation, and test scaffolding. Architectural choices, scientific formulas, and verification outputs are audited in the repository code and tests.

---

## 4. Demo

### Offline / Zero-Key Demo Mode
The application runs end-to-end with **zero API keys** using labelled demo climatology and the deterministic rule-based assistant:

- Open `http://localhost:5173/?demo=1` after starting the backend and frontend.
- Open the **Simulation Studio** (in the top navigation bar) to trigger `storm`, `heatwave`, `drought`, `sensor_fault`, or `normal` presets and watch sensor values, QC flags, ET₀, WBGT, and advisories update immediately.

*(Live hosted demo URL: add link after deployment.)*

---

## 5. Screenshots

1. **Live Station — Top (3D Station & Sensor Readings)**
   ![Live Station Top](docs/screenshots/01-live-station-top.png)
2. **Live Station — 24h Trend Graphs**
   ![Live Station 24h Trends](docs/screenshots/02-live-station-24h-trends.png)
3. **Live Station — QC Flags, Water Balance & 3-Day Forecast**
   ![Live Station QC and Advisories](docs/screenshots/03-live-station-qc-and-advisories.png)
4. **Simulation Studio — Severe Storm (`89%` 3h Rain Risk)**
   ![Simulation Studio Severe Storm](docs/screenshots/04-simulation-studio-severe-storm.png)
5. **Dashboard — Sensor Fault (`CROSS_FAIL` Dual-Gauge Warning)**
   ![Dashboard Sensor Fault Warnings](docs/screenshots/05-dashboard-sensor-fault-warnings.png)
6. **Irrigation Planner — 7-Day FAO-56 Water-Balance Chart**
   ![Irrigation Planner 7-Day Chart](docs/screenshots/06-irrigation-planner-7day-chart.png)
7. **Catchment Map — JKUAT / Juja Tiles & Sector Markers**
   ![Catchment Map](docs/screenshots/07-catchment-map-tiles-markers.png)
8. **Ask Sentinel — Kiswahili Spray Advisory & Tool Evidence**
   ![Ask Sentinel Kiswahili](docs/screenshots/08-ask-sentinel-kiswahili-evidence.png)
9. **Farmer Dispatch — In-Browser `*384*96#` USSD & SMS Simulator**
   ![Farmer Dispatch USSD/SMS](docs/screenshots/09-farmer-dispatch-ussd-sms.png)
10. **Alerts Feed — Active Advisories & Speech Readout**
   ![Alerts Feed](docs/screenshots/10-alerts-feed.png)

---

## 6. Source and Setup

### Prerequisites
- **Python 3.11+** (tested on Python 3.13)
- **Node.js 20+** and `npm`

### Key Dependencies (matching `requirements.txt` and `web/package.json`)
- **Backend:** `fastapi==0.111.0`, `uvicorn==0.30.1`, `pydantic==2.7.1`, `pandas==2.2.2`, `numpy==1.26.4`, `pyarrow==15.0.2`, `scikit-learn==1.5.0`, `lightgbm==4.3.0`, `statsmodels==0.14.2`, `pvlib==0.11.0`, `slowapi==0.1.9`, `python-telegram-bot==21.3`, `pytest==8.2.2`, `hypothesis==6.104.2`
- **Frontend:** `react@^18.3.1`, `vite@^5.2.13`, `typescript@^5.4.5`, `tailwindcss@^3.4.4`, `leaflet@^1.9.4`, `react-leaflet@^4.2.1`, `three@^0.160.0`, `@react-three/fiber@^8.17.10`, `recharts@^2.12.7`, `framer-motion@^11.11.17`

### Setup (Fresh Clone — Zero API Keys Required)

```bash
# 1. Clone the repository
git clone https://github.com/komallalwani636-ship-it/Conduit-Sentinel.git
cd Conduit-Sentinel

# 2. Create Python virtual environment & install backend dependencies
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate
pip install -r requirements.txt

# 3. Copy environment template (all keys are optional for demo mode)
cp .env.example .env
cp web/.env.example web/.env

# 4. Run the full test suite (123 tests currently passing)
pytest -q
```

### Run Backend & Frontend

Terminal 1 (FastAPI API at `http://127.0.0.1:8000`, Swagger docs at `/docs`):
```bash
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

Terminal 2 (React/Vite dashboard at `http://localhost:5173`):
```bash
cd web
npm install
npm run dev
```

Or using Docker Compose (after copying `.env.example` → `.env` and `web/.env.example` → `web/.env`):
```bash
docker compose up --build
```

### Test Suite
Running `pytest -q` executes **123 tests** across `tests/`, including:
- `tests/test_api.py` (7 tests)
- `tests/test_llm.py` (2 tests — grounding check & 429 fallback)
- `tests/test_grounding_and_swahili.py` (7 tests — numeric grounding, refusal, conservative spray wording, Kiswahili templates)
- `tests/test_security_and_robustness.py` (10 tests — CORS, rate limiting, bad input, `/simulate` config, dual-gauge QC, storm simulation → Ask Sentinel, deterministic demo `/risk/rain`)
- `tests/test_qc.py`, `tests/test_features.py`, `tests/test_decision.py`, `tests/test_ingest.py`, `tests/test_conduit_collector.py`, `tests/test_telegram.py`
- `tests/test_models/` (`test_rain_risk.py`, `test_anomaly.py`, `test_radiation.py`, `test_et0.py`, `test_heat.py`)

### Key API Endpoints

| Endpoint | Method | Purpose |
| :--- | :--- | :--- |
| `/health` | `GET` | Service status, last update timestamp, storage mode |
| `/observations/latest` | `GET` | Latest QC-flagged sensors, anomaly scores, and 24h history |
| `/observations?from=&to=` | `GET` | Historical observations (max 7-day range) |
| `/forecast` | `GET` | Bias-corrected hourly & daily forecast |
| `/risk/rain` | `GET` | 3h and 24h rain-risk probabilities |
| `/irrigation?crop=&stage=` | `GET` | FAO-56 ET₀, water balance, and 7-day irrigation schedule |
| `/advisories` | `GET` | Active structured advisories with `evidence` objects |
| `/assistant` | `POST` | Ask Sentinel (EN / Kiswahili; cloud LLM or deterministic offline engine) |
| `/simulate` | `POST` | What-if weather / sensor-fault scenario simulation |

---

## Documentation

- [`docs/data-dictionary.md`](docs/data-dictionary.md) — Schema & sensor definitions
- [`docs/decisions.md`](docs/decisions.md) — Architecture and technology decisions
- [`docs/validation_report.md`](docs/validation_report.md) — Walk-forward M1 rain-risk evaluation (`historical_surrogate`)
- [`docs/responsible_ai.md`](docs/responsible_ai.md) — 36-prompt EN/Kiswahili eval, limitations, and safety framing
- [`docs/deploy.md`](docs/deploy.md) — Free-tier Vercel/Netlify + Render/Fly deploy & `?demo=1` fallback
- [`docs/impact.md`](docs/impact.md) — Defensible impact framing and explicit assumptions

## Data Sources & Acknowledgements

- **JKUAT Conduit@Empathy Platform** (JHUB Africa) — target station metadata and telemetry schema (`-1.0982°, 37.0144°`).
- **Open-Meteo** — open-access weather forecast/archive API.
- **NASA POWER** — satellite solar climatology.
- **OpenStreetMap / CartoDB / Esri** — basemap tiles for the Leaflet catchment map.

## Roadmap

- Live **Africa's Talking** USSD (`*384*...#`) and Safaricom SMS integration replacing the in-browser simulator.
- Automated ingestion and walk-forward validation on multi-month live Conduit station history.
- Distributed LoRaWAN soil-moisture sensor mesh across Kiambu farming zones.
- County agricultural extension officer reporting workflows.

## License

Licensed under the **MIT License** — see [`LICENSE`](LICENSE).
