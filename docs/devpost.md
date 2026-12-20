# Devpost Submission Copy — Conduit Sentinel

> Ready-to-paste copy for **SLAY HACKS 2026** (or future AI hackathons). Every metric, claim, and label matches the current repository state.

---

## Tagline (One-Liner)
Hyper-local agro-meteorology decision support for JKUAT (Juja, Kenya): physics-first models, dual rain-gauge QC, and a grounded bilingual (English/Kiswahili) AI assistant with zero-key offline fallback.

---

## Inspiration
Smallholder farmers around Juja and Kiambu County rely on broad regional forecasts that frequently miss localized convective storms, gusty spray windows, and daytime heat stress. Weather station sensors alone don't answer the practical questions farmers face at dawn: *Should I irrigate today? Is it too windy or rainy to spray? Do field workers need heat-stress shade breaks?*

Conduit Sentinel turns JKUAT Conduit@Empathy weather station telemetry (`-1.0982°, 37.0144°`) into explicit, auditable, bilingual farm advisories—while running safely with zero API keys in offline/demo mode.

---

## What It Does
1. **Medallion Pipeline & Honest QC (`src/processing/qc.py`):** Ingests telemetry through Bronze → Silver → Gold layers. Faulty readings are **flagged, never silently dropped**—including dual tipping-bucket rain-gauge cross-checks (`> 2.0 mm` divergence raises `CROSS_FAIL`).
2. **Physics-First Agronomic Models (`src/models/`):**
   - **FAO-56 Penman-Monteith ET₀** & 7-day crop water balance (`Kc` per crop & growth stage).
   - **WBGT Heat-Stress Classifier** (`Low`, `Moderate`, `High`, `Extreme`).
   - **M1 Rain-Risk Model** (monotone-constrained gradient-boosted classifier with rolling persistence fallback).
   - **M2 Anomaly & Fault Scoring** + **M3 Solar Calibration** support.
3. **Structured Decision Engine (`src/decision/rules.py`):** Emits advisories in EAT (`Africa/Nairobi`) with explicit thresholds (`p_rain_3h >= 0.50` warning, `p_rain_3h >= 0.30` watch, `p_rain_3h < 0.30` & `p_rain_24h > 0.50` info, soil deficit `< -20 mm`) and attached `evidence` objects. *(Rain thresholds were tuned on ERA5 surrogate data and must be re-validated on Conduit gauge data.)*
4. **Grounded Bilingual AI ("Ask Sentinel"):** Tool-grounded English/Kiswahili assistant with numeric grounding verification, out-of-scope refusal, conservative pesticide safety wording, a **"Why this advice"** evidence panel, and a deterministic rule-based offline engine.
5. **Interactive Simulation Studio & Last-Mile Preview:** Trigger `storm`, `heatwave`, `drought`, `sensor_fault`, or `normal` scenarios (loaded from `config/scenarios.json`, labelled `simulated: true`), watch QC flags and advisories update immediately, ask Ask Sentinel to explain the active scenario, and preview the matching bilingual advisory in the **in-browser** `*384*96#` USSD/SMS simulator with speech readout.

---

## How We Built It (Mapped to Judging Criteria)

### Innovation & Originality (25%)
- **Physics + QC before ML & LLMs:** Instead of feeding raw noisy sensors straight to an LLM, deterministic atmospheric physics (FAO-56 ET₀, WBGT) and dual-gauge QC sit upstream of both ML and generative narration.
- **Verifiable numeric grounding gate:** Every cloud LLM response is checked by `verify_numeric_grounding()` against tool outputs before returning to the user; any ungrounded number triggers fallback to the deterministic engine with `grounding_fallback: true`.

### Technical Implementation (25%)
- **Stack:** FastAPI `0.111.0`, Pydantic `2.7.1`, Pandas/NumPy/PyArrow, scikit-learn / LightGBM, React `18.3.1`, Vite `5.2.13`, TypeScript, Leaflet, Three.js / `@react-three/fiber`, Recharts.
- **Security & Robustness:** Strict `FRONTEND_ORIGIN` CORS allowlist (no wildcard with credentials), server-side env API keys only (browser `api_key` path removed), per-IP rate limiting (`429` + `Retry-After`), Pydantic input validation, and externalized `config/scenarios.json`.
- **Tests:** **121 pytest tests passing** (unit, property-based Hypothesis tests, API, security, dual-gauge QC, numeric grounding, and Kiswahili templates).
- **Walk-forward ML evaluation vs. live serving:**
  - *Offline ERA5 evaluation (`docs/validation_report.md`):* Reproduced with `LightGBM 4.3.0` on 17,520 hourly Open-Meteo ERA5 `historical_surrogate` rows for JKUAT (explicitly NOT live Conduit telemetry):
    - **3h rain risk** (`>= 1.0 mm`, pos rate `7.51%`): LightGBM PR-AUC **0.4127** vs persistence **0.3147**; Brier **0.0544** vs **0.0638**. *(Cold-start onset hits at `p >= 0.50` warning: **9/172** events, mean lead time **2.22 h**; at `p >= 0.30` watch: **44/172**, mean **2.05 h**; at `p >= 0.70`: **0/172**.)*
    - **24h rain risk** (`>= 10.0 mm`, pos rate `7.08%`): LightGBM PR-AUC **0.2603** vs persistence **0.3494**; Brier **0.0590** vs **0.0697**. *(Honest finding: persistence still ranks better at 24h without NWP probability inputs; `src/decision/rules.py` uses `p_rain_24h` for the 24h `info` advisory.)*
  - *What deployments actually serve:* Fresh-clone / demo deployments without `data/gold/features.parquet` do **not** serve the offline ERA5 model or train on synthetic demo rows—they serve deterministic **`demo mode: persistence baseline`** (rolling persistence + Open-Meteo probability), labelled in `/risk/rain` and the dashboard. When real `data/gold/features.parquet` is present, `AppStore` trains and serves `LightGBM`.

### Real World Impact (20%)
- Focuses on three concrete, defensible smallholder decisions: avoiding wasted irrigation pumping before rain, delaying pesticide sprays during high drift/wash-off risk, and scheduling shade/hydration breaks during high WBGT heat.
- See `docs/impact.md` for transparent unit-level assumptions (without fabricated user counts or unverified savings percentages).

### AI Integration & Responsible Use (15%)
- Measured on a 36-prompt EN/Kiswahili benchmark + adversarial stubs (`docs/responsible_ai.md`):
  - Grounded answer rate (in-scope): **100.0%** (28/28)
  - False refusal rate: **0.0%** (0/28)
  - Out-of-scope refusal rate: **100.0%** (8/8)
  - Kiswahili response match rate: **100.0%** (14/14)
  - Conservative pesticide wording (label + PPE): **100.0%** (4/4)
  - Adversarial hallucinated-number catch rate: **100.0%** (3/3)
- Clear provenance tags throughout (`conduit`, `historical_surrogate`, `demo_climatology`, `simulated: true`).
- Conservative safety framing: advisories explicitly state they are decision support, not guarantees.

### UX & Presentation (15%)
- Clean light glassmorphic dashboard with dynamic data-source badges (`LIVE API`, `DEMO DATA`, `SIMULATED`, `OFFLINE`), live QC cross-check indicators, keyboard focus outlines, accessible labels, and responsive layout.
- One-command fresh-clone startup (`docker compose up --build` or `./scripts/start_demo.ps1` / `bash scripts/start_demo.sh`) with zero API keys and `?demo=1` fallback mode.

---

## Challenges We Ran Into
- **Cold-start rain prediction limits:** Reanalysis data smooths localized convective storms; publishing modest, honest lead-time metrics highlighted why pairing station telemetry with real-time NWP probabilities matters.
- **Substring false refusals & grounding edge cases:** Evaluation caught `"song"` matching `"msongo"` (Swahili for stress) and unstripped `2.0 mm` dual-gauge tolerance constants—both fixed and regression-tested.
- **Simulator state drift:** Fixed a frontend mismatch where the simulator sent wrong payload keys, called `applySimulation` with 5 args instead of 1, and `FarmerDispatch.tsx` read `state.latest` instead of `state.observations`.

---

## What Is Simulated vs. Real
- **Real:** Medallion pipeline, dual-gauge QC, FAO-56 ET₀, WBGT classification, decision rules, FastAPI backend, Telegram alert sender (with bot token), grounding verifier, deterministic EN/SW offline engine, optional Groq/Gemini cloud tier.
- **Simulated / Roadmap:** USSD (`*384*96#`) and SMS dispatch are **in-browser simulators** using illustrative demo profiles. Live Africa's Talking / Safaricom telecom delivery is on the roadmap. Without Conduit portal credentials, the app serves clearly labelled `demo_climatology` data.

---

## What's Next
1. Ingest multi-season live Conduit@Empathy station history and re-run the walk-forward benchmark.
2. Integrate Africa's Talking USSD (`*384*...#`) and SMS shortcodes after native-speaker Kiswahili review.
3. Fuse real-time NWP precipitation probabilities into M1 to improve 3h onset recall and 24h ranking.
4. Expand to low-cost LoRaWAN soil-moisture nodes across Kiambu farming zones.

---

## Try It Locally
```bash
git clone <your-repo-url>
cd Conduit-Sentinel
docker compose up --build
# Open http://localhost:5173/?demo=1
```
